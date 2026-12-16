"""Device-free adapter boundary recorders; no renderer or Blender is initialized."""
from io import StringIO
from types import SimpleNamespace as NS
from unittest.mock import patch


def filament_records(module, rig, fast, display=None):
    records = []
    class Lamp:
        def __init__(self, params):
            self.record = dict(params)
            records.append(self.record)
        def set_active(self, active): self.record['active'] = active
        def set_pose(self, position, direction):
            self.record.update(position=list(position), direction=list(direction))
    rf = NS(LightParams=lambda **kw: kw, LightType=NS(
        LIGHT_SPOT='spot', LIGHT_DIRECTIONAL='directional', LIGHT_IMAGE='image'))
    renderer = NS(context=NS(create_light=Lamp), scene=lambda name: NS(add_light=lambda light: None))
    owner = NS(renderer=renderer, fast=fast, rig=rig, display=display, textures={'ibl': 'image-texture'})
    with patch.object(module, 'rf', rf):
        module.Filament._light(owner)
    return records


class Socket:
    default_value = None
class Nodes(dict):
    def __init__(self):
        super().__init__(Background=NS(inputs=[Socket(), Socket()]),
                         Emission=NS(inputs={'Strength': Socket()}))
        self.created = []
    def new(self, kind):
        node = NS(kind=kind, inputs={'Strength': Socket()} if kind == 'ShaderNodeTexIES' else [Socket(), Socket()], outputs=[Socket()])
        self.created.append(node)
        return node
class Tree:
    def __init__(self):
        self.nodes = Nodes()
        self.connections = []
        self.links = NS(new=lambda a, b: self.connections.append((a, b)))


def cycles_records(apply, cfg, settings=None):
    lamps = []
    def light(name, kind):
        return NS(name=name, type=kind, node_tree=Tree())
    def make(name, lamp):
        ob = NS(name=name, data=lamp)
        lamps.append(ob)
        return ob
    class Vector:
        def __init__(self, value): self.value = value
        def to_track_quat(self, *axes): return self
        def to_euler(self): return list(self.value)
    texts = []
    def text(name):
        return NS(name=name, write=lambda value: texts.append(value))
    class Matrix:
        def __init__(self, value): self.value = value
        def transposed(self): return self.value
    bpy = NS(data=NS(images=NS(load=lambda path: path), lights=NS(new=light), texts=NS(new=text)))
    scene = NS(world=NS(node_tree=Tree()), view_settings=NS(), cycles=NS())
    with patch.dict('sys.modules', bpy=bpy, mathutils=NS(Vector=Vector, Matrix=Matrix)):
        if settings is None:
            apply(scene, cfg, make)
        else:
            apply(scene, cfg, settings, make)
    result = []
    for ob in lamps:
        item = {k: v for k, v in vars(ob.data).items() if k != 'node_tree'}
        if hasattr(ob, 'matrix_world'):
            matrix = ob.matrix_world
            item.update(location=list(matrix[3][:3]), direction=[-x for x in matrix[2][:3]])
        else:
            item.update(location=list(ob.location), direction=list(ob.rotation_euler))
        nodes = ob.data.node_tree.nodes.created
        if nodes:
            item['ies'] = dict(mode=nodes[0].mode,
                               strength=nodes[0].inputs['Strength'].default_value)
            if nodes[0].mode == 'INTERNAL': item['ies']['name'] = nodes[0].ies.name
            else: item['ies']['filepath'] = nodes[0].filepath
        result.append(item)
    nodes = scene.world.node_tree.nodes
    return dict(lights=result, environment_image=nodes.created[0].image,
                environment_clamp=list(nodes.created[1].inputs[1].default_value),
                environment_strength=nodes['Background'].inputs[1].default_value,
                view=vars(scene.view_settings), cycles=vars(scene.cycles), ies_texts=texts)


def ovrtx_records(module, rig):
    out = StringIO()
    module._lights(out, rig)
    module._environment(out, rig, True, ())
    return out.getvalue()
