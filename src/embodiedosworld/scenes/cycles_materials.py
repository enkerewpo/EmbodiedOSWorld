"""Native Cycles networks authored as standard UsdShade shaders and connections."""
from pxr import Sdf, UsdShade


def _type(value):
    if isinstance(value, str):
        return Sdf.ValueTypeNames.String
    if isinstance(value, (tuple, list)):
        return {3: Sdf.ValueTypeNames.Double3, 4: Sdf.ValueTypeNames.Double4}[len(value)]
    return Sdf.ValueTypeNames.Double


class Socket:
    def __init__(self, node, key, output=False):
        self.node, self.key, self.output = node, key, output
        self.name = "socket_" + str(key).replace(" ", "_")

    def port(self, value=None):
        shader = self.node.shader
        if self.output:
            port = shader.CreateOutput(self.name, Sdf.ValueTypeNames.Token)
        else:
            port = shader.GetInput(self.name)
            if not port:
                port = shader.CreateInput(self.name, _type(value) if value is not None else Sdf.ValueTypeNames.Token)
        port.GetAttr().SetDisplayName(str(self.key))
        return port

    @property
    def default_value(self):
        return self.port().Get()

    @default_value.setter
    def default_value(self, value):
        port = self.port(value)
        port.GetAttr().SetTypeName(_type(value))
        port.Set(value)

    def disconnect(self):
        self.port().DisconnectSource()


class Sockets:
    def __init__(self, node, output=False):
        self.node, self.output = node, output

    def __getitem__(self, key):
        return Socket(self.node, key, self.output)


class Node:
    def __init__(self, graph, kind):
        object.__setattr__(self, "shader", UsdShade.Shader.Define(
            graph.material.GetPrim().GetStage(), graph.material.GetPath().AppendChild(f"cycles_{len(graph.items)}")))
        self.shader.CreateIdAttr(kind)
        object.__setattr__(self, "inputs", Sockets(self))
        object.__setattr__(self, "outputs", Sockets(self, True))

    def __setattr__(self, key, value):
        kind = Sdf.ValueTypeNames.Asset if key == "image" else _type(value)
        self.shader.CreateInput("property:" + key, kind).Set(Sdf.AssetPath(value) if key == "image" else value)


class Graph:
    def __init__(self, material):
        self.material, self.items = material, []
        self.nodes = self
        self.principled = self.new("ShaderNodeBsdfPrincipled")
        self.output = self.new("ShaderNodeOutputMaterial")
        self.link(self.principled.outputs[0], self.output.inputs["Surface"])

    def new(self, kind):
        node = Node(self, kind)
        self.items.append(node)
        return node

    def __getitem__(self, name):
        return {"Principled BSDF": self.principled, "Material Output": self.output}[name]

    get = __getitem__

    def link(self, source, target):
        port = source.port()
        target.port().ConnectToSource(port)
        if target.node is self.output and target.key == "Surface":
            self.material.CreateSurfaceOutput("cycles").ConnectToSource(port)


def author(material, record, scene, images):
    mat = Graph(material)
    nodes, link = mat.nodes, mat.link
    bsdf = nodes.get("Principled BSDF").inputs
    color = record["color"]
    bsdf["Base Color"].default_value = color
    bsdf["Roughness"].default_value = record["rough"]
    bsdf["Metallic"].default_value = record["metal"]
    if color[3] < 1:
        bsdf["Transmission Weight"].default_value = .98
        bsdf["IOR"].default_value = 1.49
    if ":pane:" in record["name"]:
        # Window glass is thin: light goes straight through, and the rest is a sharp reflection.
        fresnel, clear = nodes.new("ShaderNodeFresnel"), nodes.new("ShaderNodeBsdfTransparent")
        gloss, mix = nodes.new("ShaderNodeBsdfGlossy"), nodes.new("ShaderNodeMixShader")
        clear.inputs[0].default_value = (.95, .98, .97, 1)
        gloss.inputs["Roughness"].default_value = 0
        # A pane is a box. Its far side needs the inverse index, or it turns into a mirror.
        side, index = nodes.new("ShaderNodeNewGeometry"), nodes.new("ShaderNodeMapRange")
        index.inputs["To Min"].default_value, index.inputs["To Max"].default_value = 1.45, 1/1.45
        link(side.outputs["Backfacing"], index.inputs["Value"])
        link(index.outputs["Result"], fresnel.inputs["IOR"])
        link(fresnel.outputs[0], mix.inputs[0])
        link(clear.outputs[0], mix.inputs[1])
        link(gloss.outputs[0], mix.inputs[2])
        link(mix.outputs[0], nodes["Material Output"].inputs["Surface"])
        return material
    if record["glow"] > 0:
        bsdf["Emission Color"].default_value = color
        bsdf["Emission Strength"].default_value = 4
        if scene == "patio" and not record["maps"]:
            # A lamp lights its room as a lamp does, but the camera sees it without glare.
            path, strength = nodes.new("ShaderNodeLightPath"), nodes.new("ShaderNodeMapRange")
            strength.inputs["To Min"].default_value, strength.inputs["To Max"].default_value = 30, 4
            link(path.outputs["Is Camera Ray"], strength.inputs["Value"])
            link(strength.outputs["Result"], bsdf["Emission Strength"])
    for role, key in record["maps"].items():
        if key == "hairline":
            # A large panel is flat. Its brush lines stretch the reflections, which a bump map turns into foil.
            bsdf["Anisotropic"].default_value = .8
            link(nodes.new("ShaderNodeTangent").outputs[0], bsdf["Tangent"])
            continue
        image = images[key]
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = str(image[0])
        output = tex.outputs["Color"]
        if role != "color":
            tex.colorspace = "Non-Color"
        if role == "color":
            mix = nodes.new("ShaderNodeMixRGB")
            mix.blend_type = "MULTIPLY"
            mix.inputs[0].default_value = 1
            link(output, mix.inputs[1])
            mix.inputs[2].default_value = color
            link(mix.outputs[0], bsdf["Base Color"])
            if image[1] == 4:
                link(tex.outputs["Alpha"], bsdf["Alpha"])
        elif role == "emissive":
            link(output, bsdf["Emission Color"])
            bsdf["Emission Strength"].default_value = record["glow"]
            if record["glow"] > 0:
                bsdf["Emission Strength"].default_value = .9
                # A lit screen shows its own picture and reflects little, or sunlight would wash it out.
                bsdf["Base Color"].default_value = (.01, .01, .01, 1)
                bsdf["Base Color"].disconnect()
        elif role == "normal":
            normal = nodes.new("ShaderNodeNormalMap")
            link(output, normal.inputs["Color"])
            link(normal.outputs[0], bsdf["Normal"])
        elif role == "orm":
            split = nodes.new("ShaderNodeSeparateColor")
            link(output, split.inputs[0])
            link(split.outputs[1], bsdf["Roughness"])
            link(split.outputs[2], bsdf["Metallic"])
        elif role in ("roughness", "metallic"):
            link(output, bsdf[role.title()])
    if not record["maps"] and record["glow"] <= 0 and color[3] == 1:
        weather(mat, record)
    if "/fixture:" in record["name"]:
        finish = record["name"].split(":")[1]
        if finish in ("leaf", "sage"):
            bsdf["Subsurface Weight"].default_value = .22
            bsdf["Subsurface Scale"].default_value = .00045
            bsdf["Subsurface Radius"].default_value = (.51, 1., .22)
        if finish == "steel":
            bsdf["Anisotropic"].default_value = .37
        if finish in ("smoke", "paint", "chalk"):
            bsdf["Coat Weight"].default_value = .29
            bsdf["Coat Roughness"].default_value = .12
    return material


COATED = {"iron", "paint", "lip", "enamel", "safety", "alloy", "graphite", "fins", "juniper", "marking"}


def weather(mat, record):
    """Give a plain finish rounded edges and the small flaws of a real one."""
    nodes, link = mat.nodes, mat.link
    bsdf = nodes["Principled BSDF"].inputs
    finish = record["name"].split("fixture:")[-1].split(":")[0]
    coated = finish in COATED
    place = nodes.new("ShaderNodeTexCoord").outputs["Object"]

    def noise(scale, detail=4):
        node = nodes.new("ShaderNodeTexNoise")
        node.inputs["Scale"].default_value, node.inputs["Detail"].default_value = scale, detail
        link(place, node.inputs["Vector"])
        return node.outputs[0]

    def ramp(value, low, high, start=0., end=1.):
        node = nodes.new("ShaderNodeMapRange")
        for key, number in zip(("From Min", "From Max", "To Min", "To Max"), (low, high, start, end)):
            node.inputs[key].default_value = number
        link(value, node.inputs["Value"])
        return node.outputs["Result"]

    def combine(operation, a, b):
        node = nodes.new("ShaderNodeMath")
        node.operation = operation
        link(a, node.inputs[0])
        if isinstance(b, (int, float)):
            node.inputs[1].default_value = b
        else:
            link(b, node.inputs[1])
        return node.outputs[0]

    def blend(mask, below, above):
        node = nodes.new("ShaderNodeMixRGB")
        link(mask, node.inputs[0])
        for socket, value in zip((node.inputs[1], node.inputs[2]), (below, above)):
            if isinstance(value, tuple):
                socket.default_value = value
            else:
                link(value, socket)
        return node.outputs[0]

    color, rough = tuple(record["color"]), record["rough"]
    edge = nodes.new("ShaderNodeBevel")
    edge.samples, edge.inputs["Radius"].default_value = 4, .003
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .16 if coated else .06
    bump.inputs["Distance"].default_value = .001
    link(noise(700 if coated else 260, 2), bump.inputs["Height"])
    link(edge.outputs[0], bump.inputs["Normal"])
    link(bump.outputs[0], bsdf["Normal"])
    patches = noise(7, 6)
    if not coated:
        link(ramp(patches, .3, .7, rough*.82, min(1, rough*1.25)), bsdf["Roughness"])
        link(blend(ramp(patches, .3, .7, 0, .22), color, (*[c*.72 for c in color[:3]], 1)), bsdf["Base Color"])
        return

    # Powder coat is not metal. Bare metal shows only where the edges have worn.
    flat = nodes.new("ShaderNodeNewGeometry")
    turn = nodes.new("ShaderNodeVectorMath")
    turn.operation = "DOT_PRODUCT"
    link(edge.outputs[0], turn.inputs[0])
    link(flat.outputs["True Normal"], turn.inputs[1])
    worn = combine("MULTIPLY", ramp(turn.outputs["Value"], .985, .90), ramp(noise(38, 8), .55, .66))
    up = nodes.new("ShaderNodeSeparateXYZ")
    link(flat.outputs["Normal"], up.inputs[0])
    dust = combine("MULTIPLY", ramp(up.outputs["Z"], -.4, 1, .05, .42), ramp(patches, .35, .7))
    coat = blend(ramp(noise(2.5, 5), .3, .7, 0, .5), color, tuple(min(1, c*1.35+.012) for c in color[:3])+(1,))
    link(blend(worn, blend(dust, coat, (.23, .205, .17, 1)), (.36, .35, .33, 1)), bsdf["Base Color"])
    link(worn, bsdf["Metallic"])
    grain = combine("ADD", ramp(noise(16, 8), .3, .7, .42, .66), combine("MULTIPLY", dust, .35))
    link(grain, bsdf["Roughness"])


def author_material(stage, material, part, images, scene=None, texture_paths=None):
    """Add a native render context while retaining the universal surface."""
    record = dict(name=part.name, color=part.color, rough=part.rough,
                  metal=part.metal, maps=part.maps, glow=part.glow)
    # PNGs load into Blender's four-channel byte buffer, including RGB source
    # files: Blender 4.0.2 IMB_initImBuf sets channels=4 (allocimbuf.cc).
    textures = {key: (str(texture_paths[key]) if texture_paths else f"{key}.png", 4)
                for key in images}
    return author(material, record, scene, textures)


def project(material):
    """Project authored shader fields for the Blender process (which has no USD)."""
    if not material.GetSurfaceOutput("cycles").GetConnectedSource():
        raise ValueError(f"No authored Cycles surface on {material.GetPath()}")
    nodes = []
    for prim in material.GetPrim().GetChildren():
        shader = UsdShade.Shader(prim)
        if not shader or not str(prim.GetName()).startswith("cycles_"):
            continue
        fields = dict(path=str(prim.GetPath()), id=shader.GetIdAttr().Get(), inputs=[])
        for port in shader.GetInputs():
            attr = port.GetAttr()
            value = port.Get()
            if isinstance(value, Sdf.AssetPath):
                value = value.path
            elif value is not None and not isinstance(value, (str, int, float, bool)):
                value = list(value)
            connection = port.GetConnectedSource()
            source = None
            if connection:
                source_port = connection[0].GetOutput(connection[1])
                source = [str(connection[0].GetPath()), source_port.GetAttr().GetDisplayName()]
            fields["inputs"].append(dict(name=str(port.GetBaseName()),
                                        socket=attr.GetDisplayName(), value=value, source=source))
        nodes.append(fields)
    return nodes


def author_geometry(mesh, part):
    """Attach native Cycles visibility and fabrication parameters to authored stock."""
    if "/fixture:" not in part.name:
        return
    key = part.name.split(":")[1]
    if key == "horizon":
        mesh.GetPrim().SetCustomDataByKey("cycles:visible_shadow", False)
        mesh.GetPrim().SetCustomDataByKey("cycles:visible_diffuse", False)
    points, _, _, faces = part.mesh
    if len(points) != 24 or len(faces) != 12 or key in ("floor", "ceiling", "lime"):
        return
    mesh.GetPrim().SetCustomDataByKey("cycles:fabrication", {
        "merge_distance": .00001, "dissolve_angle": .001,
        "radius": {"board": .009, "stone": .003, "steel": .005, "chalk": .0016,
                   "oak": .002, "linen": .0009}.get(key, .002),
        "edge_fraction": .44, "segments": 4, "profile": .5,
        "affect": "EDGES", "clamp_overlap": True})


def prepare(scene, model, draws=None, images=None):
    """Author Cycles' existing stock/detail variant on the retained scene."""
    from ..rendering.studio import detail
    if scene.has_variant("cycles"):
        return scene.parts("cycles")
    if draws is None:
        draws, images = scene.parts()
    modeled = any("/fixture:" in part.name for part in draws)
    detail([part for part in draws if "/fixture:" not in part.name] if modeled else draws,
           images, model)
    scene.stage.GetPrimAtPath("/World").SetCustomDataByKey("cycles:modeled", modeled)
    scene.add_variant("cycles", draws, images)
    return scene.parts("cycles")
