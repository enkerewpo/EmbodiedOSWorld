"""Author geometry and materials for the retained USD scene.

The physical model remains the source of every articulated transform. The
window, trim and dressing are visual details, outside the manipulation area.
"""
from dataclasses import dataclass, field
import logging

import mujoco as mj
import numpy as np
from PIL import Image

from ..downloads import pack
from ..scenes.kitchen_assets import root
from .export import _appearance, _box, _geometry, _pixels, _round_mesh, _texture_id

PARK = root() / "render" / "rooitou_park_2k.hdr"
SKY = dict(path=PARK.name, url="https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/2k/rooitou_park_2k.hdr",
           sha256="9543b866207bd3d0fbe825c7fda2f72f8b70fa9e73ab287036f0dd92debbb51b")
PANEL = (.097, .184, .16, 1)
TRIM = (.155, .255, .226, 1)
SUN = (-1., .36, -.47)
LAMPS = [(-1.34, .33, 2.79), (.62, -.67, 2.79)]


def sky_picture():
    """The park around every scene, downloaded once. Without a network, an indoor picture."""
    from ..blocks.store import fetch
    try:
        return PARK if PARK.is_file() else fetch(SKY, "sky")
    except ValueError as error:
        logging.getLogger(__name__).warning("No picture of the sky, so an indoor one takes its place. %s", error)
        return pack("studio")/"brown_photostudio_02_1k.hdr"


@dataclass
class Part:
    name: str
    mesh: tuple
    color: tuple
    rough: float
    metal: float = 0.
    maps: dict = field(default_factory=dict)
    geom: int | None = None
    static: bool = True
    glow: float = -1.
    inward_positive: bool = False
    glass: bool = False
    transparent: bool = False
    shadows: bool | None = None
    emission_strength: float | None = None
    shadow_enabled: bool | None = None
    secondary_visible: bool | None = None

    @property
    def visible_secondary(self):
        """Scenery cards are camera backdrops, not indirect light sources."""
        if self.secondary_visible is not None:
            return self.secondary_visible
        return "/fixture:horizon:" not in self.name

    @property
    def emission(self):
        """Cycles' scalar and textured emission strengths."""
        if self.emission_strength is not None:
            return self.emission_strength
        return (.9 if self.glow > 0 else self.glow) if "emissive" in self.maps else 4. if self.glow > 0 else 0.

    @property
    def cast_shadow(self):
        """Keep visual backdrops and glazing out of shadow rays, not camera rays."""
        if self.shadow_enabled is not None:
            return self.shadow_enabled
        return (self.color[3] >= .5 and self.visible_secondary
                and "/fixture:pane:" not in self.name)


def _mesh(model, i):
    p, f, n, uv = _geometry(model, i)
    if n is None:
        n = np.tile([0., 0., 1.], (len(p), 1))
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-10)
    if uv is None:
        uv = np.zeros((len(p), 2))
    return p, n, uv, np.asarray(f).reshape(-1, 3)


def _finish(body, name, color, rough, metal):
    if "Clear" in name or body == "glass":
        return (.66, .82, .84, .14) if body == "glass" else tuple(color), .065, 0.
    if body.startswith("fridge"):
        rough, metal = .29, .64
    elif body.startswith("sink"):
        rough, metal = .23, .78
    elif body.startswith(("stove", "microwave")):
        rough, metal = (.26, .43) if "knob" not in name else (.32, .22)
    elif body in ("cup", "cup2", "mug", "bowl"):
        rough, metal = (.34 if body == "bowl" else .18), 0.
    elif body.startswith("bottle"):
        rough, metal = (.14 if "transp" in name.lower() else .4), 0.
    elif name in ("white", "off_white", "black", "green", "light_blue"):
        rough, metal = (.61 if name == "black" else .34), 0.
    elif name in ("tile", "countertop", "oak", "planks"):
        rough = {"tile": .25, "countertop": .24, "oak": .42, "planks": .34}[name]
        metal = 0.
        if name == "planks":
            color = [.64, .69, .74, 1]
    elif np.allclose(color[:3], [.82, .59, .32]):
        color, rough, metal = [.81, .54, .24, 1], .28, .82
    elif np.allclose(color[:3], [.24, .39, .39]):
        color, rough = PANEL, .39
    elif np.allclose(color[:3], [.30, .48, .47]):
        color, rough = TRIM, .36
    return tuple(color), rough, metal


def modeled(m):
    return any(m.geom(i).name.startswith("fixture:") for i in range(m.ngeom))


def real_room(m):
    return modeled(m) or "planks" in (m.mat(i).name for i in range(m.nmat))


def parts(m):
    """Read the retained USD scene as renderer-friendly arrays."""
    from .usd_scene import scene
    return scene(m).parts()


def author_parts(m):
    """Return visible rigid draws and shared, unencoded image arrays."""
    visible = mj.MjvOption()
    room = real_room(m)
    from ..scenes.environments import layout
    custom = modeled(m)
    space = layout(m)
    images, draws, meshes = {}, [], {}
    for i in range(m.ngeom):
        if not visible.geomgroup[m.geom_group[i]]:
            continue
        color, rough, metal = _appearance(m, i)
        if color[3] <= 0:
            continue
        body = m.body(m.geom_bodyid[i]).name
        if (room and body == "world" and np.allclose(m.geom_size[i], [.045, 3.1, 1.5])
                and m.geom_pos[i, 0] > 3):
            continue  # The window surround replaces this wall in RGB.
        mat = m.geom_matid[i]
        name = m.mat(mat).name if mat >= 0 else ""
        color, rough, metal = _finish(body, name, color, rough, metal)
        label = m.geom(i).name or (m.mesh(m.geom_dataid[i]).name
                                  if m.geom_type[i] == mj.mjtGeom.mjGEOM_MESH else name)
        shape = (m.geom_dataid[i], m.geom_matid[i]) if m.geom_dataid[i] >= 0 else i
        if shape not in meshes:
            meshes[shape] = _mesh(m, i)
        part = Part(f"{body}/{label or i}", meshes[shape], color, rough, metal,
                    geom=i, static=m.body_weldid[m.geom_bodyid[i]] == 0)
        tex = _texture_id(m, i)
        if tex >= 0:
            part.maps["color"] = int(tex)
            for role in ("orm", "normal", "roughness", "metallic", "occlusion"):
                slot = getattr(mj.mjtTextureRole, "mjTEXROLE_"+role.upper())
                ix = m.mat_texid[mat, slot]
                if ix >= 0:
                    part.maps[role] = int(ix)
            for key in part.maps.values():
                images[key] = _pixels(m, key)
        if m.geom(i).name in ("table", "bench") and (space or not custom):
            part.color, part.rough, part.metal = (1., 1., 1., 1.), 1., 0.
            for role, channel in (("color", "diff"), ("normal", "nor_gl"), ("roughness", "rough")):
                if room and not space and role == "color":
                    continue  # Keep the RoboCasa oak veneer.
                image = Image.open(pack("studio")/f"wood_table_001_{channel}_1k.jpg")
                images[channel] = np.asarray(image.convert("RGB"))
                part.maps[role] = channel
        if label.startswith("fixture:"):
            from .patina import coat
            coat(part, images)
            if space:
                from ..scenes.environments import finish_stock
                finish_stock(part, images, space)
            axis = m.geom_size[i].argmin()
            part.inward_positive = m.geom_pos[i, axis] < 0
        elif label.startswith("haven:"):
            from ..scenes.furniture import material
            material(part, images, label.split(":")[1])
        elif label.startswith("scan:"):
            from ..scenes.gltf import material
            material(part, images, label.split(":")[1])
        elif custom:
            from ..robots.finishes import finish
            finish(m, i, part, images)
            if not space and (label == "table" or body in ("block0", "block1", "cup", "cup2", "mug", "bowl")):
                from ..scenes.pastry import dress
                dress(m, part, images, body)
        draws.append(part)
    if room and not custom:
        draws.extend(_dressing(m, images))
    return draws, images


def _dressing(m, images):
    floor = m.geom("floor").pos[2]
    items = []
    plaster = (.76, .785, .765)
    cream = (.84, .82, .76)
    iron = (.034, .042, .044)
    brass = (.71, .45, .21)
    oak = int(m.mat("oak").texid[mj.mjtTextureRole.mjTEXROLE_RGB])

    def add(name, geo, pos, rgb, rough, metal, tex=None, glow=-1.):
        p, f, n, uv = geo
        mesh = (p + np.array(pos) + [0, 0, floor], n,
                np.zeros((len(p), 2)) if uv is None else uv, np.asarray(f))
        items.append(Part(name, mesh, (*rgb, 1.), rough, metal,
                          {} if tex is None else {"color": tex}, glow=glow))

    def box(name, pos, size, rgb=cream, rough=.48, metal=0., tex=None, glow=-1.):
        add(name, _box(np.array(size), [1.3]*2), pos, rgb, rough, metal, tex, glow)

    def cylinder(name, pos, r, h, rgb, rough=.35, metal=0., glow=-1.):
        geo = _round_mesh(mj.mjtGeom.mjGEOM_CYLINDER, [r, h, 0])
        add(name, (*geo, None), pos, rgb, rough, metal, glow=glow)

    # East-facing picture window. The jambs define the sun aperture.
    for y, dy, z, dz in [(-3.25, 1.35, 1.5, 1.5), (1.30, .30, 1.5, 1.5),
                         (-.45, 1.45, .375, .375), (-.45, 1.45, 2.715, .285)]:
        box("east wall", (3.1, y, z), (.045, dy, dz), plaster)
    box("rear wall", (0, -4.58, 1.5), (3.1, .04, 1.5), plaster)
    for y in (-1.9, 1., -.93, .035):
        box("window stile", (3.075, y, 1.59), (.085, .028, .87), cream)
        box("glazing bead", (3.134, y, 1.59), (.025, .038, .845), iron)
    for z in (.75, 2.02, 2.43):
        box("window rail", (3.075, -.45, z), (.085, 1.47, .027))
    box("sill", (3., -.45, .744), (.18, 1.54, .03), (1.,)*3, tex=oak)
    for x, y, z in LAMPS:
        cylinder("ceiling bezel", (x, y, z+.166), .205, .041, iron)
        cylinder("diffuser", (x, y, z+.12), .186, .009, (1., .89, .73), glow=1.)
    tile = int(m.mat("tile").texid[mj.mjtTextureRole.mjTEXROLE_RGB])
    box("range splashback", (-1.64, 1.496, 1.31), (.41, .024, .4), (1.,)*3, .25, tex=tile)
    # Extraction hood, open shelves, spice jars and cutting boards.
    box("hood chimney", (-1.62, 1.37, 2.36), (.15, .15, .64), (.44, .48, .5), .32, .74)
    box("hood", (-1.62, 1.23, 1.75), (.405, .296, .047), (.46, .48, .51), .29, .68)
    box("hood lip", (-1.62, .928, 1.738), (.406, .009, .021), iron, .21)
    for side in (-1, 1):
        x = 2.27 if side == 1 else -2.51
        for level in range(3):
            h = 1.01 + level*.394
            box("shelf", (x, 1.368, h), (.435, .15, .018), (.79, .76, .69), tex=oak)
            for dx in (-.32, .32):
                box("bracket", (x+dx, 1.435, h-.033), (.013, .09, .015), iron)
            for j, shade in enumerate([iron, (.57, .32, .16), (.34, .45, .39), cream]):
                u = x + .164*(j-1.5) + .087*side*(-1)**level
                if (level+j+side) % 5 == 0:
                    continue
                radius = .064 - .009*((level+j)%3)
                height = .065 + .016*((2*j+level)%4)
                cylinder("stoneware", (u, 1.34, h+.018+height), radius, height, shade)
                cylinder("lid", (u, 1.34, h+.027+2*height), radius+.002, .009, brass, .38, .47)
    for x, y, w, h in ((-.185, 1.425, .115, .165), (-.05, 1.393, .095, .123)):
        box("board", (x, y, .83+h), (w, .012, h), (.65, .49, .31), tex=oak)
        box("board handle", (x, y, .85+2*h), (.026, .012, .049), (.65, .49, .31), tex=oak)
    for j, x in enumerate((.69, .81, .91)):
        h = .061+.016*j
        cylinder("canister", (x, 1.31, .83+h), .049, h, cream)
        cylinder("lid", (x, 1.31, .84+2*h), .05, .01, iron)
    # A pair of herb pots on the sill. Leaves are curved, two-sided strips.
    rng = np.random.default_rng(23)
    for y in (-1.44, .58):
        cylinder("terracotta", (2.94, y, .855), .081, .081, (.46, .155, .074), .7)
        cylinder("rim", (2.94, y, .926), .088, .015, (.54, .21, .1), .7)
        cylinder("soil", (2.94, y, .942), .077, .003, (.033, .022, .012), .91)
        for shade in ((.12, .235, .042), (.22, .34, .047), (.056, .15, .024)):
            points, normals, triangles = [], [], []
            for _ in range(14):
                a = rng.uniform(0, 2*np.pi)
                axis = np.array([np.cos(a), np.sin(a), 0.])
                across = np.cross([0, 0, 1], axis)
                length = rng.uniform(.07, .20)
                height = rng.uniform(.11, .32)
                for t in np.linspace(0, 1, 8):
                    k = len(points)
                    center = axis*length*t + [0, 0, height*(1.9*t-1.18*t*t)]
                    normal = np.cross(axis*length + [0, 0, height*(1.9-2.36*t)], across)
                    normal /= np.linalg.norm(normal)
                    for sign in (-1, 1):
                        points.append(center + sign*across*.024*np.sin(np.pi*t)**.7)
                        normals.append(normal)
                    if t:
                        triangles.extend([(k-2, k, k+1), (k-2, k+1, k-1)])
            p, n, f = map(np.asarray, (points, normals, triangles))
            add("herbs", (np.vstack([p, p]), np.vstack([f, len(p)+f[:, ::-1]]),
                          np.vstack([n, -n]), None), (2.94, y, .943), shade, .52, 0.)
    return items


def _bevel(mesh, radius, *, preserve_outline=False):
    """Round the edges of a box inside its original bounds, preserving UV seams."""
    p, _, uv, _ = mesh
    half = np.ptp(p, axis=0)/2
    center = p.min(axis=0)+half
    core = half-min(radius, .4*half.min())
    # Four corners for each of the six sides, and a grid of four by four points on each.
    a, b, _, d = np.moveaxis(p[:24].reshape(6, 4, 3), 1, 0)
    u, v, _, t = np.moveaxis(uv[:24].reshape(6, 4, 2), 1, 0)
    cuts = []
    for edge in (b-a, d-a):
        k = abs(edge).argmax(axis=1)
        margin = .5*(1-core[k]/half[k])
        cuts.append(np.stack([np.zeros(6), margin, 1-margin, np.ones(6)], axis=1))
    x = np.tile(cuts[0], 4)[..., None]
    y = np.repeat(cuts[1], 4, axis=1)[..., None]
    a, b, d, u, v, t = (corner[:, None] for corner in (a, b, d, u, v, t))
    raw = (a+x*(b-a)+y*(d-a)).reshape(-1, 3)
    nearest = np.clip(raw-center, -core, core)+center
    normal = raw-nearest
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    grid = raw if preserve_outline else nearest + normal*(half-core)
    return grid, normal, (u+x*(v-u)+y*(t-u)).reshape(-1, 2), _BEVEL_FACES.copy()


_BEVEL_FACES = np.vstack([np.array([[0, 1, 5], [0, 5, 4]])+j+16*side
                          for side in range(6) for j in (0, 1, 2, 4, 5, 6, 8, 9, 10)])


def detail(draws, images, model=None):
    """Small-scale finish details excluded from the low-resolution bake."""
    for part in draws:
        body = part.name.split("/")[0]
        if "/fixture:" in part.name:
            if part.mesh[0].shape == (24, 3) and part.mesh[3].shape == (12, 3):
                key = part.name.split(":")[1]
                if key in ("teal", "rust") or (key == "linen" and min(np.ptp(part.mesh[0], axis=0)) > .1):
                    part.mesh = _bevel(part.mesh, .049)
                elif key not in ("floor", "parquet", "lime", "ceiling", "grout", "linen"):
                    radius = {"chalk": .0015, "stone": .003, "steel": .004, "board": .006}
                    # Keep identical depth silhouettes even at grazing angles.
                    # The normal field rolls over the edge of the original stock.
                    part.mesh = _bevel(part.mesh, radius.get(key, .002), preserve_outline=True)
            continue
        if part.mesh[0].shape == (24, 3) and part.mesh[3].shape == (12, 3) and (
                body.startswith(("drawer_", "block", "cabinet_")) or part.name in ("world/table", "world/bench")):
            part.mesh = _bevel(part.mesh, .0016 if body.startswith("block") else .002)
    if model is not None and modeled(model):
        return  # The modeled room supplies its own finish maps.
    if all((PARK.parent / f"Metal{index}_1K-JPG.zip").is_file() for index in ("009", "027")):
        from ..scenes.appliances import appliances
        appliances(draws, images, PARK.parent, model)
        return
    for part in draws:
        body = part.name.split("/")[0]
        if "/fixture:" in part.name:
            continue
        if body == "freezer":
            part.rough, part.metal = .29, .64
        if not body.startswith(("fridge", "freezer", "microwave", "sink", "stove")):
            continue
        if "color" not in part.maps or "orm" in part.maps or part.color[3] < 1:
            continue
        # The sparse appliance atlases contain color only. Estimate a finish
        # mask so that painted handles and seals do not reflect like steel.
        key = part.maps["color"]
        orm, normal = f"finish-{key}-{part.rough}", f"brushed-{key}"
        if orm not in images:
            source = images[key]
            luminance = np.asarray(Image.fromarray(source).convert("L"), dtype="f")
            bare = np.clip((luminance-38)/92, 0, 1)
            packed = np.full_like(source[:, :, :3], 255)
            packed[:, :, 1] = 255*(part.rough+.15*(1-bare))
            packed[:, :, 2] = 255*part.metal*bare
            images[orm] = packed
            if normal not in images:
                rng = np.random.default_rng(19)
                brushed = np.full_like(packed, 128)
                brushed[:, :, 1] = 128+bare*rng.normal(0, 2.2, (len(bare), 1))
                brushed[:, :, 2] = 255
                images[normal] = brushed
        part.maps["orm"] = orm
        part.maps.setdefault("normal", normal)
        part.rough = part.metal = 1.


def batch_stock(parts, data, *, articulated=False):
    """Combine common finishes, optionally in a moving link's first geom frame."""
    from dataclasses import replace

    from ..scenes.light import get, emission_records
    from .lighting import lamp_records
    control = get(data.model)
    protected = set()
    if control is not None and control.state is not None:
        protected = {data.model.geom(name).id for record in lamp_records(data.model) + emission_records(data.model)
                     for name in (record.get("geom"), record.get("glass_geom")) if name}
    groups = {}
    for part in parts:
        if part.geom in protected or (not part.static and not articulated) or "/fixture:" not in part.name:
            yield part
            continue
        link = None if part.static else int(data.model.geom_bodyid[part.geom])
        key = (link, part.color, part.rough, part.metal, part.glow, tuple(part.maps.items()))
        groups.setdefault(key, []).append(part)
    for group in groups.values():
        anchor = None if group[0].static else group[0].geom
        if anchor is not None and len(group) == 1:
            yield group[0]
            continue
        meshes = []
        offset = 0
        for part in group:
            p, n, uv, f = part.mesh
            rot = data.geom_xmat[part.geom].reshape(3, 3).T
            translation = data.geom_xpos[part.geom]
            if anchor is not None:
                frame = data.geom_xmat[anchor].reshape(3, 3)
                rot = rot @ frame
                translation = (translation-data.geom_xpos[anchor]) @ frame
            meshes.append((p @ rot+translation, n @ rot, uv, f+offset))
            offset += len(p)
        mesh = tuple(np.concatenate(values) for values in zip(*meshes))
        yield replace(group[0], mesh=mesh, geom=anchor)


def budget(draws, images, model, fast):
    """Keep both presets on the same depth outlines, including foliage and cloth."""
    # Radius-dependent segmentation limits the maximum radial error to
    # 0.35 mm on small fittings. Do not simplify the task meshes or the robot.
    secondary, primary = set(), set()
    for part in draws:
        for role, key in part.maps.items():
            (secondary if role in ("normal", "roughness", "orm", "occlusion")
             else primary).add(key)
        if fast and not part.name.startswith("glass/"):
            # The projected robot atlas expands triangles to individual
            # corners. Reindex identical GPU tuples without welding UV seams.
            p, n, uv, f = part.mesh
            if len(p) > 300 and len(p) == f.size:
                attributes = np.column_stack((p, n, uv)).astype("f")
                _, keep, inv = np.unique(attributes, axis=0, return_index=True, return_inverse=True)
                part.mesh = p[keep], n[keep], uv[keep], inv.ravel()[f]
        # Eight glaze shades instead of a draw call per hand-set tile.
        if "/fixture:chalk:" in part.name:
            from ..scenes.materials import FINISH
            white = FINISH["chalk"][0]
            gain = round(part.color[0]/white[0]*50)/50
            part.color = (*[c*gain for c in white], 1.)
        if "/fixture:" not in part.name or part.maps or part.geom is None:
            continue
        i = part.geom
        kind = mj.mjtGeom(model.geom_type[i])
        if kind not in (mj.mjtGeom.mjGEOM_CYLINDER, mj.mjtGeom.mjGEOM_ELLIPSOID):
            continue
        size = model.geom_size[i]
        radius = size[0] if kind == mj.mjtGeom.mjGEOM_CYLINDER else size.max()
        levels = (8, 12, 16, 20, 24, 28) if fast else (16,)
        segments = next((s for s in levels if radius*(1-np.cos(np.pi/s)) <= .00035), None)
        if segments is None:
            continue
        p, f, n = _round_mesh(kind, size, segments, quadrant=segments//4 if fast else 8)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-10)
        part.mesh = p, n, np.zeros((len(p), 2)), np.asarray(f)
    secondary -= primary
    for key, pixels in images.items():
        limit = (256 if key in secondary else 512) if fast else 1024
        if max(pixels.shape[:2]) > limit:
            image = Image.fromarray(pixels)
            image.thumbnail((limit, limit), Image.Resampling.LANCZOS)
            images[key] = np.asarray(image)



def _cut(mesh, texture):
    """Drop the clear triangles of a leaf card: MuJoCo's Filament has no cut-out material."""
    p, n, uv, faces = mesh
    if texture.ndim < 3 or texture.shape[2] < 4:
        return mesh
    h, w = texture.shape[:2]
    u, v = (uv[faces].mean(axis=1) % 1).T
    return p, n, uv, faces[texture[(v*h).astype(int) % h, (u*w).astype(int) % w, 3] > 127]



def filament_materials(draws, images, *, room, kitchen, fast):
    """Author the existing raster appearance before storing its USD variant."""
    for part in draws:
        strength = part.emission
        if "color" in part.maps:
            part.mesh = _cut(part.mesh, images[part.maps["color"]])
        if strength > 0 and "emissive" in part.maps:
            part.color = (.01, .01, .01, 1.)
            part.maps = {role: key for role, key in part.maps.items() if role != "color"}
        elif strength > 0:
            tint = np.uint8(np.rint(255*np.clip([[part.color[:3]]], 0, 1)))
            key = f"tint-{tint.tobytes().hex()}"
            part.maps = {**part.maps, "emissive": key}
            images[key] = tint
        part.emission_strength = strength
        part.glass = part.name.startswith("glass/") and room
        if part.glass:
            part.color = (.08, .16, .18, .78 if fast else .50)
        casts = "/fixture:horizon:" not in part.name
        if fast and kitchen and "/fixture:" in part.name:
            casts &= part.name.split(":")[1] not in {
                "crumb", "brass", "nickel", "dishcloth", "towel", "shoot", "chalk"}
        pane = "/fixture:pane:" in part.name
        part.transparent = part.glass or pane
        part.shadows = casts and not pane
        if "/fixture:ceiling:" in part.name:
            p, *rest = part.mesh
            part.mesh = (p+np.sign(p)*[.12, .12, 0.], *rest)
    return draws, images
