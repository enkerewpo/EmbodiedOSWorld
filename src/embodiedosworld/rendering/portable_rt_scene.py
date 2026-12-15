"""Shared geometry and camera contract for the optional native ray tracers."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Mesh:
    """Immutable local-space triangle mesh and linear surface parameters."""
    positions: np.ndarray
    triangles: np.ndarray
    rgb: np.ndarray
    roughness: float
    metallic: float


def _linear_texture_mean(pixels):
    """Reduce color texture to a deterministic diffuse tint for the portable v1 ABI."""
    pixels = np.asarray(pixels)
    stride = max(1, max(pixels.shape[:2]) // 128)
    pixels = pixels[::stride, ::stride]
    if pixels.ndim == 2:
        pixels = np.repeat(pixels[..., None], 3, axis=-1)
    rgb = pixels[..., :3].astype(np.float32) / 255
    linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb+.055) / 1.055)**2.4)
    return linear.mean(axis=(0, 1), dtype=np.float64)


class RigidScene:
    """Retain geometry; only MuJoCo geom rigid transforms change after creation."""

    material_mode = "opaque-pbr-texture-mean"

    def __init__(self, model, data):
        from .studio import parts

        if model.nflex:
            raise ValueError("Portable hardware RT does not yet support deformable flex geometry")
        draws, images = parts(model)
        self.model = model
        meshes, geom_ids = [], []
        for part in draws:
            vertices, _, _, faces = part.mesh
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
            rgb = np.asarray(part.color[:3], dtype=np.float32)
            if key := part.maps.get("color"):
                rgb = rgb * _linear_texture_mean(images[key])
            rgb = np.ascontiguousarray(np.clip(rgb, 0, 1), dtype=np.float32)
            for array in (vertices, faces, rgb):
                array.setflags(write=False)
            meshes.append(Mesh(vertices, faces, rgb, float(np.clip(part.rough, .03, 1)),
                               float(np.clip(part.metal, 0, 1))))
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

    def camera(self, data, name, width, height):
        i = self._cameras[name]
        f = .5*height / np.tan(np.deg2rad(self.model.cam_fovy[i])*.5)
        return (np.ascontiguousarray(data.cam_xpos[i], dtype=np.float32),
                np.ascontiguousarray(data.cam_xmat[i].reshape(3, 3), dtype=np.float32),
                np.array([[f, 0, (width-1)/2], [0, f, (height-1)/2], [0, 0, 1]], dtype=np.float32))
