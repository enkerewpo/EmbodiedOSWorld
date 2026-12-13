"""Component finishes in the original Menagerie mesh frames, modeled kitchen only."""
import mujoco as mj
import numpy as np
from PIL import Image, ImageDraw


# Linear albedo, perceptual roughness, metalness.
_SATIN = ((.79, .805, .81), .32, 0.)
_ABS = ((.675, .70, .715), .46, 0.)
_RUBBER = ((.012, .015, .018), .77, 0.)
_GRAPHITE = ((.022, .025, .029), .42, 0.)
_STEEL = ((.46, .49, .51), .31, .87)
_HARDWARE = {"seal": _RUBBER, "bolt": _STEEL, "socket": _GRAPHITE,
             "dock": _GRAPHITE, "copper": ((.48, .205, .115), .39, .83)}


def detail(spec):
    """Attach millimetre-scale visual parts to their link, including depth."""
    def add(link, kind, xyz, size):
        body = spec.body(link)
        color = _HARDWARE[kind][0]
        shape = mj.mjtGeom.mjGEOM_BOX if len(size) == 3 else mj.mjtGeom.mjGEOM_CYLINDER
        body.add_geom(name=f"robot:{kind}:{link}:{len(body.geoms)}", type=shape,
                      pos=np.multiply(xyz, .001), size=np.multiply(size, .001),
                      rgba=[*color, 1], group=2, mass=0, contype=0, conaffinity=0)

    if spec.modelname == "panda":
        # The three Ø110 sections meet across 1 mm gaps at the home pose.
        for link, z in (("link1", -192.5), ("link3", -121.5), ("link5", -259.5)):
            add(link, "seal", (0, 0, z), (54.6, .52))
        # Four Ø9 through holes in link0_8, with the seats at z=7.5.
        for x, y in ((-11, 80), (-138, 40)):
            for s in (-1, 1):
                add("link0", "bolt", (x, s*y, 10.5), (6.5, 3))
                add("link0", "socket", (x, s*y, 13.49), (3, .08))
    elif spec.modelname in ("tiago", "tiago_position"):
        add("base_link", "dock", (262, 0, 153), (4, 28, 34))
        for z in (137, 153, 169):
            add("base_link", "copper", (266, 0, z), (1, 22, 5))
        # The third M90 cover terminates on the Ø100 circular edge.
        add("arm_3_link", "seal", (0, 0, -122), (50.16, .62))


def _local(m, mesh, points):
    rotation = np.empty(9)
    mj.mju_quat2Mat(rotation, m.mesh_quat[mesh])
    return 1000*(points @ rotation.reshape(3, 3).T + m.mesh_pos[mesh])


def _base(part, images, xyz):
    # Front elevation, 2 pixels/mm. Hide the projection on the back half.
    image = Image.new("RGB", (1024, 512), "#e0e2e3")
    pen = ImageDraw.Draw(image)
    for s in (-1, 1):
        x = 512+s*254
        pen.text((x, 92), "PAL", anchor="mm", font_size=31, fill="#a55233")
        pen.text((x, 116), "ROBOTICS", anchor="mm", font_size=10, fill="#363636")
        x = 512+s*194
        for r, color in ((18, "#292725"), (14, "#985841"), (9, "#51382e")):
            pen.ellipse((x-r, 101-r, x+r, 101+r), color)
    for j in range(-5, 6):
        for i in range(-5, 6):
            u, v = 10*i+5*(j % 2), 9*j
            if u*u+v*v < 46**2:
                pen.ellipse((510+u, 140+v, 514+u, 144+v), "#313133")
    x, y, z = xyz.T
    uv = np.column_stack((512+2*y, 412-2*z))
    uv[x < 0, 1] = 20
    p, n, _, f = part.mesh
    part.mesh = p, n, np.clip(uv/[1024, 512], .005, .995), f
    part.color = (1.,)*4
    part.rough = .39
    part.maps["color"] = "pal-base"
    images["pal-base"] = np.asarray(image)


def _torso(part, images, xyz):
    # Keep the microphones and grille. The split wordmark is on the side
    # panel below the user ports in PAL's single-arm overview.
    atlas = images[part.maps["color"]].copy()
    atlas[385:422, 164:348] = atlas[380, 160]
    side = Image.new("RGB", (512, 224), tuple(atlas[380, 160]))
    pen = ImageDraw.Draw(side)
    pen.rounded_rectangle((110, 24, 402, 59), 5, "#88898b")
    pen.rectangle((118, 28, 394, 56), "#292b2e")
    pen.text((256, 112), "TIAGo", anchor="mm", font_size=58, fill="#c5632c")
    pen.rectangle((140, 111, 372, 114), tuple(atlas[380, 160]))
    # Place the side projection below the front projection; other robot
    # parts continue to reference the untouched original atlas.
    p, n, uv, f = part.mesh
    uv = uv.copy()
    uv[:, 1] *= .5
    x, y, z = xyz.T
    panel = (abs(y).reshape(-1, 3).min(axis=1) > 163).repeat(3)
    uv[panel, 0] = (256-2*np.sign(y[panel])*(x[panel]+24))/1024
    uv[panel, 1] = (540-1.65*z[panel])/1024
    part.mesh = p, n, uv, f
    for role in ("color", "orm"):
        source = atlas if role == "color" else images[part.maps[role]]
        result = np.tile(source, (2, 1, 1))
        result[512:] = source[380, 160]
        if role == "color":
            result[540:764, :512] = side
        key = f"pal-torso-{role}"
        images[key] = result
        part.maps[role] = key


def finish(m, i, part, images):
    """Apply material overrides to modeled robot components only."""
    label = m.geom(i).name
    mesh = m.geom_dataid[i]
    if label.startswith("robot:"):
        finish = _HARDWARE[label.split(":")[1]]
    elif m.geom_type[i] != mj.mjtGeom.mjGEOM_MESH:
        return
    else:
        name = m.mesh(mesh).name
        mat = m.mat(m.geom_matid[i]).name if m.geom_matid[i] >= 0 else ""
        if name == "torso_lift_with_arm" and mat == "tiago_atlas":
            _torso(part, images, _local(m, mesh, part.mesh[0]))
            return
        if name == "base" and mat == "tiago_base":
            _base(part, images, _local(m, mesh, part.mesh[0]))
            return
        if name == "base_ring" and mat == "orange":
            finish = ((.73, .175, .026), .29, .08)
        elif mat.startswith("tiago_"):
            if mat in ("tiago_atlas", "tiago_trim"):
                return
            finish = {"tiago_arm": _GRAPHITE, "tiago_wrist": _SATIN,
                      "tiago_shell": _SATIN, "tiago_finger": _RUBBER}.get(mat)
            if name in ("arm_3", "arm_4"):
                finish = ((.011, .012, .014), .235, .12)
        elif name.startswith(("link", "hand_", "finger_")) and mj.mj_name2id(
                m, mj.mjtObj.mjOBJ_MESH, "link0_8") >= 0:
            finish = {"white": _SATIN, "off_white": _ABS, "black": _GRAPHITE}.get(mat)
            if name in ("finger_1", "hand_1", "hand_2"):
                finish = _RUBBER
            elif name in ("link0_0", "link0_2", "link0_4", "link0_10", "finger_0"):
                finish = _STEEL
        else:
            return
    if finish is not None:
        color, part.rough, part.metal = finish
        part.color = (*color, 1.)
