"""The Cycles adapter reads the authored material graph, including edits."""
from pxr import Usd, UsdShade

from embodiedosworld.scenes.cycles_materials import author, project


def test_cycles_material_projection_preserves_connections_and_stage_edits():
    stage = Usd.Stage.CreateInMemory()
    material = UsdShade.Material.Define(stage, '/Material')
    author(material, dict(name='object', color=(.2, .4, .7, 1.), rough=.37,
                          metal=.61, glow=-1., maps={}), None, {})
    shader = UsdShade.Shader(stage.GetPrimAtPath('/Material/cycles_0'))
    shader.GetInput('socket_Roughness').Set(.8)
    nodes = project(material)
    principled = next(node for node in nodes if node['id'] == 'ShaderNodeBsdfPrincipled')
    roughness = next(port for port in principled['inputs'] if port['socket'] == 'Roughness')
    assert roughness['value'] == .8
    output = next(node for node in nodes if node['id'] == 'ShaderNodeOutputMaterial')
    surface = next(port for port in output['inputs'] if port['socket'] == 'Surface')
    assert surface['source'] == ['/Material/cycles_0', '0']
