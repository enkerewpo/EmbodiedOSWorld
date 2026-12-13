"""Fabrication schedule shared by MuJoCo, Blender and Studio. Meters, finished floor Z=0.

The construction helpers accept *closed*, room-space coordinates, including on
moving subassemblies. Only the hinge or slide origin changes coordinate frames.
"""
from itertools import count
from math import cos, pi, sin

import mujoco as mj
import numpy as np

from ._kitchen_assets import root, texture

# Linear reflectance, perceptual roughness, metallic fraction.
FINISH = {
    "soil": ((.16, .08, .04), .91, 0),
    "roof": ((.39, .133, .066), .74, 0),
    "render": ((.59, .50, .40), .85, 0),
    "parquet": ((.54, .311, .152), .52, 0),
    "rug": ((.55, .48, .364), .92, 0),
    "teal": ((.055, .176, .176), .86, 0),
    "rust": ((.67, .21, .065), .81, 0),
    "shoot": ((.096, .16, .039), .67, 0),
    "horizon": ((.001, .001, .001), 1., 0),
    "grass": ((.092, .152, .032), .89, 0),
    "cedar": ((.305, .161, .088), .71, 0),
    "crumb": ((.51, .24, .065), .76, 0),
    "croissant": ((1., 1., 1.), .53, 0),
    "lemon": ((1., 1., 1.), .41, 0),
    "food_apple_01": ((1., 1., 1.), .34, 0),
    "towel": ((1., 1., 1.), .86, 0),
    "dishcloth": ((1., 1., 1.), .81, 0),
    "lime": ((.72, .66, .55), .84, 0),
    "ceiling": ((.81, .79, .72), .87, 0),
    "trim": ((.67, .62, .52), .39, 0),
    "chalk": ((.77, .74, .66), .24, 0),
    "stone": ((.60, .54, .45), .32, 0),
    "floor": ((.42, .36, .29), .49, 0),
    "grout": ((.32, .295, .25), .84, 0),
    "oak": ((.45, .242, .103), .4, 0),
    "board": ((.285, .129, .049), .48, 0),
    "paint": ((.073, .148, .133), .36, 0),
    "lip": ((.088, .163, .143), .33, 0),
    "steel": ((.56, .55, .52), .31, .93),
    "nickel": ((.68, .68, .65), .155, .98),
    "brass": ((.73, .44, .17), .29, .92),
    "iron": ((.029, .032, .033), .38, .46),
    "smoke": ((.016, .021, .025), .103, .24),
    "clay": ((.47, .137, .065), .59, 0),
    "leaf": ((.055, .157, .031), .64, 0),
    "sage": ((.139, .25, .064), .68, 0),
    "linen": ((.68, .55, .4), .81, 0),
    "light": ((1., .64, .32), .35, 0),
    "lit_white": ((1., .86, .62), .35, 0),
    "lit_green": ((.05, .85, .22), .35, 0),
    "lit_amber": ((1., .36, .02), .35, 0),
    "lit_red": ((.95, .03, .02), .35, 0),
    "pane": ((.50, .62, .62), .05, 0),
    "screen": ((.02, .09, .12), .12, 0),
    "carton": ((.43, .27, .14), .88, 0),
    "safety": ((.80, .42, .02), .48, 0),
    "lit_screen": ((.16, .42, .52), .20, 0),
    "lens": ((.018, .019, .021), .16, 0),
    "marking": ((.74, .74, .70), .62, 0),
    "asphalt": ((.052, .054, .058), .93, 0),
    "concrete": ((.33, .32, .30), .86, 0),
    "curb": ((.42, .41, .38), .84, 0),
    "rubber": ((.045, .047, .05), .78, 0),
    "enamel": ((.10, .21, .15), .46, .1),
}
MAPS = {}  # finishes with photographs: role to file, and the width of one tile in meters
G = mj.mjtGeom


class Assembly:
    def __init__(self, spec, body, origin, serial, rename=str):
        self.spec, self.body, self.origin, self.serial = spec, body, np.array(origin), serial
        self.rename = rename  # Scene files place several copies of one fixture.

    def part(self, name, xyz, axis=None, limit=1.59, slide=False):
        name = self.rename(name)
        body = self.body.add_body(name=name, pos=xyz-self.origin)
        if axis:
            end = np.degrees(limit) if not slide and self.spec.compiler.degree else limit
            body.add_joint(name=name, axis=axis, limited=True, range=[0, end],
                           type=mj.mjtJoint.mjJNT_SLIDE if slide else mj.mjtJoint.mjJNT_HINGE,
                           frictionloss=.5 if slide else .08, damping=18 if slide else 2)
        return Assembly(self.spec, body, xyz, self.serial, self.rename)

    def inside(self, xyz, dims):
        self.body.add_site(name=self.body.name+"_inside", type=G.mjGEOM_BOX,
                           pos=xyz-self.origin, size=np.array(dims)/2, rgba=[0]*4)

    def solid(self, finish, kind, size, **kwargs):
        color = FINISH[finish][0]
        self.body.add_geom(name=f"fixture:{finish}:{next(self.serial)}", type=kind, size=size,
                           rgba=[*color, .22 if finish == "pane" else 1], density=520, **kwargs)

    def mesh(self, finish, vertices, faces, uv):
        """Visible, range-sensed surface. Keep concave dressing out of convex contacts."""
        name = f"surface_{finish}_{next(self.serial)}"
        self.spec.add_mesh(name=name, uservert=np.asarray(vertices).ravel(),
                           userface=np.asarray(faces).ravel(), usertexcoord=np.asarray(uv).ravel(),
                           inertia=mj.mjtMeshInertia.mjMESH_INERTIA_CONVEX, smoothnormal=True)
        self.solid(finish, G.mjGEOM_MESH, [0]*3, meshname=name, pos=-self.origin,
                   contype=0, conaffinity=0, mass=0)

    def box(self, finish, xyz, dims, **kwargs):
        self.solid(finish, G.mjGEOM_BOX, np.array(dims)/2, pos=xyz-self.origin, **kwargs)

    def rod(self, finish, a, b, radius):
        self.solid(finish, G.mjGEOM_CYLINDER, [radius, 0, 0],
                   fromto=[*(a-self.origin), *(b-self.origin)])

    def disc(self, finish, x, y, base, h, radius):
        self.rod(finish, (x, y, base), (x, y, base+h), radius)

    def oval(self, finish, xyz, radii, quat=(1, 0, 0, 0)):
        self.solid(finish, G.mjGEOM_ELLIPSOID, radii, pos=xyz-self.origin, quat=quat)

    def handle(self, x, face, z, length=.162, vertical=False, finish="brass", depth=.037):
        tangent = np.array((0, 0, 1) if vertical else (1, 0, 0))
        p = np.array([x, face-depth, z])
        self.rod(finish, p-length/2*tangent, p+length/2*tangent, .007)
        for s in (-1, 1):
            a = p+s*(length/2-.019)*tangent
            self.rod(finish, a, a+[0, depth, 0], .0055)
            self.rod(finish, a+[0, depth-.003, 0], a+[0, depth, 0], .01)


def shell(a):
    b = a.box
    # The named plane already provides floor contacts, including outside the room.
    b("floor", (0, -1.4, -.023), (5.6, 5.9, .046), contype=0, conaffinity=0)
    b("ceiling", (0, -1.4, 2.73), (5.6, 5.9, .06))
    b("lime", (0, 1.615, 1.35), (5.84, .13, 2.7))
    b("lime", (0, -4.415, 1.35), (5.84, .13, 2.7))
    b("lime", (-2.865, -1.4, 1.35), (.13, 5.9, 2.7))
    # 210 mm deep masonry reveal. Open lights look out onto the garden.
    for y, z, w, h in [(-2.9, 1.35, 2.9, 2.7), (1.15, 1.35, .8, 2.7),
                        (-.35, .39, 2.2, .78), (-.35, 2.53, 2.2, .34)]:
        b("lime", (2.905, y, z), (.21, w, h))
    for y in (-1.42, -.71, .01, .72):
        b("trim", (2.914, y, 1.57), (.102, .059, 1.58))
        for side in (-1, 1):
            b("iron", (2.944, y+side*.031, 1.57), (.013, .004, 1.54))
    for z in (.812, 1.985, 2.328):
        b("trim", (2.914, -.35, z), (.104, 2.2, .064))
        b("trim", (2.856, -.35, z-.019), (.018, 2.2, .021))
    b("oak", (2.82, -.35, .781), (.335, 2.32, .037))
    b("trim", (2.785, -.35, .738), (.035, 2.24, .055))
    for y in (-1.375, .675):
        b("steel", (2.857, y, 1.25), (.019, .041, .118))
        a.rod("nickel", (2.849, y, 1.29), (2.807, y, 1.29), .01)
        a.disc("nickel", 2.807, y, 1.176, .12, .009)
    # Stacked slats, ladder tapes and pull weight of a raised blind.
    for n in range(14):
        b("board", (2.779, -.35, 2.354-n*.012), (.063, 2.24, .004),
          quat=[cos(.09), 0, sin(.09), 0])
    for y in (-1.21, -.35, .51):
        b("linen", (2.744, y, 2.28), (.003, .022, .18))
    a.disc("linen", 2.75, .696, 1.56, .8, .0015)
    a.disc("board", 2.75, .696, 1.51, .05, .009)
    for side in (-1, 1):
        for width, z, h in ((.018, .049, .098), (.012, .103, .01)):
            b("trim", (side*(2.8-width/2), -1.4, z), (width, 5.9, h))
    b("trim", (0, -4.34, .05), (5.6, .02, .1))
    for x, y in ((-1.34, .33), (.62, -.67), (-1.34, -2.56), (1.54, -2.56)):
        for r, z, h, mat in ((.064, 2.689, .011, "chalk"), (.055, 2.685, .006, "iron"),
                              (.046, 2.684, .002, "light")):
            a.disc(mat, x, y, z, h, r)
    b("trim", (2.558, 1.539, 1.21), (.16, .022, .09))
    for x in (2.524, 2.592):
        b("chalk", (x, 1.52, 1.21), (.058, .016, .068))


def doors(a, x, width, z0, z1, face, names, finish):
    """Two 20 mm doors with a 4 mm reveal and offset barrel pivots."""
    h = z1-z0-.004
    z, w = (z1+z0)/2, width/2-.004
    for side, name in zip((-1, 1), names):
        panel = a.part(name, (x+side*(width/2-.002), face-.007, z),
                       (0, 0, side), 1.39 if name == "upper0_l" else pi/2)
        cx = x+side*width/4
        panel.box(finish, (cx, face+.010, z), (w, .020, h))
        if finish == "paint":
            for sign in (-1, 1):
                panel.box("lip", (cx+sign*(w/2-.017), face-.003, z), (.034, .006, h))
                panel.box("lip", (cx, face-.003, z+sign*(h/2-.017)), (w-.068, .006, .034))
        panel.handle(x+side*.057, face, z0+.152 if z0 > 1 else z1-.159, .168, True)


def cabinets(a):
    b = a.box
    b("iron", (1.00, 1.213, .055), (2.79, .556, .11))
    for x, w, names in ((0, .80, ("cabinet_left", "cabinet_right")),
                        (1.26, .84, ("basin_l", "basin_r")),
                        (2.04, .72, ("pan_l", "pan_r"))):
        unit = a.part("cabinet" if not x else names[0]+"_case", (x, 1.16, .49))
        unit.inside((x, 1.18, .49), (w-.048, .59, .69))
        unit.box("oak", (x, 1.522, .49), (w, .018, .756))
        unit.box("oak", (x, 1.19, .12), (w, .65, .02))
        for s in (-1, 1):
            unit.box("oak", (x+s*(w/2-.009), 1.19, .5), (.018, .65, .735))
        doors(unit, x, w, .11, .864, .838, names, "paint")
    for name, z in (("drawer_top", .64), ("drawer_bottom", .34)):
        case = a.part(name+"_case", (.62, 1.16, z))
        drawer = case.part(name, (.62, 1.16, z), (0, -1, 0), .39, True)
        drawer.inside((.62, 1.11, z), (.34, .45, .202))
        drawer.box("oak", (.62, 1.125, z-.114), (.38, .51, .018))
        for s in (-1, 1):
            drawer.box("oak", (.62+s*.182, 1.125, z), (.016, .51, .21))
            drawer.box("steel", (.62+s*.197, 1.125, z-.074), (.012, .51, .033))
        drawer.box("oak", (.62, 1.37, z), (.35, .02, .21))
        drawer.box("paint", (.62, .848, z), (.436, .020, .296))
        drawer.handle(.62, .838, z)
    for z in (.149, .827):
        b("paint", (.62, .848, z), (.436, .02, .073))
    # Full-height lacquered splash with hand-set narrow glazed tiles.
    for left, right, top in ((-.40, 2.4, 1.47), (-2.72, -1.25, 1.68)):
        b("grout", ((left+right)/2, 1.535, (top+.9)/2), (right-left, .029, top-.9))
        nx, nz = round((right-left)/.076), round((top-.9)/.19)
        w, h = (right-left)/nx, (top-.9)/nz
        for i in range(nx):
            for j in range(nz):
                b("chalk", (left+(i+.5)*w, 1.514, .9+(j+.5)*h), (w-.0028, .014, h-.003))
    for x in (-.23, .77, 2.18, -2.42):
        b("trim", (x, 1.498, 1.102), (.145, .019, .083))
        for dx in (-.034, .034):
            a.rod("chalk", (x+dx, 1.49, 1.102), (x+dx, 1.482, 1.102), .027)
            for p in (-.0095, .0095):
                a.rod("iron", (x+dx+p, 1.482, 1.102), (x+dx+p, 1.48, 1.102), .0029)
    for i, (x, w, base) in enumerate(((0, .8, 1.47), (.76, .72, 1.86), (1.525, .81, 1.47))):
        for s in (-1, 1):
            b("oak", (x+s*(w/2-.009), 1.36, (base+2.33)/2), (.018, .35, 2.33-base))
        for z in (base+.01, (base+2.33)/2, 2.32):
            b("oak", (x, 1.36, z), (w-.036, .35, .02))
        doors(a, x, w, base, 2.33, 1.154, (f"upper{i}_l", f"upper{i}_r"), "oak")
        if i != 1:
            b("light", (x, 1.235, 1.466), (w-.062, .017, .006))
    for z in (1.48, 1.884):
        b("oak", (2.166, 1.395, z), (.468, .30, .036))


def plumbing(a):
    counter = a.part("counter", (.64, 1.16, .9))
    # The four pieces leave a through-cut, including in the depth renderer.
    for x0, x1, y0, y1 in ((-.4, 1.026, .803, 1.505), (1.494, 2.414, .803, 1.505),
                            (1.026, 1.494, .803, .91), (1.026, 1.494, 1.41, 1.505)):
        counter.box("stone", ((x0+x1)/2, (y0+y1)/2, .884), (x1-x0, y1-y0, .032))
        counter.box("stone", ((x0+x1)/2, y0+.002, .877), (x1-x0, .008, .013))
    sink = a.part("sink", (1.26, 1.16, .9))
    sink.inside((1.26, 1.16, .803), (.45, .482, .19))
    sink.box("steel", (1.26, 1.16, .70), (.468, .5, .012))
    for s in (-1, 1):
        sink.box("steel", (1.26+s*.231, 1.16, .8), (.006, .50, .20))
        sink.box("steel", (1.26, 1.16+s*.247, .8), (.46, .006, .20))
        sink.box("nickel", (1.26+s*.238, 1.16, .902), (.018, .524, .004))
        sink.box("nickel", (1.26, 1.16+s*.254, .902), (.468, .016, .004))
    sink.disc("nickel", 1.26, 1.26, .706, .004, .049)
    sink.disc("iron", 1.26, 1.26, .71, .001, .038)
    sink.disc("steel", 1.26, 1.26, .711, .002, .029)
    sink.disc("steel", 1.26, 1.454, .9, .012, .035)
    sink.disc("nickel", 1.26, 1.454, .912, .11, .023)
    sink.rod("nickel", (1.26, 1.454, .975), (1.312, 1.454, .975), .019)
    sink.disc("nickel", 1.308, 1.454, .978, .098, .006)
    tap = sink.part("sink_spout", (1.26, 1.454, 1.024), (0, 0, 1), 1.32)
    tap.disc("nickel", 1.26, 1.454, 1.024, .139, .013)
    arc = [(1.26, 1.339+.115*cos(t), 1.163+.115*sin(t)) for t in np.linspace(0, pi, 19)]
    for p, q in zip(arc, arc[1:]):
        tap.rod("nickel", p, q, .013)
        tap.oval("nickel", q, (.013,)*3)
    tap.disc("steel", 1.26, 1.224, 1.102, .064, .017)
    tap.disc("iron", 1.26, 1.224, 1.098, .005, .014)


def refrigeration(a):
    x = -.82
    fridge = a.part("fridge", (x, 1.10, .94))
    fridge.inside((x, 1.17, 1.19), (.69, .56, 1.18))
    for s in (-1, 1):
        fridge.box("steel", (x+s*.373, 1.17, .95), (.04, .677, 1.86))
        a.box("oak", (x+s*.407, 1.17, 1.174), (.018, .71, 2.348))
    for z in (.05, .565, 1.85):
        fridge.box("chalk", (x, 1.17, z), (.706, .676, .055))
    fridge.box("chalk", (x, 1.485, .95), (.71, .045, 1.86))
    for z in (.81, 1.12, 1.43, 1.66):
        fridge.box("chalk", (x, 1.17, z), (.70, .554, .012))
        fridge.box("steel", (x, .888, z), (.70, .01, .018))
    freezer = fridge.part("freezer", (x, 1.16, .306), (0, -1, 0), .455, True)
    freezer.box("steel", (x, .794, .312), (.782, .067, .488))
    freezer.box("chalk", (x, 1.103, .104), (.67, .54, .02))
    for s in (-1, 1):
        freezer.box("chalk", (x+s*.326, 1.103, .265), (.018, .54, .302))
    freezer.handle(x, .76, .498, .58, finish="nickel")
    door = fridge.part("fridge_door", (-1.211, .756, 1.23), (0, 0, -1), 1.65)
    door.box("steel", (x, .794, 1.225), (.782, .067, 1.315))
    door.box("iron", (x, .829, 1.225), (.756, .003, 1.296))
    door.handle(-.497, .76, 1.113, .752, True, "nickel", .048)
    door.box("smoke", (-.56, .759, 1.656), (.153, .005, .041))
    for i in range(5):
        door.box("light" if i == 2 else "steel", (-.612+i*.026, .756, 1.656), (.012, .002, .003))
    a.box("iron", (x, 1.176, .034), (.774, .666, .066))
    for i in range(6):
        a.box("iron", (x, .821, 1.899+i*.011), (.792, .042, .004))
    a.box("oak", (x, 1.17, 1.972), (.79, .69, .018))
    doors(a, x, .79, 1.982, 2.348, .781, ("loft_l", "loft_r"), "oak")


def cooking(a):
    oven(a)
    _range_units(a)
    microwave(a)


def oven(a):
    x = -1.597
    stove = a.part("stove", (x, 1.16, .46))
    stove.inside((x, 1.15, .454), (.51, .48, .405))
    stove.box("iron", (x, 1.19, .107), (.64, .624, .214))
    stove.box("iron", (x, 1.45, .46), (.615, .061, .515))
    for s in (-1, 1):
        stove.box("steel", (x+s*.298, 1.183, .45), (.046, .609, .49))
    for z in (.31, .482, .559):
        for y in np.arange(.91, 1.4, .034):
            stove.rod("steel", (x-.275, y, z), (x+.275, y, z), .002)
    hinge = stove.part("stove_door", (x, .799, .192), (1, 0, 0), pi/2)
    hinge.box("iron", (x, .841, .44), (.637, .065, .488))
    hinge.box("smoke", (x, .804, .44), (.627, .009, .479))
    hinge.box("iron", (x, .798, .42), (.512, .004, .319))
    hinge.box("smoke", (x, .795, .42), (.50, .004, .304))
    hinge.handle(x, .799, .635, .56, finish="steel", depth=.045)
    stove.box("iron", (x, 1.137, .781), (.642, .652, .183))
    stove.box("steel", (x, .802, .788), (.64, .025, .138))
    stove.box("smoke", (x, .786, .787), (.132, .008, .069))
    for dx in (-.258, -.151, .151, .258):
        for r, y, mat in ((.041, .784, "iron"), (.035, .756, "nickel"), (.032, .753, "steel")):
            stove.rod(mat, (x+dx, .789, .787), (x+dx, y, .787), r)
        stove.box("iron", (x+dx, .752, .81), (.003, .002, .014))
        for t in np.linspace(-2.3, 2.3, 11):
            stove.box("iron", (x+dx+.05*sin(t), .788, .787+.05*cos(t)), (.003, .003, .003))
    for i, segments in enumerate(("bc", "abged", "abcdef", "abcdfg")):
        cx = x-.037+i*.024+(i >= 2)*.004
        for k, (u, v) in enumerate(((0, 1), (1, .5), (1, -.5), (0, -1), (-1, -.5), (-1, .5), (0, 0))):
            if "abcdefg"[k] in segments:
                stove.box("light", (cx+u*.007, .781, .787+v*.016),
                          (.002 if u else .013, .002, .014 if u else .002))
    stove.box("smoke", (x, 1.151, .886), (.655, .682, .028))
    for dx, dy, r in ((-.151, -.157, .107), (.151, -.157, .074), (-.151, .153, .068), (.151, .153, .092)):
        for mat, z, radius in (("steel", .9, r), ("iron", .902, r-.002)):
            stove.disc(mat, x+dx, 1.15+dy, z, .002, radius)


def _range_units(a):
    x = -1.597
    a.box("steel", (x, 1.321, 2.19), (.273, .394, 1.02))
    a.box("steel", (x, 1.223, 1.698), (.793, .567, .061))
    a.box("iron", (x, .936, 1.699), (.787, .009, .037))
    for i in range(5):
        a.box("steel", (x+.194+i*.032, .93, 1.7), (.018, .006, .012))
    for s in (-1, 1):
        a.disc("light", x+s*.275, 1.05, 1.662, .006, .036)
    for x0, w in ((-2.327, .786), (-1.255, .025)):
        a.box("paint", (x0, 1.177, .486), (w, .632, .75))
        a.box("stone", (x0, 1.154, .884), (w, .702, .032))
        a.box("iron", (x0, 1.19, .055), (w, .565, .11))
    for i in range(3):
        a.box("paint", (-2.327, .848, .236+i*.251), (.78, .02, .246))
        a.handle(-2.327, .838, .252+i*.251)


def microwave(a):
    micro = a.part("microwave", (.76, 1.265, 1.64))
    micro.inside((.69, 1.308, 1.65), (.46, .34, .263))
    for z in (1.476, 1.826):
        micro.box("oak", (.76, 1.304, z), (.72, .452, .036))
    for s in (-1, 1):
        micro.box("iron", (.76+s*.321, 1.309, 1.65), (.05, .404, .313))
    micro.box("iron", (.76, 1.495, 1.65), (.61, .026, .313))
    micro.box("steel", (1.033, 1.084, 1.65), (.137, .047, .312))
    micro.box("smoke", (1.033, 1.058, 1.742), (.102, .009, .05))
    micro.rod("nickel", (1.033, 1.06, 1.59), (1.033, 1.032, 1.59), .032)
    md = micro.part("microwave_door", (.419, 1.06, 1.65), (0, 0, -1), 1.64)
    md.box("iron", (.689, 1.083, 1.65), (.54, .043, .31))
    md.box("smoke", (.687, 1.059, 1.65), (.443, .007, .21))
    md.handle(.93, 1.06, 1.65, .238, True, "steel")


def _island(a, table, floor):
    """Skin the existing four supports within the countertop footprint."""
    x, y, z = table.pos
    # Assembly coordinates are relative to the finished floor. The fixed
    # robot bases use world zero whereas TIAGo's floor is at world zero.
    top = z-table.size[2]-floor
    bottom = .048
    h = top-bottom

    def panel(key, dx, dy, height, width, depth, thickness):
        a.box(key, (x+dx, y+dy, height), (width, depth, thickness),
              contype=0, conaffinity=0, mass=0)

    panel("iron", 0, 0, .024, .412, .676, .048)
    panel("paint", 0, 0, bottom+h/2, .432, .678, h)
    for side in (-1, 1):
        panel("lip", side*.217, 0, bottom+h/2, .006, .596, h-.076)
    for level in (.25, .75):
        center = bottom+h*level
        panel("lip", 0, -.345, center, .424, .012, h/2-.005)
        panel("paint", 0, -.352, center, .362, .004, h/2-.065)
        panel("brass", 0, -.357, center+.035, .134, .006, .011)


def build(spec, floor):
    texture(spec, "oak", root()/"textures/wood/wood_grain_1.png", [1.4, 1.4])
    spec.geom("floor").rgba = [0]*4
    spec.geom("floor").size = [4, 4, .1]
    spec.geom("table").material = "oak"
    spec.geom("table").rgba = [1]*4
    assembly = fixtures(spec, floor)
    _island(assembly, spec.geom("table"), floor)
    for i, color in enumerate(((.72, .395, .115), (.36, .076, .048))):
        if spec.body(f"block{i}") is not None:
            spec.body(f"block{i}").geoms[0].rgba = [*color, 1.]
    from ._robot_finish import detail
    detail(spec)


def fixtures(spec, floor):
    """Populate an MjSpec that already has its collision plane at floor."""
    # Changing yard bounds must not pull the near clip through the wrist.
    spec.stat.extent = 12.46525446
    a = Assembly(spec, spec.worldbody, (0, 0, -floor), count())
    shell(a)
    cabinets(a)
    plumbing(a)
    cooking(a)
    refrigeration(a)
    dressing(a)
    spec.worldbody.add_camera(name="kitchen", pos=[1.26, -3.04, floor+2.06],
                              xyaxes=[1, .30, 0, -.30*.34, .34, 1.09], fovy=44)
    return a


def plant(a, x, y, z, scale, seed):
    for mat, h, height, r in (("clay", 0, .025, .101), ("clay", .025, .134, .083),
                               ("clay", .139, .032, .094), ("board", .17, .004, .081)):
        a.disc(mat, x, y, z+h*scale, height*scale, r*scale)
    from ._garden import foliage
    species = {12: "vine", 20: "strap", 16: "basil"}[seed]
    foliage(a, (x, y, z+.174*scale), scale, species, seed)


def dressing(a):
    from ._cloth import drape
    from ._garden import exterior
    from ._pantry import breakfast
    drape(a)
    breakfast(a)
    exterior(a)
    for x, w, h, y, mat in ((-.155, .274, .336, 1.445, "oak"),
                              (-.084, .202, .283, 1.348, "board"),
                              (-2.533, .25, .395, 1.424, "board")):
        a.box(mat, (x, y, .9+h/2), (w, .027, h), quat=[cos(.075), -sin(.075), 0, 0])
        a.box(mat, (x, y+.083*h, .9+h+.036), (.052, .026, .086))
        a.rod("iron", (x, y+.083*h-.016, .9+h+.056), (x, y+.083*h-.012, .9+h+.056), .009)
    for x, y, z, h, r, mat in ((2.032, 1.35, 1.498, .127, .057, "chalk"),
                                (2.172, 1.39, 1.498, .175, .064, "clay"),
                                (2.319, 1.325, 1.498, .099, .049, "chalk"),
                                (-2.568, 1.195, .9, .148, .062, "chalk"),
                                (.196, 1.35, .9, .113, .051, "iron")):
        a.disc(mat, x, y, z, h, r)
        a.disc("board", x, y, z+h, .014, r+.002)
        a.disc("brass", x, y, z+h+.014, .01, .011)
        angle = .52*sin(37*x)
        def label(offset, height, dims):
            a.box("linen" if height == 0 else "iron",
                  (x+sin(angle)*offset, y-cos(angle)*offset, z+h*.57+height),
                  dims, quat=(cos(angle/2), 0, 0, sin(angle/2)))
        label(r, 0, (.049, .002, .029))
        for j in range(3):
            label(r+.0014, j*.004-.0045, (.035-.007*j, .001, .0013))
    for i in range(6):
        a.disc("chalk", 2.044+.005*sin(i*5), 1.38+.004*cos(i*2), 1.902+i*.016, .015, .095)
        a.disc("board", 2.044+.005*sin(i*5), 1.38+.004*cos(i*2), 1.902+i*.016, .002, .089)
    plant(a, 2.229, 1.223, .90, .84, 12)
    plant(a, 2.761, -.972, .80, .96, 20)
    plant(a, 2.754, .372, .80, .71, 16)
    a.disc("chalk", -2.119, 1.326, .9, .165, .067)
    for i in range(6):
        x, y = cos(2.4*i), sin(2.4*i)
        end = np.array([-2.119+.091*x, 1.326+.091*y, 1.197+.021*(i % 3)])
        a.rod("board", (-2.119, 1.326, .942), end, .008)
        a.oval("oak" if i < 4 else "iron", end, (.026, .01, .046), (1, -.13*y, .13*x, 0))
    # Olive oil with a pourer and an enamel casserole on the induction hob.
    for x, y, h in ((-2.324, 1.343, .195), (-2.422, 1.24, .154)):
        a.disc("paint", x, y, .9, h, .041)
        a.oval("paint", (x, y, .9+h), (.041, .041, .032))
        a.disc("paint", x, y, .9+h, .082, .014)
        a.disc("brass", x, y, .982+h, .024, .016)
        a.disc("linen", x, y, .948, .079, .0414)
    x, y = -1.748, 1.307
    a.disc("clay", x, y, .904, .109, .115)
    a.disc("iron", x, y, 1.013, .005, .117)
    a.oval("clay", (x, y, 1.018), (.117, .117, .024))
    a.disc("iron", x, y, 1.04, .026, .024)
    for s in (-1, 1):
        a.box("clay", (x+.126*s, y, .995), (.055, .081, .014))
