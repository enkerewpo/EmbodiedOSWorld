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
        from .usd_scene import scene
        from .lighting import lights

        if model.nflex:
            raise ValueError("Portable hardware RT does not yet support deformable flex geometry")
        self.usd = scene(model, data)
        draws, images = self.usd.parts()
        self.model = model
        self.lighting = self.usd.stage
        self.display = self.usd.display
        self.exposure = 1.  # the common HDR output stage applies the rig's EV
        self._environment_signature = None
        self._refresh_environment(lights(self.lighting))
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

    def _refresh_environment(self, sources):
        from .ibl import dome_pixels
        dome = next(light for light in sources if light["type"] == "DomeLight")
        signature = repr((dome, self.display["environment_clamp"]))
        if signature == self._environment_signature:
            return
        pixels = dome_pixels(dome, self.display["environment_clamp"])
        h, w = pixels.shape[:2]
        packet = np.zeros((-(-h*w//4)+1, 4, 4), np.float32)
        packet[:-1].reshape(-1, 4)[:h*w, :3] = pixels.reshape(-1, 3)
        packet[-1, 0] = [0, w, h, 4]
        packet.setflags(write=False)
        self.environment = packet
        self._environment_signature = signature

    def lights(self, data):
        """Radiometric emitters followed by a visibility-tested HDR panorama."""
        from .lighting import lights
        from .ibl import radiance, ies_samples
        if data is not None:
            self.usd.update(data)
            self.display = self.usd.display
        sources = lights(self.lighting)
        if any(source["type"] == "DomeLight" for source in sources):
            self._refresh_environment(sources)
        direct = [light for light in sources if light["type"] != "DomeLight"]
        profiles, profile_rows = {}, []
        result = np.zeros((len(direct),4,4),np.float32)
        for record, light in zip(result,direct):
            ies = bool(light.get("inputs:shaping:ies:file"))
            cone = light.get("inputs:shaping:cone:angle", 90.)
            softness = light.get("inputs:shaping:cone:softness", 0.)
            shaped = cone < 90. or softness != 0.
            samples = ies_samples(light["inputs:shaping:ies:file"]) if ies else ()
            if shaped:
                # Native kernels already interpolate per-light angular tables.
                # Include cone boundaries so hard cutoffs occupy at most one
                # float32 ULP; soft cones are sampled every half degree.
                angles = np.unique(np.asarray(np.r_[np.linspace(0, 180, 361), cone,
                    max(0., cone*(1-softness)),
                    np.nextafter(np.float32(cone), np.float32(0.)),
                    [a for a, _ in samples]], dtype=np.float32))
                fade = np.clip((cone-angles)/max(cone*softness, 1e-12), 0, 1)
                if ies:
                    values = np.interp(angles, *zip(*samples))*fade
                elif light["type"] == "SphereLight":
                    values = np.maximum(np.cos(np.deg2rad(angles)), 0)*fade
                else:
                    values = fade  # Area-light cosine is already applied in the kernel.
                samples = tuple(zip(angles, values))
            if samples and samples not in profiles:
                profiles[samples] = (len(direct)+len(profile_rows), len(samples))
                profile_rows.extend(samples)
            transform = np.asarray(light["xformOp:transform"])
            record[0,:3] = transform[3, :3]
            record[0,3] = dict(DistantLight=0,SphereLight=1,DiskLight=2,RectLight=3)[light["type"]]
            direction = -transform[2, :3]
            record[1,:3] = direction/np.linalg.norm(direction)
            record[1,3] = bool(samples)
            power = light["inputs:intensity"]*177.83 if ies else np.pi*radiance(light)
            record[2,:3] = np.asarray(light["inputs:color"])*power
            if light["type"] == "DistantLight":
                record[2,3] = np.tan(np.deg2rad(light["inputs:angle"])/2)
            elif light["type"] == "RectLight":
                record[2,3], record[3,0] = light["inputs:width"]/2, light["inputs:height"]/2
            else:
                record[2,3] = record[3,0] = light["inputs:radius"]
            record[3,1] = 2**light["inputs:exposure"]*(4*np.pi/177.83) if ies else 0.
            if shaped and not ies:
                record[3,1] = 4. if light["type"] == "SphereLight" else 1.
            if samples:
                record[3,2:] = profiles[samples]
        profile = np.zeros((len(profile_rows),4,4),np.float32)
        if len(profile):
            profile[:,0,:2] = profile_rows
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
