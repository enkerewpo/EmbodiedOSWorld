"""Room and patio schedules. Coordinates are meters above the finished floor."""
from itertools import count

import mujoco as mj
import numpy as np

from .. import SCENES
from ..robots import finishes
from .assembly import Assembly
from .furniture import material, model, planter, proxy
from .joinery import doors

# Aim the afternoon sun through the picture window, across the countertop.
SUN = (-.91, .40, -.59)
LUMENS = 1100
SAMPLES = 128
LAMPS = ((-1.7, -.9, 2.63), (1.7, -.9, 2.63), (-1.7, 1., 2.63), (1.7, 1., 2.63))


def layout(model):
    return next((s for s in SCENES if mj.mj_name2id(
        model, mj.mjtObj.mjOBJ_SITE, "scene:"+s) >= 0), None)


def lamps(scene, model=None):
    # Rooms from a scene file carry their own lamps, fixed to the world.
    sites = [] if model is None else map(model.site, range(model.nsite))
    own = [s for s in sites if s.name.startswith("lamp:")]
    if own:
        floor = model.geom("floor").pos[2]
        return tuple((float(s.pos[0]), float(s.pos[1]), float(s.pos[2]-floor)) for s in own)
    if scene == "patio":
        return ()
    if scene == "apartment":
        return LAMPS + ((0, 2.7, 2.63), (0, 5., 2.63))
    return LAMPS


def _camera(a, name, eye, target, fovy):
    forward = np.subtract(target, eye)
    right = np.cross(forward, [0, 0, 1])
    a.body.add_camera(name=name, pos=eye-a.origin, fovy=fovy,
                      xyaxes=np.r_[right, np.cross(right, forward)])


def sideboard(a, x, y):
    """Front faces south. Independent sliding trays and a pair of doors."""
    for dx in (-.72, .72):
        for dy in (.065, .435):
            a.disc("iron", x+dx, y+dy, 0, .14, .025)
    a.box("board", (x, y+.25, .16), (1.56, .5, .04))
    for dx in (-.765, -.145, .765):
        a.box("oak", (x+dx, y+.252, .47), (.03, .456, .58))
    a.box("board", (x, y+.49, .47), (1.50, .02, .58))
    a.box("oak", (x, y+.25, .783), (1.60, .54, .046))
    for name, z in (("drawer_top", .615), ("drawer_bottom", .325)):
        case = a.part(name+"_case", (x-.455, y+.35, z))
        tray = case.part(name, (x-.455, y+.35, z), (0, -1, 0), .37, slide=True)
        cx = x-.455
        tray.box("paint", (cx, y+.01, z), (.61, .02, .282))
        tray.box("oak", (cx, y+.235, z-.115), (.56, .43, .018))
        for dx in (-.27, .27):
            tray.box("oak", (cx+dx, y+.235, z), (.02, .43, .212))
        tray.box("oak", (cx, y+.44, z), (.52, .02, .212))
        tray.handle(cx, y, z, .24)
        tray.inside((cx, y+.225, z), (.52, .41, .212))
    doors(a, x+.315, .91, .18, .76, y-.004, ("cabinet_left", "cabinet_right"), "oak")
    planter(a, x+.52, y+.22, .806, .50)


def daylight(spec):
    """MuJoCo daylight for rooms and the modeled kitchen."""
    spec.worldbody.add_light(type=mj.mjtLightType.mjLIGHT_DIRECTIONAL, dir=SUN,
                     ambient=[.16]*3, diffuse=[.53, .50, .45], castshadow=False)
    # Classic GL shows display colors directly. Studio reads linear reflectance
    # from the finish schedule and uses its own radiance probe and sky.
    spec.add_texture(name="daylight", type=mj.mjtTexture.mjTEXTURE_SKYBOX,
                     builtin=mj.mjtBuiltin.mjBUILTIN_GRADIENT, width=256, height=1536,
                     rgb1=[.28, .49, .74], rgb2=[.88, .91, .95])
    spec.visual.headlight.ambient = [.25, .25, .26]


def prepare(spec, scene, floor):
    """Ground, sun and sky shared by the built-in rooms and those from scene files."""
    # One continuous collision plane. Finish layers stop at the threshold.
    spec.stat.extent = 12.46
    spec.visual.quality.numslices = 16
    spec.visual.quality.numstacks = 10
    spec.geom("floor").rgba = [0]*4
    spec.geom("floor").size = [5, 8, .1]
    a = Assembly(spec, spec.worldbody, (0, 0, -floor), count())
    a.body.add_site(name="scene:"+scene, pos=-a.origin, size=[.001]*3, rgba=[0]*4)
    daylight(spec)
    finishes.detail(spec)
    return a


def build(spec, scene, floor):
    a = prepare(spec, scene, floor)
    if scene == "connected":
        for name, y, dx, dy in (("doorway", 1.85, .90, .06), ("delivery", 4.5, 1.3, 1.1),
                                ("indoors", 0, 1.3, 1.)):
            a.body.add_site(name=name, type=mj.mjtGeom.mjGEOM_BOX, pos=[0, y, floor+1],
                            size=[dx, dy, 1.1], rgba=[0]*4)
    sideboard(a, 2.12, 1.15)
    if scene != "patio":
        _interior(a, scene)
    if scene != "apartment":
        _yard(a, scene)
    for x, y, z in lamps(scene):
        a.disc("brass", x, y, 2.665, .035, .11)
        a.disc("light", x, y, 2.66, .005, .094)
    for geom in spec.geoms:
        if geom.name.startswith("fixture:"):
            geom.rgba[:3] = geom.rgba[:3]**.60
    if scene == "patio":
        _camera(a, "observer", (2.72, -2.85, 1.55), (-.60, 1.10, .72), 42)
    else:
        # The deeper apartment floor clips a triangle at 51° on software CGL.
        fovy = 53 if scene == "apartment" else 51
        _camera(a, "observer", (-2.82, -2.04, 1.46), (.09, .58, .86), fovy)


def _interior(a, scene):
    end = 6.8 if scene == "apartment" else 1.85
    a.box("parquet", (0, (end-2.65)/2, -.04), (6.8, end+2.65, .08), contype=0, conaffinity=0)
    a.box("ceiling", (0, (end-2.65)/2, 2.76), (6.8, end+2.65, .12))
    a.box("lime", (0, -2.71, 1.35), (6.8, .12, 2.7))
    a.box("lime", (-3.46, (end-2.65)/2, 1.35), (.12, end+2.65, 2.7))
    # Recessed baseboard, wood soffit and the outside edge of the flat roof.
    for side in (-1, 1):
        a.box("trim", (side*3.386, -.43, .055), (.028, 4.44, .11))
        a.box("trim", (side*2.166, 1.776, .055), (2.412, .028, .11))
    a.box("trim", (0, -2.636, .055), (6.744, .028, .11))
    if scene == "connected":
        _facade(a)
        for x in (-1.34, 1.34):
            a.box("iron", (x, 1.94, 1.82), (.106, .06, .18))
            a.disc("iron", x, 2.018, 1.68, .28, .052)
            a.disc("light", x, 2.018, 1.74, .16, .054)
        _dining(a)
    else:
        _lounge(a)
    _picture_window(a)
    if scene == "apartment":
        a.box("lime", (3.46, (end+1.85)/2, 1.35), (.12, end-1.85, 2.7))
        _study(a)
    for side in (-1, 1):
        if scene == "apartment":
            a.box("lime", (2.18*side, 1.85, 1.35), (2.44, .12, 2.70))
        a.box("oak", (.93*side, 1.85, 1.16), (.06, .18, 2.32))
    a.box("lime", (0, 1.85, 2.51), (1.92, .12, .38))
    a.box("oak", (0, 1.85, 2.29), (1.80, .18, .06))


def _yard(a, scene):
    start = 1.85 if scene == "connected" else -3.4

    def paving(key, x, width, y0, y1):
        a.box(key, (x, (y0+y1)/2, -.04), (width, y1-y0, .08), contype=0, conaffinity=0)

    # Continue the ground beneath the fence so no sky leaks below the rails.
    a.box("grass", (0, (start+6.4)/2, -.09), (7.04, 6.72-start, .02), contype=0, conaffinity=0)
    paving("floor", -1.0, 4.80, start, 6.4)
    paving("grass", 1.98, 1.16, 1.85, 6.4)
    paving("soil", 2.98, .84, 1.85, 6.4)
    a.box("board", (2.56, 4.20, .039), (.047, 4.40, .078))
    for j in range(9):
        model(a, "potted_plant_02", (2.94+.11*(-1)**j, 2.18+.478*j, -.025),
              (.68, .90, .78)[j % 3], j*2.4, leaves=True)
    for j in range(6):
        a.box("stone", (1.72, 2.25+.61*j, .0005), (.56, .54, .001),
              contype=0, conaffinity=0)
    if start < 0:
        paving("floor", 2.40, 2., start, 1.85)
        bench(a, -2.21, 1.32)
    _terrace(a, scene)
    for sign in (-1, 1):
        x = sign*3.445
        for y in np.linspace(start+.05, 6.35, 6):
            a.box("board", (x, y, .58), (.09, .09, 1.16))
        a.box("grout", (x+sign*.063, (start+6.4)/2, .04), (.036, 6.4-start, .08))
        for j in range(9):
            a.box("cedar", (x+sign*.063, (start+6.4)/2, .135+.12*j), (.035, 6.4-start, .11))
    for y in ([6.46] if start > 0 else [6.46, start-.06]):
        for x in np.linspace(-3.35, 3.35, 5):
            a.box("board", (x, y, .58), (.09, .09, 1.16))
        a.box("grout", (0, y+np.sign(y)*.063, .04), (6.8, .036, .08))
        for j in range(9):
            a.box("cedar", (0, y+np.sign(y)*.063, .135+.12*j), (6.8, .035, .11))
    for i, x in enumerate((1.52, .67, -.04, -.79, -1.59, -2.45)):
        planter(a, x, 6.06, 0, (1., .80, 1.15)[i % 3], 1+i % 2, i*2.4)
    planter(a, -2.84, 2.51, 0, 1.06, 1)
    if scene == "patio":
        model(a, "planter_box_01", (2.92, .06, 0), yaw=np.pi/2)
        proxy(a, (2.92, .06, .20), (.40, .90, .40))
        for j in range(3):
            model(a, "potted_plant_02", (2.92, -.22+.28*j, .364), .52, j*1.7, leaves=True)
    _camera(a, "garden", (2.74, 6.25, 2.64), (-.15, 2.51, 1.20), 55)
    if scene == "connected":
        _camera(a, "threshold", (.97, 3.91, 1.23), (0, 1.35, .84), 55)
        _camera(a, "departure", (2.17, -1.81, 1.35), (.12, .55, .79), 46)
        _camera(a, "delivery", (1.51, 4.97, 1.18), (.06, 3.29, .74), 54)
        _camera(a, "approach", (-.64, 3.78, 1.03), (.02, 1.80, .81), 48)


def books(a, x, y, z, n):
    for i in range(n):
        h = .19 + .018*((i*13) % 5)
        a.box(("iron", "linen", "clay", "paint", "oak")[i % 5],
              (x+i*.042, y, z+h/2), (.041, .16, h), contype=0, conaffinity=0)
        a.box("chalk", (x+i*.042, y-.081, z+h-.04), (.028, .002, .009), contype=0, conaffinity=0)


def _study(a):
    # The second doorway is offset, leaving a turning bay in the hallway.
    for x, w in ((-1.485, 3.83), (2.565, 1.67)):
        a.box("lime", (x, 3.5, 1.35), (w, .12, 2.70))
    for x in (.46, 1.70):
        a.box("oak", (x, 3.5, 1.13), (.06, .18, 2.26))
    a.box("oak", (1.08, 3.5, 2.29), (1.30, .18, .06))
    a.box("lime", (1.08, 3.5, 2.51), (1.30, .12, .38))
    a.box("lime", (0, 6.86, 1.35), (6.8, .12, 2.7))
    # Writing desk with a trestle at each end and a monitor on a pedestal.
    a.box("oak", (1.26, 6.24, .74), (2.16, .86, .044))
    for x in (.36, 2.16):
        a.box("iron", (x, 6.24, .359), (.056, .63, .718))
    a.box("iron", (1.26, 6.45, .775), (.34, .2, .026))
    a.box("iron", (1.26, 6.45, .95), (.08, .06, .324))
    a.box("iron", (1.26, 6.40, 1.12), (.70, .04, .42))
    a.box("smoke", (1.26, 6.377, 1.12), (.67, .006, .39))
    a.box("chalk", (1.26, 6.06, .772), (.41, .14, .02))
    planter(a, .48, 6.34, .762, .45)
    books(a, 1.88, 6.4, .762, 6)
    chair(a, 1.26, 5.34, np.pi)
    for x in (-2.48, -1.04):
        model(a, "wooden_bookshelf_worn", (x, 6.46, 0))
        proxy(a, (x, 6.46, 1.03), (1.36, .56, 2.06))
        for j, z in enumerate((.38, .67, .948, 1.278, 1.68)):
            books(a, x-.51+.17*(j % 3), 6.38, z, 5+j)
    planter(a, -1.38, 6.46, 2.064, .48)
    _camera(a, "study", (.05, 3.77, 1.32), (.05, 6.38, 1.19), 65)
    _camera(a, "hall", (-3.04, 2.45, 1.46), (.9, 2.72, 1.12), 62)


def _lounge(a):
    model(a, "sofa_02", (-2.19, 1.24, 0), 1.14)
    proxy(a, (-2.19, 1.24, .218), (2.06, .90, .436))
    proxy(a, (-2.19, 1.58, .62), (2.06, .19, .368))
    for x, angle in ((-2.73, .23), (-1.64, -.25)):
        model(a, "throw_pillows_01", (x, 1.23, .399), .85, angle)
    # Framed reliefs on the feature wall.
    for i, x in enumerate((-2.69, -1.74)):
        a.box("board", (x, 1.766, 1.66), (.78, .048, 1.1))
        a.box("chalk", (x, 1.738, 1.66), (.732, .008, 1.05))
        a.rod(("clay", "paint")[i], (x, 1.734, 1.79), (x, 1.73, 1.79), .256)
        for j in range(6):
            a.box(("paint", "clay")[i], (x, 1.726, 1.33+j*.055), (.51, .008, .039))
    a.box("rug", (-2.17, -.04, .002), (2.20, 1.63, .004), contype=0, conaffinity=0)
    # Coffee table and a stack of clothbound books.
    model(a, "modern_coffee_table_01", (-2.19, .05, .004), yaw=np.pi/2)
    proxy(a, (-2.19, .05, .37), (1.20, .60, .048))
    for x in (-2.71, -1.67):
        for y in (-.18, .28):
            proxy(a, (x, y, .175), (.055, .055, .342))
    for j, finish in enumerate(("linen", "paint", "clay")):
        a.box(finish, (-1.94, .02, .410+j*.032), (.30-.02*j, .21, .032))
    planter(a, -2.55, .08, .394, .36)
    _cloth(a, -2.24, .07, .394)
    books(a, 1.55, 1.40, .806, 7)
    model(a, "modern_arm_chair_01", (2.55, -.69, 0), yaw=-1.90)
    proxy(a, (2.55, -.69, .39), (.91, .80, .78))
    planter(a, 2.96, -2.18, 0, 1., 1)


def _cloth(a, x, y, z):
    from .cloth import _shell
    from .furniture import ROOT

    with np.load(ROOT.parent/"cloth.npz") as data:
        a.mesh("dishcloth", *_shell(data["dishcloth"] + [x-1.69, y-.976, z-.90]))


def chair(a, x, y, yaw=0.):
    model(a, "dining_chair_02", (x, y, 0), yaw=yaw)
    proxy(a, (x, y, .24), (.42, .49, .48))
    proxy(a, (x, y+.222*np.cos(yaw), .72), (.42, .05, .48))


def _dining(a):
    model(a, "dining_table", (-2.14, .19, 0), .88)
    proxy(a, (-2.14, .19, .671), (1.80, 1.01, .09))
    for x in (-2.89, -1.39):
        for y in (-.21, .59):
            proxy(a, (x, y, .313), (.085, .085, .626))
    for x in (-2.59, -1.69):
        chair(a, x, 1.04)
        chair(a, x, -.66, np.pi)
    planter(a, -1.70, .11, .718, .48)
    # Reuse the three kitchen scans on a serving board between the place settings.
    from .pantry import breakfast
    offset = np.array([-2.24, .03, .717]) - [.04, 1.035, .90]
    start = len(a.body.geoms)
    breakfast(Assembly(a.spec, a.body, a.origin-offset, a.serial))
    board, *details = a.body.geoms[start:]
    board.quat = [1, 0, 0, 0]
    for geom in details:
        geom.contype = geom.conaffinity = 0
    model(a, "wooden_bookshelf_worn", (1.13, -2.29, 0), yaw=np.pi)
    proxy(a, (1.13, -2.29, 1.03), (1.36, .56, 2.06))
    planter(a, 2.79, -.46, 0, 1., 1)
    books(a, 1.55, 1.40, .806, 7)


def _picture_window(a):
    # A picture window with a deep oak stool and slim mullions.
    for y, w in ((-2.34, .62), (1.51, .68)):
        a.box("lime", (3.46, y, 1.35), (.12, w, 2.70))
    for z, h in ((.38, .76), (2.54, .32)):
        a.box("lime", (3.46, -.43, z), (.12, 3.2, h))
    # Rolled shade and cord, raised above the transom.
    a.rod("linen", (3.33, -2.05, 2.4), (3.33, 1.19, 2.4), .059)
    a.box("linen", (3.282, -.43, 2.29), (.009, 3.19, .22))
    a.rod("board", (3.282, -2.03, 2.18), (3.282, 1.17, 2.18), .011)
    a.disc("brass", 3.326, -2.075, 1.49, .91, .002)
    a.disc("board", 3.326, -2.075, 1.42, .07, .012)
    mullions = (-2., -.95, .09, 1.14)
    for y in mullions:
        a.box("iron", (3.46, y, 1.59), (.083, .055, 1.58))
    for y0, y1 in zip(mullions, mullions[1:]):
        a.box("iron", (3.46, (y0+y1)/2, 2.12), (.083, y1-y0-.055, .045))
    a.box("oak", (3.36, -.43, .78), (.29, 3.2, .04))
    a.box("grass", (5.2, -.42, -.055), (3.36, 5, .11))
    for i in range(4):
        model(a, "potted_plant_02", (4.51, -1.93+1.02*i, -.04), 2.4, i*2.41, leaves=True)


def bench(a, x, y):
    model(a, "painted_wooden_bench", (x, y, 0), 1.06)
    proxy(a, (x, y, .23), (1.23, .50, .46))
    proxy(a, (x, y+.19, .68), (1.23, .077, .44))


def _terrace(a, scene):
    x = -.18 if scene == "connected" else -2.29
    bench(a, x, 5.50)
    # A second work surface with a matching slatted trestle frame.
    # The low garden table has one continuous contact surface below the slats.
    for leg in (x-.71, x+.71):
        for y in (4.26, 4.90):
            a.box("iron", (leg, y, .28), (.061, .061, .56))
        a.box("iron", (leg, 4.58, .579), (.064, .79, .038))
    a.body.add_geom(name="patio_table", type=mj.mjtGeom.mjGEOM_BOX,
                    pos=(x, 4.58, .619)-a.origin, size=[.935, .4175, .021], rgba=[0]*4)
    for j in range(7):
        a.box("oak", (x, 4.22+j*.12, .619), (1.87, .115, .042), contype=0, conaffinity=0)
    planter(a, x-.51, 4.60, .64, .46)
    _cloth(a, x-.18, 4.74, .64)
    model(a, "outdoor_table_chair_set_01", (-1.61, 2.48, 0))
    proxy(a, (-1.61, 2.48, .70), (.59, .59, .052))
    proxy(a, (-1.61, 2.48, .337), (.40, .40, .674))
    # Freestanding parasol with ribs radiating from the hub.
    a.disc("grout", -2.31, 3.48, 0, .085, .31)
    a.disc("board", -2.31, 3.48, .085, 2.51, .033)
    angles = np.arange(13)*np.pi/6
    rim = np.c_[np.cos(angles), np.sin(angles), np.zeros_like(angles)]*1.13
    hub = np.array([-2.31, 3.48, 2.58])
    for i in range(12):
        end = hub+rim[i]-[0, 0, .34]
        a.rod("board", hub-[0, 0, .025], end-[0, 0, .025], .014)
        p = np.array([hub, end, hub+rim[i+1]-[0, 0, .34]])
        f = [[0, 1, 2], [5, 4, 3], [0, 3, 4], [0, 4, 1], [1, 4, 5], [1, 5, 2],
             [2, 5, 3], [2, 3, 0]]
        a.mesh("linen" if i % 2 else "rust", np.vstack((p, p-[0, 0, .012])),
               np.asarray(f), np.tile([[0, 0], [1, 0], [0, 1]], (2, 1)))


def finish_stock(part, images, space):
    """Tile surveyed materials in room meters, before the lightmap UV pass."""
    key = part.name.split(":")[1]
    dining = space == "connected"
    fields = {
        "parquet": ("herringbone_parquet" if dining else "wood_floor", 2.6),
        "floor": ("precast_stone_paving", 2.4),
        "stone": ("floor_tiles_06", 1.6),
        "soil": ("farm_soil", 1.5),
        "roof": ("clay_roof_tiles_02", 2.),
        "grass": ("grass_ground", 2.),
        "lime": ("grey_plaster_02" if dining else "white_plaster_02", 2.5),
        "render": ("white_plaster_02", 2.5),
    }
    if key in fields:
        name, repeat = fields[key]
        tint = {"grass": (.54, 1., .52), "lime": (.80, .96, .91) if dining else (1., 1., 1.)}
        material(part, images, name, tint.get(key, (1., 1., 1.)))
        if key != "roof":
            part.mesh[2][:] *= (1.2 if key == "floor" else .85)/repeat
    elif key == "rug":
        y, x = np.indices((384, 512))
        rim = np.minimum.reduce((x, 511-x, y, 383-y))
        lines = (np.minimum((x+y) % 32, (x-y) % 32) < 3) & (rim > 16)
        tone = np.random.default_rng(971).normal(217, 12, x.shape)
        tone -= 86*(lines | (abs(rim-9) <= 2))
        images["rug"] = np.repeat(np.uint8(tone.clip(0, 255))[:, :, None], 3, axis=2)
        part.maps["color"] = "rug"
        part.mesh[2][:] /= np.maximum(part.mesh[2].max(axis=0), 1e-6)
    elif key in ("teal", "rust", "linen"):
        if "weave" not in images:
            y, x = np.indices((512, 512))
            tone = np.random.default_rng(49).normal(224, 9, x.shape)
            tone += 9*np.sin(x*np.pi/2)+11*np.cos(y*np.pi/2)
            images["weave"] = np.repeat(np.uint8(tone.clip(0, 255))[:, :, None], 3, axis=2)
        part.maps["color"] = "weave"
        part.mesh[2][:] *= 3


def _facade(a):
    # Paired recesses pass daylight through both sides of the wall.
    for side in (-1, 1):
        x = 2.18*side
        for off in (-.97, .97):
            a.box("render", (x+off, 1.85, 1.35), (.50, .12, 2.70))
        for z, h in ((.48, .96), (2.46, .48)):
            a.box("render", (x, 1.85, z), (1.44, .12, h))
        a.box("stone", (x, 1.89, .986), (1.44, .24, .052))
        for off in (-.689, 0, .689):
            a.box("iron", (x+off, 1.865, 1.616), (.062, .09, 1.208))
        for off in (-.3445, .3445):
            for z in (1.04, 1.932, 2.192):
                a.box("iron", (x+off, 1.865, z), (.627, .09, .056))
        a.box("grout", (x, 1.93, .112), (2.44, .04, .224))
    # Sloped overhang with clay covering, wood soffit, fascia and gutter.
    a.box("board", (0, 2.16, 2.752), (7.45, .50, .104))
    a.box("trim", (0, 2.43, 2.788), (7.49, .04, .184))
    a.rod("iron", (-3.73, 2.49, 2.82), (3.73, 2.49, 2.82), .052)
    for side in (-1, 1):
        a.disc("iron", side*3.26, 1.995, .02, 2.65, .042)
        a.rod("iron", (side*3.26, 1.995, 2.67), (side*3.26, 2.49, 2.82), .042)
        eave = -.40+side*2.87
        corners = np.array([[-3.76, -.40, 3.96], [3.76, -.40, 3.96],
                            [3.76, eave, 2.89], [-3.76, eave, 2.89]])
        faces = np.array([[0, 1, 2], [0, 2, 3], [6, 5, 4], [7, 6, 4],
                          [0, 4, 5], [0, 5, 1], [1, 5, 6], [1, 6, 2],
                          [2, 6, 7], [2, 7, 3], [3, 7, 4], [3, 4, 0]])
        a.mesh("roof", np.vstack((corners, corners-[0, 0, .070])),
               faces if side > 0 else faces[:, ::-1],
               np.tile([[0, 0], [3.76, 0], [3.76, 1.53], [0, 1.53]], (2, 1)))
    a.rod("clay", (-3.76, -.40, 3.95), (3.76, -.40, 3.95), .083)
