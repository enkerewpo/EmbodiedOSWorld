"""Author a retained, Z-up USD scene for the optional OVRTX renderer."""

from pathlib import Path
import struct

import numpy as np

RGB_VAR = "HdrColor"
DEPTH_VAR = "Depth"
MODE = "RealTimePathTracing"
OFFLINE_MODE = "PathTracing"
REFERENCE_SPP = 32


def row_transform(position, rotation):
    """Convert a MuJoCo local-to-world rotation to USD's row-vector convention."""
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = np.asarray(rotation).reshape(3, 3).T
    matrix[3, :3] = position
    return matrix


def light_transform(position, direction):
    """USD lights emit along local -Z."""
    z = -np.asarray(direction, dtype=float)
    z /= np.linalg.norm(z)
    x = np.cross([0, 1, 0] if abs(z[2]) > .99 else [0, 0, 1], z)
    x /= np.linalg.norm(x)
    return row_transform(position, np.column_stack((x, np.cross(z, x), z)))


def _values(array, fmt=".9g"):
    return ", ".join(format(x, fmt) for x in np.asarray(array).flat)


def _tuple(array, fmt=".9g"):
    return f"({_values(array, fmt)})"


def _rows(array, fmt=".9g"):
    return ", ".join(_tuple(row, fmt) for row in array)


def _matrix(out, transform, indent="        "):
    print(f'{indent}matrix4d xformOp:transform = ({_rows(transform, ".17g")})', file=out)
    print(f'{indent}uniform token[] xformOpOrder = ["xformOp:transform"]', file=out)


def _camera(out, index, model, data, width, height):
    # Both cameras use +X right, +Y up, -Z forward locally. The USD aperture
    # ratio equals the output ratio, so its centered pinhole has the same fov.
    name = f"Camera_{index}"
    print(f'    def Camera "{name}" {{', file=out)
    print('        token projection = "perspective"', file=out)
    vertical = 20.0
    focal = vertical / (2 * np.tan(np.deg2rad(model.cam_fovy[index]) / 2))
    extent = model.stat.extent
    print(f'        float horizontalAperture = {vertical * width / height:.9g}', file=out)
    print(f'        float verticalAperture = {vertical:.9g}', file=out)
    print(f'        float focalLength = {focal:.9g}', file=out)
    print('        float fStop = 0', file=out)
    # Keep radiometry explicit: fStop above controls blur, not exposure.
    print('        float exposure:fStop = 1', file=out)
    # Keep the native HDR AOV unexposed; the common AgX stage applies EV once.
    print('        float exposure:time = 1', file=out)
    print('        token omni:rtx:post:tonemap:operator = "raw"', file=out)
    print('        float exposure:iso = 100', file=out)
    print('        bool omni:rtx:autoExposure:enabled = false', file=out)
    print(f'        float2 clippingRange = ({extent * model.vis.map.znear:.9g}, '
          f'{extent * model.vis.map.zfar:.9g})', file=out)
    _matrix(out, row_transform(data.cam_xpos[index], data.cam_xmat[index]))
    print('    }', file=out)


def _products(out, cameras, width, height, mode):
    print('def Scope "Render" {', file=out)
    for source in (RGB_VAR, DEPTH_VAR):
        print(f'    def RenderVar "{source}" {{', file=out)
        print(f'        string sourceName = "{source}"', file=out)
        print('        uniform token sourceType = "raw"\n    }', file=out)
    for index in cameras.values():
        print(f'    def RenderProduct "Camera_{index}" {{', file=out)
        print(f'        rel camera = </World/Camera_{index}>', file=out)
        print(f'        int2 resolution = ({width}, {height})', file=out)
        print('        float pixelAspectRatio = 1', file=out)
        print(f'        rel orderedVars = [</Render/{RGB_VAR}>, </Render/{DEPTH_VAR}>]', file=out)
        print(f'        token omni:rtx:rendermode = "{mode}"', file=out)
        if mode == OFFLINE_MODE:
            print(f'        uint omni:rtx:pt:samplesPerPixel = {REFERENCE_SPP}', file=out)
            print(f'        int omni:rtx:pt:samplesPerIteration = {REFERENCE_SPP}', file=out)
            print('        bool omni:rtx:pt:adaptiveSampling:enabled = false', file=out)
            # The native light-sampling cache produces biased horizontal bands
            # on the floor, even with denoising and radiance caching disabled.
            print('        bool omni:rtx:pt:lightCache:enabled = false', file=out)
            print('        uint omni:rtx:pt:limits:maxBounces = 10', file=out)
        else:
            print('        uint omni:rtx:rtpt:maxBounces = 10', file=out)
            # Trace the full physical roughness range instead of terminating
            # rough diffuse paths in the native approximation cache.
            print('        float omni:rtx:rtpt:maxRoughness = 1', file=out)
            print('        bool omni:rtx:rtpt:cached:terminatePathOnFirstDiffuseHit = false', file=out)
        print('        int omni:rtx:dlss:frameGenerationInterpolatedFrameCount = 0', file=out)
        print('    }', file=out)
    print('}', file=out)


class _Materials:
    def __init__(self, out, directory, images):
        self.out, self.directory, self.images = out, directory, images
        self.materials, self.textures = {}, {}

    def _image(self, key):
        from PIL import Image

        if key not in self.textures:
            name = f"Texture_{len(self.textures)}.png"
            Image.fromarray(self.images[key]).save(self.directory / name)
            self.textures[key] = name
        return self.textures[key]

    def path(self, part):
        # Cycles treats authored scalar factors as scene-linear.
        material = (tuple(part.color), float(part.rough), float(part.metal),
                    float(part.emission), tuple(sorted(part.maps.items())))
        if material not in self.materials:
            self.materials[material] = f"Material_{len(self.materials)}"
        return f"/Materials/{self.materials[material]}"

    def _write_texture(self, base, shader, channel, key, color_space, scale=None, bias=None):
        out = self.out
        print(f'        def Shader "{shader}" {{', file=out)
        print('            uniform token info:id = "UsdUVTexture"', file=out)
        print(f'            asset inputs:file = @{self._image(key)}@', file=out)
        print(f'            token inputs:sourceColorSpace = "{color_space}"', file=out)
        print('            token inputs:wrapS = "repeat"\n            token inputs:wrapT = "repeat"', file=out)
        print(f'            float2 inputs:st.connect = <{base}/UV.outputs:result>', file=out)
        if scale is not None:
            print(f'            float4 inputs:scale = {_tuple(scale)}', file=out)
        if bias is not None:
            print(f'            float4 inputs:bias = {_tuple(bias)}', file=out)
        dtype = "float3" if channel == "rgb" else "float"
        print(f'            {dtype} outputs:{channel}\n        }}', file=out)

    def write(self):
        out = self.out
        print('def Scope "Materials" {', file=out)
        for (color, rough, metallic, emission, maps), name in self.materials.items():
            base = f"/Materials/{name}"
            mapping = dict(maps)
            channels = {}
            for role, (input_name, kind) in {
                "color": ("diffuseColor", "color3f"), "normal": ("normal", "normal3f"),
                "roughness": ("roughness", "float"), "metallic": ("metallic", "float"),
                "occlusion": ("occlusion", "float"), "emissive": ("emissiveColor", "color3f"),
            }.items():
                packed = {"roughness": "g", "metallic": "b", "occlusion": "r"}.get(role)
                if role in mapping:
                    key, channel = mapping[role], "rgb" if role in ("color", "normal", "emissive") else "r"
                elif packed is not None and "orm" in mapping:
                    key, channel = mapping["orm"], packed
                else:
                    continue
                channels[role] = (input_name, kind, key, channel)
            print(f'    def Material "{name}" {{', file=out)
            print(f'        token outputs:surface.connect = <{base}/Surface.outputs:surface>', file=out)
            print('        def Shader "Surface" {', file=out)
            print('            uniform token info:id = "UsdPreviewSurface"', file=out)
            print(f'            color3f inputs:diffuseColor = {_tuple(color[:3])}', file=out)
            print(f'            float inputs:roughness = {np.clip(rough, 0, 1):.9g}', file=out)
            print(f'            float inputs:metallic = {np.clip(metallic, 0, 1):.9g}', file=out)
            if color[3] < 1:
                print(f'            float inputs:opacity = {max(color[3], 0):.9g}', file=out)
            if emission > 0:
                # Cycles emits the authored surface color at scalar strength 4.
                print(f'            color3f inputs:emissiveColor = {_tuple(np.asarray(color[:3])*emission)}', file=out)
            for role, (input_name, kind, _key, channel) in channels.items():
                print(f'            {kind} inputs:{input_name}.connect = <{base}/{role}.outputs:{channel}>', file=out)
            print('            token outputs:surface\n        }', file=out)
            if channels:
                print('        def Shader "UV" {\n'
                      '            uniform token info:id = "UsdPrimvarReader_float2"\n'
                      '            token inputs:varname = "st"\n'
                      '            float2 outputs:result\n        }', file=out)
            for role, (_name, _kind, key, channel) in channels.items():
                # Source normals are already OpenGL tangent-space normals
                # (nor_gl maps, or patina's -dx,+dy). The UV origin conversion
                # restores that basis; inverting green would reverse relief.
                scale = (color if role == "color" else (2., 2., 2., 1.) if role == "normal"
                         else (emission, emission, emission, 1.) if role == "emissive" else None)
                bias = (-1., -1., -1., 0.) if role == "normal" else None
                self._write_texture(base, role, channel, key, "sRGB" if role == "color" else "raw", scale, bias)
            print('    }', file=out)
        print('}', file=out)


def _mesh(out, index, part, transform, material):
    positions, normals, uv, faces = part.mesh
    print(f'    def Mesh "Mesh_{index}" (prepend apiSchemas = ["MaterialBindingAPI"]) {{', file=out)
    print('        uniform token subdivisionScheme = "none"\n        uniform bool doubleSided = true', file=out)
    # This SDK needs the mesh flag for opaque backdrops with several lights;
    # shadowLink alone does not consistently remove their shadow. Applying it
    # to translucent glazing also changes depth/segmentation, so glazing keeps
    # only the light-side exclusion below and retains its original depth.
    if not part.cast_shadow and part.color[3] >= .999:
        print('        bool primvars:doNotCastShadows = true', file=out)
    if not part.visible_secondary:
        # Cycles hides this emissive scenery card from diffuse transport.
        # The SDK's secondary-ray flag retains its camera/depth appearance.
        print('        bool primvars:invisibleToSecondaryRays = true', file=out)
    print(f'        rel material:binding = <{material}>', file=out)
    print(f'        point3f[] points = [{_rows(positions)}]', file=out)
    print(f'        int[] faceVertexCounts = [{", ".join(["3"] * len(faces))}]', file=out)
    print(f'        int[] faceVertexIndices = [{_values(faces, "d")}]', file=out)
    print(f'        normal3f[] normals = [{_rows(normals)}] (interpolation = "vertex")', file=out)
    if part.maps:
        # Studio's images and UVs start at the top left; USD starts at the
        # bottom left. Keep shared mesh data intact for the other renderers.
        st = np.array(uv, copy=True)
        st[:, 1] = 1-st[:, 1]
        print(f'        texCoord2f[] primvars:st = [{_rows(st)}] (interpolation = "vertex")', file=out)
    bounds = (np.min(positions, axis=0), np.max(positions, axis=0))
    print(f'        float3[] extent = [{_rows(bounds)}]', file=out)
    _matrix(out, transform)
    print('    }', file=out)


def _shadow_link(out, excluded):
    # OVRTX's UsdLux shadowLink excludes shadow casters, without changing
    # camera, reflection or depth visibility (unlike a transparent material).
    if excluded:
        print('        uniform bool collection:shadowLink:includeRoot = true', file=out)
        print(f'        rel collection:shadowLink:excludes = [{", ".join(f"<{path}>" for path in excluded)}]', file=out)


def _light(out, name, light, shadow_excludes=()):
    kind = dict(sun="DistantLight", disk="DiskLight", rectangle="RectLight", point="SphereLight")[light.kind]
    physical = ', "PhysicalLightIlluminantAPI"' if light.ies else ''
    print(f'    def {kind} "{name}" (prepend apiSchemas = ["ShadowAPI", "ShapingAPI"{physical}]) {{', file=out)
    print(f'        color3f inputs:color = {_tuple(light.color)}', file=out)
    # This SDK expects Lambert-normalized intensity (including distant lights).
    # The 1/pi conversion was checked with isolated sun and sky HDR captures;
    # it is a unit conversion shared by all scenes, not an exposure correction.
    # Physical IES consumes directional intensity; it already accounts for emitter area.
    intensity = light.power * light.ies_scale / (4*np.pi) if light.ies else light.power / np.pi
    print(f'        float inputs:intensity = {intensity:.9g}', file=out)
    print(f'        bool inputs:normalize = {str(not light.ies).lower()}', file=out)
    print('        bool inputs:shadow:enable = true', file=out)
    if light.kind == "sun":
        print(f'        float inputs:angle = {np.degrees(light.angle):.9g}', file=out)
    elif light.kind == "rectangle":
        print(f'        float inputs:width = {light.size[0]:.9g}', file=out)
        print(f'        float inputs:height = {light.size[1]:.9g}', file=out)
    else:
        print(f'        float inputs:radius = {light.size[0]/2:.9g}', file=out)
    if light.ies:
        print('        asset inputs:shaping:ies:file = @opal.ies@', file=out)
        print('        bool inputs:shaping:ies:normalize = false', file=out)
    _shadow_link(out, shadow_excludes)
    _matrix(out, light_transform(light.position, light.direction))
    print('    }', file=out)


def _lights(out, rig, shadow_excludes=()):
    for i, light in enumerate(rig.lights):
        _light(out, f"Light_{i}", light, shadow_excludes)


def _write_hdr(path, pixels):
    """Write linear RGB as Radiance RGBE without an optional image dependency."""
    pixels = np.maximum(np.asarray(pixels, dtype=np.float32), 0.)
    height, width, _ = pixels.shape
    _, exponent = np.frexp(pixels.max(axis=2))
    rgbe = np.empty((height, width, 4), np.uint8)
    rgbe[:, :, :3] = np.minimum(np.ldexp(pixels, 8-exponent[:, :, None]), 255).astype(np.uint8)
    rgbe[:, :, 3] = np.where(pixels.max(axis=2) > 0, exponent+128, 0).astype(np.uint8)
    with path.open("wb") as stream:
        stream.write(f"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {height} +X {width}\n".encode("ascii"))
        for row in rgbe:
            stream.write(struct.pack(">BBH", 2, 2, width))
            for channel in row.T:
                for start in range(0, width, 127):
                    block = channel[start:start+127]
                    stream.write(bytes([len(block)]))
                    stream.write(block.tobytes())


def _environment(out, rig, enabled, shadow_excludes):
    print('    def DomeLight "Environment" (prepend apiSchemas = ["ShadowAPI"]) {', file=out)
    print(f'        bool visibleInPrimaryRay = {str(rig.visible_background).lower()}', file=out)
    print(f'        float inputs:intensity = {rig.environment_strength if enabled else 0.:.9g}', file=out)
    print('        bool inputs:shadow:enable = true', file=out)
    _shadow_link(out, shadow_excludes)
    # The SDK already orients domes to the stage up axis. Its panorama center
    # differs from Blender by 180 degrees about Z; do not rotate Y-up again.
    _matrix(out, row_transform([0, 0, 0], [[-1, 0, 0], [0, -1, 0], [0, 0, 1]]))
    if enabled:
        print('        asset inputs:texture:file = @Environment.hdr@', file=out)
        print('        token inputs:texture:format = "latlong"', file=out)
    print('    }', file=out)


def write_scene(path, model, data, width, height, *, environment=True, mode=MODE):
    """Write topology/materials at startup; return camera and dynamic geom paths."""
    from .studio import parts
    from .lighting import build_lighting, IES
    from .ibl import _radiance

    if mode not in (MODE, OFFLINE_MODE):
        raise ValueError(f"Unknown OVRTX mode: {mode}")
    path = Path(path)
    draws, images = parts(model)
    if not draws:
        raise ValueError("OVRTX requires renderable triangle geometry")
    cameras = {model.camera(i).name: i for i in range(model.ncam) if model.camera(i).name}
    if not cameras:
        raise ValueError("OVRTX requires at least one named camera")
    if width < 1 or height < 1:
        raise ValueError("OVRTX image dimensions must be positive")
    dynamic = {}
    # A mocap body can have no joints, so the welded-to-world render flag
    # alone cannot tell whether it and its descendants may change pose.
    moving = np.logical_or(model.body_weldid != 0, model.body_mocapid >= 0)
    for body in range(1, model.nbody):
        moving[body] |= moving[model.body_parentid[body]]
    rig = build_lighting(model, data, environment_image=None if environment else ".")
    hdr = Path(rig.environment_image) if environment else None
    shadow_excludes = tuple(f"/World/Mesh_{i}" for i, part in enumerate(draws) if not part.cast_shadow)
    if hdr is not None:
        _write_hdr(path.parent/"Environment.hdr", np.minimum(_radiance(hdr), rig.environment_clamp))
    (path.parent/"opal.ies").write_text(IES)
    with path.open("w", encoding="utf-8") as out:
        materials = _Materials(out, path.parent, images)
        print('#usda 1.0\n(\n    defaultPrim = "World"\n    metersPerUnit = 1\n    upAxis = "Z"\n)', file=out)
        print('def Xform "World" {', file=out)
        _environment(out, rig, hdr is not None, shadow_excludes)
        _lights(out, rig, shadow_excludes)
        for index in cameras.values():
            _camera(out, index, model, data, width, height)
        for index, part in enumerate(draws):
            geom = part.geom
            if not len(part.mesh[0]) or not len(part.mesh[3]):
                continue
            transform = np.eye(4) if geom is None else row_transform(data.geom_xpos[geom], data.geom_xmat[geom])
            _mesh(out, index, part, transform, materials.path(part))
            if geom is not None and moving[model.geom_bodyid[geom]]:
                dynamic[f"/World/Mesh_{index}"] = geom
        print('}', file=out)
        materials.write()
        _products(out, cameras, width, height, mode)
    return cameras, dynamic, hdr.name if hdr is not None else None

