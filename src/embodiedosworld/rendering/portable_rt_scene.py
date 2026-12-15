"""Shared geometry and camera contract for the optional native ray tracers."""

from dataclasses import dataclass
from functools import cache

import numpy as np


@cache
def _studio_environment():
    from .ibl import _radiance
    from .studio import STUDIO

    rgb = _radiance(STUDIO)
    h, w, _ = rgb.shape
    theta, phi = np.meshgrid((np.arange(w)+.5)*2*np.pi/w-np.pi,
                            (np.arange(h)+.5)*np.pi/h)
    weight = np.sin(phi)
    # The bright emitters are represented by direct lights. Fit their residual
    # broad fill using the same 98th-percentile split as studio_key.
    luma = rgb @ [.2126, .7152, .0722]
    rgb *= np.minimum(1., np.percentile(luma, 98)/np.maximum(luma, 1e-8))[..., None]
    # First-order radiance SH, with the panorama's Y-up -> world Z-up rotation.
    basis = (np.ones_like(phi), 3*weight*np.cos(theta),
             -3*weight*np.sin(theta), 3*np.cos(phi))
    packet = np.zeros((1, 4, 4), dtype=np.float32)
    packet[0, :, :3] = [np.einsum("ij,ijk->k", b*weight, rgb)/weight.sum() for b in basis]
    packet[0, 0, 3] = 4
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
        from .studio import parts, real_room
        from ..scenes.environments import layout

        if model.nflex:
            raise ValueError("Portable hardware RT does not yet support deformable flex geometry")
        draws, images = parts(model)
        self.model = model
        space = layout(model)
        self.environment = _studio_environment() if not (space or real_room(model)) else None
        # Model diffuse uses unit irradiance, not Filament's lux/lumen values.
        # Retain Studio's indoor exposure compensation on that normalized scale.
        ev = (0.82 if space == "patio" else 1.19) if space else (0.82 if real_room(model) else 0.0)
        self.exposure = float(2**ev)
        meshes, geom_ids, textures = [], [], {}
        for part in draws:
            vertices, normals, uv, faces = part.mesh
            if not len(vertices) or not len(faces):
                continue
            if part.color[3] <= 0:
                continue
            if part.color[3] < .999:
                raise ValueError(f"Portable hardware RT does not yet support translucent geometry: {part.name}")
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
            rgb = np.ascontiguousarray(np.clip(rgb, 0, 1), dtype=np.float32)
            for array in (vertices, faces, rgb, normals, uv):
                array.setflags(write=False)
            meshes.append(Mesh(vertices, faces, rgb, float(np.clip(part.rough, .03, 1)),
                               float(np.clip(part.metal, 0, 1)), normals, uv, texture))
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
        """Pack active model lights as four float4s, refreshed for every frame.

        Types are directional=0, point=1, spot=2, ambient=3 and environment SH=4. MuJoCo diffuse is scaled
        by pi so a Lambert surface under a normal light retains its diffuse
        color. Authored ambient is constant irradiance; direct lights always
        test visibility. diffuse.w is emitter radius (radians for the sun,
        meters otherwise), rather than the old arbitrary 9-degree sun disk.
        """
        model = self.model
        ids = np.flatnonzero(model.light_active)
        result = np.zeros((len(ids), 4, 4), dtype=np.float32)
        if hasattr(model, "light_type"):
            import mujoco as mj
            types = model.light_type[ids]
            enum = mj.mjtLightType
            if np.any(~np.isin(types, [int(enum.mjLIGHT_DIRECTIONAL), int(enum.mjLIGHT_POINT),
                                      int(enum.mjLIGHT_SPOT)])):
                raise ValueError("Portable hardware RT supports directional, point and spot model lights")
            directional = types == int(enum.mjLIGHT_DIRECTIONAL)
            spot = (types == int(enum.mjLIGHT_SPOT)) & (model.light_cutoff[ids] < 90)
        else:
            directional = model.light_directional[ids].astype(bool)
            spot = ~directional & (model.light_cutoff[ids] < 90)
        result[:, 0, :3] = data.light_xpos[ids]
        result[:, 0, 3] = np.where(directional, 0, np.where(spot, 2, 1))
        direction = np.asarray(data.light_xdir[ids], dtype=np.float64)
        length = np.linalg.norm(direction, axis=1, keepdims=True)
        if np.any((directional | spot) & (length[:, 0] < 1e-12)):
            raise ValueError("Portable hardware RT light direction must be nonzero")
        result[:, 1, :3] = np.divide(direction, length, out=np.zeros_like(direction), where=length > 1e-12)
        result[:, 1, 3] = np.cos(np.deg2rad(model.light_cutoff[ids]))
        result[:, 2, :3] = np.maximum(model.light_diffuse[ids], 0) * np.pi
        radius = np.asarray(getattr(model, "light_bulbradius", np.full(len(model.light_active), .02)))
        result[:, 2, 3] = np.where(directional, .00465, np.maximum(radius[ids], 0))
        result[:, 3, :3] = np.maximum(model.light_attenuation[ids], 0)
        result[:, 3, 3] = np.maximum(model.light_exponent[ids], 0)
        ambient = np.maximum(getattr(model, "light_ambient", np.zeros((len(model.light_active), 3)))[ids], 0).sum(axis=0)
        if np.any(ambient):
            fill = np.zeros((1, 4, 4), dtype=np.float32)
            fill[0, 0, 3] = 3
            fill[0, 2, :3] = ambient
            result = np.concatenate((result, fill))
        if getattr(self, "environment", None) is not None:
            result = np.concatenate((result, self.environment))
        if not np.isfinite(result).all():
            raise ValueError("Non-finite portable RT model light")
        return result

    def camera(self, data, name, width, height):
        i = self._cameras[name]
        f = .5*height / np.tan(np.deg2rad(self.model.cam_fovy[i])*.5)
        return (np.ascontiguousarray(data.cam_xpos[i], dtype=np.float32),
                np.ascontiguousarray(data.cam_xmat[i].reshape(3, 3), dtype=np.float32),
                np.array([[f, 0, (width-1)/2], [0, f, (height-1)/2], [0, 0, 1]], dtype=np.float32))
