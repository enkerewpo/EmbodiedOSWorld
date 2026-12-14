"""Author a retained, Z-up USD scene for the optional OVRTX renderer."""

from pathlib import Path
import shutil

import numpy as np

RGB_VAR = "LdrColor"
DEPTH_VAR = "DistanceToImagePlaneSD"
MODE = "RealTimePathTracing"
OFFLINE_MODE = "PathTracing"
REFERENCE_SPP = 32


def row_transform(position, rotation):
    """Convert a MuJoCo local-to-world rotation to USD's row-vector convention."""
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = np.asarray(rotation).reshape(3, 3).T
    matrix[3, :3] = position
    return matrix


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
            print('        uint omni:rtx:pt:limits:maxBounces = 4', file=out)
        else:
            print('        uint omni:rtx:rtpt:maxBounces = 4', file=out)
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
        material = (tuple(part.color), float(part.rough), float(part.metal),
                    float(part.glow), tuple(sorted(part.maps.items())))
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
        for (color, rough, metallic, glow, maps), name in self.materials.items():
            base = f"/Materials/{name}"
            mapping = dict(maps)
            channels = {}
            for role, (input_name, kind) in {
                "color": ("diffuseColor", "color3f"), "normal": ("normal", "normal3f"),
                "roughness": ("roughness", "float"), "metallic": ("metallic", "float"),
                "occlusion": ("occlusion", "float"),
            }.items():
                packed = {"roughness": "g", "metallic": "b", "occlusion": "r"}.get(role)
                if role in mapping:
                    key, channel = mapping[role], "rgb" if role in ("color", "normal") else "r"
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
            if glow > 0:
                print(f'            color3f inputs:emissiveColor = {_tuple(np.asarray(color[:3]) * glow)}', file=out)
            for role, (input_name, kind, _key, channel) in channels.items():
                print(f'            {kind} inputs:{input_name}.connect = <{base}/{role}.outputs:{channel}>', file=out)
            print('            token outputs:surface\n        }', file=out)
            if channels:
                print('        def Shader "UV" {\n'
                      '            uniform token info:id = "UsdPrimvarReader_float2"\n'
                      '            token inputs:varname = "st"\n'
                      '            float2 outputs:result\n        }', file=out)
            for role, (_name, _kind, key, channel) in channels.items():
                scale = color if role == "color" else (2., 2., 2., 1.) if role == "normal" else None
                bias = (-1., -1., -1., 0.) if role == "normal" else None
                self._write_texture(base, role, channel, key, "sRGB" if role == "color" else "raw", scale, bias)
            print('    }', file=out)
        print('}', file=out)


def _mesh(out, index, part, transform, material):
    positions, normals, uv, faces = part.mesh
    print(f'    def Mesh "Mesh_{index}" (prepend apiSchemas = ["MaterialBindingAPI"]) {{', file=out)
    print('        uniform token subdivisionScheme = "none"\n        uniform bool doubleSided = true', file=out)
    print(f'        rel material:binding = <{material}>', file=out)
    print(f'        point3f[] points = [{_rows(positions)}]', file=out)
    print(f'        int[] faceVertexCounts = [{", ".join(["3"] * len(faces))}]', file=out)
    print(f'        int[] faceVertexIndices = [{_values(faces, "d")}]', file=out)
    print(f'        normal3f[] normals = [{_rows(normals)}] (interpolation = "vertex")', file=out)
    if part.maps:
        print(f'        texCoord2f[] primvars:st = [{_rows(uv)}] (interpolation = "vertex")', file=out)
    bounds = (np.min(positions, axis=0), np.max(positions, axis=0))
    print(f'        float3[] extent = [{_rows(bounds)}]', file=out)
    _matrix(out, transform)
    print('    }', file=out)


def write_scene(path, model, data, width, height, *, environment=True, mode=MODE):
    """Write topology/materials at startup; return camera and dynamic geom paths."""
    from .studio import PARK, STUDIO, parts, real_room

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
    hdr = (PARK if real_room(model) and PARK.is_file() else STUDIO) if environment else None
    if hdr is not None:
        shutil.copyfile(hdr, path.parent / "Environment.hdr")
    with path.open("w", encoding="utf-8") as out:
        materials = _Materials(out, path.parent, images)
        print('#usda 1.0\n(\n    defaultPrim = "World"\n    metersPerUnit = 1\n    upAxis = "Z"\n)', file=out)
        print('def Xform "World" {', file=out)
        print('    def DomeLight "Environment" {', file=out)
        print('        bool visibleInPrimaryRay = false', file=out)
        if hdr is not None:
            print('        asset inputs:texture:file = @Environment.hdr@', file=out)
            print('        token inputs:texture:format = "latlong"', file=out)
        else:
            print('        float inputs:intensity = 1', file=out)
        print('    }', file=out)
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

