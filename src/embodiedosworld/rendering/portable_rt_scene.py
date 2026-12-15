"""Shared geometry and camera contract for the optional native ray tracers."""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np


SAMPLES_PER_PIXEL = 64
MAX_BOUNCES = 4
ATROUS_PASSES = 5
COLOR_FILTER = f"demodulated-atrous-{ATROUS_PASSES}-depth-normal-variance-fxaa-2x2"


@cache
def _environment(path, strength, clamp):
    from .ibl import _radiance
    # Integrate small HDR texel blocks, retaining the physical panorama rather
    # than a local unoccluded irradiance approximation.
    image = np.minimum(_radiance(Path(path)), clamp)
    h, w = image.shape[:2]
    factor = max(1, (w+2047)//2048)
    # Area-average partial edge blocks too, without dropping panorama coverage.
    if factor > 1:
        rows, cols = np.arange(0,h,factor), np.arange(0,w,factor)
        image = np.add.reduceat(np.add.reduceat(image,rows,axis=0),cols,axis=1)
        counts = np.minimum(factor,h-rows)[:,None]*np.minimum(factor,w-cols)[None,:]
        image = image/counts[...,None]
    image = image*strength
    h,w = image.shape[:2]
    packet = np.zeros((-(-h*w//4)+1,4,4),np.float32)  # four texels in each packet
    packet[:-1].reshape(-1,4)[:h*w,:3] = image.reshape(-1,3)
    packet[-1,0] = [0,w,h,4]  # first texel is filled when direct lights are prepended
    packet.setflags(write=False)
    return packet


@dataclass(frozen=True)
class Mesh:
    """Immutable local-space triangle mesh and linear surface parameters."""
    positions: np.ndarray
    triangles: np.ndarray
    rgb: np.ndarray
    roughness: float
    metallic: float
    normals: np.ndarray | None = None
    uv: np.ndarray | None = None
    texture: np.ndarray | None = None
    casts_shadow: bool = True
    emission: float = 0.
    roughness_texture: np.ndarray | None = None


def mesh_normals(normals, positions):
    """Normalize authored normals; zero means use the triangle's geometric normal."""
    if normals is None:
        return np.zeros_like(positions, dtype=np.float32)
    result = np.array(normals, dtype=np.float32, order="C", copy=True)
    if result.shape != positions.shape or not np.isfinite(result).all():
        raise ValueError("Invalid portable RT vertex normals")
    length = np.linalg.norm(result, axis=1, keepdims=True)
    np.divide(result, length, out=result, where=length > 1e-12)
    result[length[:, 0] <= 1e-12] = 0
    return result


def mesh_uv(uv, positions):
    result = np.zeros((len(positions), 2), dtype=np.float32) if uv is None else np.ascontiguousarray(uv, dtype=np.float32)
    if result.shape != (len(positions), 2) or not np.isfinite(result).all():
        raise ValueError("Invalid portable RT vertex UVs")
    return result


def color_texture(pixels):
    """Preserve the source sRGB texels; decode and filter only at the ray hit."""
    pixels = np.asarray(pixels)
    if pixels.ndim == 2:
        pixels = np.repeat(pixels[..., None], 3, axis=-1)
    if (pixels.ndim != 3 or pixels.shape[2] not in (3, 4) or pixels.dtype != np.uint8
            or min(pixels.shape[:2]) < 1 or pixels.shape[0] * pixels.shape[1] >= 2**32):
        raise ValueError("Invalid portable RT color texture")
    rgba = np.full((*pixels.shape[:2], 4), 255, dtype=np.uint8)
    rgba[..., :pixels.shape[2]] = pixels
    rgba.setflags(write=False)
    return rgba


class RigidScene:
    """Retain geometry; only MuJoCo geom rigid transforms change after creation."""

    material_mode = "opaque-pbr-color-texture"

    def __init__(self, model, data):
        from .studio import parts
        from .lighting import build_lighting

        if model.nflex:
            raise ValueError("Portable hardware RT does not yet support deformable flex geometry")
        draws, images = parts(model)
        self.model = model
        self.lighting = build_lighting(model, data)
        self.exposure = 1.  # the common HDR output stage applies the rig's EV
        self.environment = _environment(self.lighting.environment_image,
                                        self.lighting.environment_strength,
                                        self.lighting.environment_clamp)
        meshes, geom_ids, textures = [], [], {}
        for part in draws:
            vertices, normals, uv, faces = part.mesh
            if not len(vertices) or not len(faces):
                continue
            if part.color[3] <= 0:
                continue
            if part.color[3] < .999:
                raise ValueError(f"Portable hardware RT does not yet support translucent geometry: {part.name}")
            if "emissive" in part.maps:
                raise ValueError(f"Portable hardware RT does not yet support emissive textures: {part.name}")
            vertices = np.ascontiguousarray(vertices, dtype=np.float32)
            indices = np.asarray(faces)
            if (vertices.ndim != 2 or vertices.shape[1] != 3 or not np.isfinite(vertices).all()
                    or indices.ndim != 2 or indices.shape[1] != 3 or indices.dtype.kind not in "iu"
                    or int(indices.min()) < 0 or int(indices.max()) >= len(vertices)):
                raise ValueError(f"Unsupported triangle geometry: {part.name}")
            faces = np.ascontiguousarray(indices, dtype=np.uint32)
            normals = mesh_normals(normals, vertices)
            uv = mesh_uv(uv, vertices)
            rgb = np.asarray(part.color[:3], dtype=np.float32)
            texture = None
            if "color" in part.maps:
                key = part.maps["color"]
                if key not in textures:
                    textures[key] = color_texture(images[key])
                texture = textures[key]
            roughness_texture = None
            role = "roughness" if "roughness" in part.maps else "orm" if "orm" in part.maps else None
            if role:
                key = (role, part.maps[role])
                if key not in textures:
                    pixels = images[part.maps[role]]
                    # Cycles Non-Color: ORM green; scalar RGB maps use luminance.
                    if pixels.ndim == 3:
                        pixels = (pixels[..., 1] if role == "orm" else
                                  np.rint(pixels[..., :3] @ np.array([.2126, .7152, .0722])))
                    textures[key] = color_texture(np.asarray(pixels, dtype=np.uint8))
                roughness_texture = textures[key]
            rgb = np.ascontiguousarray(np.clip(rgb, 0, 1), dtype=np.float32)
            for array in (vertices, faces, rgb, normals, uv):
                array.setflags(write=False)
            meshes.append(Mesh(vertices, faces, rgb, float(np.clip(part.rough, .03, 1)),
                               float(np.clip(part.metal, 0, 1)), normals, uv, texture, part.cast_shadow, part.emission, roughness_texture))
            geom_ids.append(-1 if part.geom is None else int(part.geom))
        if not meshes:
            raise ValueError("Portable hardware RT requires renderable triangles")
        self.meshes = tuple(meshes)
        ids = np.asarray(geom_ids, dtype=np.intp)
        self._rows = np.flatnonzero(ids >= 0)
        self._ids = ids[self._rows]
        self._identities = np.broadcast_to(np.eye(4, dtype=np.float32), (len(ids), 4, 4))
        self._cameras = {model.camera(i).name: i for i in range(model.ncam) if model.camera(i).name}
        if not self._cameras:
            raise ValueError("Portable hardware RT requires a named camera")

    def transforms(self, data):
        transforms = self._identities.copy()
        transforms[self._rows, :3, :3] = data.geom_xmat[self._ids].reshape(-1, 3, 3)
        transforms[self._rows, :3, 3] = data.geom_xpos[self._ids]
        return transforms

    def lights(self, data):
        """Radiometric emitters followed by a visibility-tested HDR panorama."""
        from .lighting import IES_SAMPLES
        direct = self.lighting.lights
        profile = np.zeros((len(IES_SAMPLES) if any(l.ies for l in direct) else 0,4,4),np.float32)
        if len(profile):
            profile[:,0,:2] = IES_SAMPLES
        result = np.zeros((len(direct),4,4),np.float32)
        for record, light in zip(result,direct):
            record[0,:3] = light.position
            record[0,3] = dict(sun=0,point=1,disk=2,rectangle=3)[light.kind]
            direction = np.asarray(light.direction,float)
            record[1,:3] = direction/np.linalg.norm(direction)
            record[1,3] = light.ies
            record[2,:3] = np.asarray(light.color)*light.power
            record[2,3] = np.tan(light.angle/2) if light.kind == "sun" else light.size[0]/2
            record[3,0] = light.size[1]/2
            record[3,1] = light.ies_scale if light.ies else 0.
            if light.ies:
                record[3,2:] = [len(direct), len(profile)]
        result = np.concatenate((result,profile,self.environment))
        result[-1,0,0] = len(direct)+len(profile)
        result[-1,1,0] = len(direct)
        return result

    def camera(self, data, name, width, height):
        i = self._cameras[name]
        f = .5*height / np.tan(np.deg2rad(self.model.cam_fovy[i])*.5)
        return (np.ascontiguousarray(data.cam_xpos[i], dtype=np.float32),
                np.ascontiguousarray(data.cam_xmat[i].reshape(3, 3), dtype=np.float32),
                np.array([[f, 0, (width-1)/2], [0, f, (height-1)/2], [0, 0, 1]], dtype=np.float32))
