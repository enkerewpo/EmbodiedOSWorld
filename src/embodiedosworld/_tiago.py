"""Paint the single-arm PAL meshes in their original STL frames. See docs/robots.md."""
from functools import cache
from io import BytesIO

import mujoco as mj
import numpy as np
from PIL import Image, ImageDraw


# sRGB, perceptual roughness, metallic. The first six finishes share an atlas.
_SHELL = "#f1f6ff"
_PATCHES = (
    (_SHELL, .52, 0), ("#292e37", .64, 0), ("#b7bec6", .36, .86),
    ("#42464b", .75, 0), ("#262c39", .24, 0), ("#404653", .56, 0),
)
_ATLAS = "tiago_atlas"
_RIBS = "tiago_bellows"


def _png(image):
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


@cache
def _maps():
    rgb = Image.new("RGB", (1024, 512), _SHELL)
    orm = Image.new("RGB", rgb.size, (255, 133, 0))
    paint, finish = ImageDraw.Draw(rgb), ImageDraw.Draw(orm)
    for i, (color, rough, metal) in enumerate(_PATCHES):
        x = 512 + 80*i
        paint.rectangle((x, 320, x+79, 479), color)
        finish.rectangle((x, 320, x+79, 479), (255, round(255*rough), round(255*metal)))

    def disc(x, y, r, color):
        paint.ellipse((x-r, y-r, x+r, y+r), color)

    for side in (-1, 1):
        # Two recessed windows and outer ports, at two pixels per millimetre.
        x = 768 + side*72.5
        for pen, glass, port in ((paint, "#131720", "#171b22"),
                                 (finish, (255, 56, 0), (255, 85, 0))):
            pen.rounded_rectangle((x-50, 97, x+50, 143), 23, glass)
            u = 768 + side*146.5
            pen.ellipse((u-8, 112, u+8, 128), port)
        paint.rounded_rectangle((x-45, 101, x+45, 139), 19, "#252936")
        x = 706 if side < 0 else 862
        disc(x, 120, 17, "#131720")
        disc(x, 120, 13, "#45354e" if side < 0 else "#364653")
        disc(x, 120, 10, "#191e2c")
        disc(x+2, 116, 3.6, "#c08abd" if side < 0 else "#8598b1")
        disc(670 if side < 0 else 816, 120, 15, "#323742")
        # Microphones and fasteners on the moving torso cover.
        x = 256 + side*64.5
        disc(x, 42, 14, "#181b22")
        disc(x, 42, 10, "#343b46")
        disc(x, 41, 7, "#222731")
        for y in (332, 485):
            disc(256 + side*33, y, 3, "#434954")
    for row in range(-3, 4):
        for col in range(-4, 5):
            dx = 5*col + (row % 2)*2.5
            if dx**2 + (row*5)**2 < 390:
                disc(256 + 1.5*dx, 96 + 2.4*row, 1.25, "#5b626a")
    # The single shoulder occupies the upper panel. Put the split lettering below it.
    label = Image.new("RGB", (190, 22), _SHELL)
    ImageDraw.Draw(label).text((3, 0), "TIAGo", fill="#c15b2b", font_size=19)
    label = label.crop((0, 0, 58, 22)).resize((170, 26))
    rgb.paste(label, (171, 390))
    paint.rectangle((171, 403, 341, 404), _SHELL)

    ramp = np.array([[21, 24, 30], [40, 45, 53], [73, 78, 86], [39, 43, 51], [21, 24, 30]])
    ribs = np.stack([np.interp(np.arange(32)/32, [0, .36, .46, .56, 1], c)
                     for c in ramp.T], axis=1)
    return {_ATLAS: _png(rgb), "tiago_orm": _png(orm),
            _RIBS: _png(Image.fromarray(ribs.astype(np.uint8)[:, None, :]))}


def install(spec):
    for name, data in _maps().items():
        spec.assets[name + ".png"] = data
        spec.add_texture(name=name, file=name + ".png", type=mj.mjtTexture.mjTEXTURE_2D)
    # STL has no UVs. Reserve the user slot for projected color so classic
    # MuJoCo never applies its automatic object-space mapping to the atlas.
    for name, shade in ((_ATLAS, 1.), ("tiago_trim", .08)):
        atlas = spec.add_material(name=name, roughness=1, metallic=1, rgba=[shade]*3 + [1])
        atlas.textures[mj.mjtTextureRole.mjTEXROLE_USER] = _ATLAS
        atlas.textures[mj.mjtTextureRole.mjTEXROLE_ORM] = "tiago_orm"
    ribs = spec.add_material(name=_RIBS, roughness=.76, metallic=0, rgba=[.03, .03, .04, 1])
    ribs.textures[mj.mjtTextureRole.mjTEXROLE_USER] = _RIBS
    for name, (color, rough, metal) in {
        "shell": _PATCHES[0], "steel": _PATCHES[2], "rubber": _PATCHES[3],
        "base": ("#e4eaf3", .56, 0), "arm": ("#2b303b", .44, 0),
        "wrist": ("#e0e6ed", .47, 0), "finger": ("#222731", .75, 0),
    }.items():
        srgb = np.frombuffer(bytes.fromhex(color[1:]), np.uint8) / 255
        linear = ((srgb + .055) / 1.055)**2.4
        spec.add_material(name="tiago_" + name, rgba=[*linear, 1], roughness=rough, metallic=metal)
    for geom in spec.geoms:
        mesh = geom.meshname
        if mesh in ("head_2", "torso_lift_with_arm", "gripper_link"):
            geom.material = _ATLAS
        elif mesh in ("wheel", "sick_tim551"):
            geom.material = "tiago_trim"
        elif geom.type == mj.mjtGeom.mjGEOM_BOX and geom.material == "gray10":
            geom.material = _RIBS
        elif mesh in ("base", "caster_1", "caster_2"):
            geom.material = {"base": "tiago_base", "caster_1": "tiago_steel",
                             "caster_2": "tiago_rubber"}[mesh]
        elif geom.material == "mercury" and not mesh:
            geom.material = "tiago_steel"
        elif geom.material in ("white", "gray10", "mercury", "black"):
            geom.material = {"white": "tiago_shell", "gray10": "tiago_arm",
                             "mercury": "tiago_wrist", "black": "tiago_finger"}[geom.material]


def project(model, mesh, points):
    """Return UVs per triangle corner, including seams on shared STL vertices."""
    rotation = np.empty(9)
    mj.mju_quat2Mat(rotation, model.mesh_quat[mesh])
    # Undo the compiler's centering and principal-axis rotation.
    xyz = (points @ rotation.reshape(3, 3).T + model.mesh_pos[mesh]) * 1000
    name = model.mesh(mesh).name
    triangles = xyz.reshape(-1, 3, 3)
    if name in ("head_2", "torso_lift_with_arm"):
        _, y, z = xyz.T
        if name == "head_2":
            uv = np.column_stack((768 - 2*z, 120 + 2*(80-y)))
            cut = 105
        else:
            uv = np.column_stack((256 + 1.5*y, 10 - 1.08*z))
            cut = 100
        # A side wall crossing the cut must never sample the front markings.
        uv.reshape(-1, 3, 2)[triangles[:, :, 0].min(axis=1) <= cut] = [552, 400]
    else:
        x, y, z = triangles.mean(axis=1).T
        if name == "wheel":
            patch = np.where(np.hypot(x, y) < 30, 2, 3)
        elif name == "sick_tim551":
            patch = np.where(z > -30, 4, 5)
        else:  # palm, rails and flange
            patch = np.select([z > 6, (z > 2) | (abs(y) < 8.1)], [2, 1], default=0)
        uv = np.column_stack((552 + 80*patch, np.full(len(x), 400))).repeat(3, axis=0)
    # Keep the extreme edges of the shell inside the atlas padding.
    return np.clip(uv / [1024, 512], .005, .995)
