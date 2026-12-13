from math import cos, pi, sin, sqrt

from mujoco import mjtGeom

from embodiedosworld.scenes.furniture import model, planter, proxy
from embodiedosworld.blocks import Block

from embodiedosworld.blocks._detail import scan, pipe, specimen, texture, trim

class Building(Block):
    """Stories with rooms, an elevator, stairs and an entrance. The entrance is at the front."""
    floors = [["lobby"], ["office", "meeting"], ["studio", "lab"]]  # room names of every story, left to right
    width = 14.
    depth = 11.
    story = 3.4
    entrance = "automatic_door"  # or "sliding_door", "open"
    rise = 0.   # height of the ground floor above the street, with steps and a ramp in front
    elevator = True
    elevator_start = 1  # story where the elevator waits
    low_panel = False   # more buttons in the elevator, 1 m above the floor
    closed = []         # rooms with a door to open by its handle, instead of one that stands open
    stairs = True
    facade = "brick"
    floor = "terrazzo"
    furnished = True  # False leaves large rooms empty
    front = True  # False leaves the front wall out, to look inside

    CORE = 2.35  # depth of the strip at the back with the elevator and the stairs
    HALL = 2.4   # depth of the hall in front of it

    @property
    def size(self):
        wide, deep = self.width+.74, self.depth+2.25
        if self.rise:
            deep = max(deep, self.depth+2.+.32*-int(-self.rise//.17))
            wide = max(wide, self.width/2+4.7+12*self.rise)
        roof = 2.51 if self.stairs else 1.66
        # MuJoCo bounds scanned foliage with oriented boxes extending below the pots.
        return wide, deep, self.rise+len(self.floors)*self.story+roof+.43

    def _edges(self, names):
        inner = self.width-.4
        return [-inner/2+i*inner/len(names) for i in range(len(names)+1)]

    def places(self):
        out = {}
        back = self.depth/2-.2-self.CORE
        for n, names in enumerate(self.floors):
            z, edges = self.rise+n*self.story, self._edges(names)
            out[f"hall_{n+1}"] = (0, back-self.HALL/2, z, self.width-.6, self.HALL)
            y0, y1 = -self.depth/2+.2, back-self.HALL
            for name, x0, x1 in zip(names, edges, edges[1:]):
                out[name] = ((x0+x1)/2, (y0+y1)/2, z, x1-x0-.2, y1-y0-.1)
        return out

    def build(self, a):
        for name, path, tile, tint in (
            ("floorboards", "wood_floor_deck", 2.4, (.60, .85, 1.)),
            ("brick", "red_brick_03", 1.12, (1., .91, .83)),
            ("basalt", "granite_tile", 1.65, (.74, .77, .78)),
            ("cast", "concrete_wall_008", 2.5, (1., .99, .94)),
            ("pavers", "large_floor_tiles_02", 2.2, (1., .95, .87)),
            ("terrazzo", "terrazzo_tiles", 2.35, (.71, .93, 1.)),
        ):
            texture(a, self.files, name, path, tile, tint)
        a.finish("bronze", (.16, .103, .058), .34, .64)
        a.finish("alloy", (.065, .077, .077), .32, .55)
        a.finish("fins", (.105, .115, .111), .37, .47)
        a.finish("blind", (.62, .56, .44), .89)
        a = a.turned((0, 0, self.rise), 0)
        w, d, top = self.width/2, self.depth/2, len(self.floors)*self.story
        back = d-.2-self.CORE  # front of the core
        shaft = (-w+.25, -w+2.35)
        well = (w-4.15, w-.2)
        if self.rise:
            a.box("basalt", (0, 0, -self.rise/2), (2*w, 2*d, self.rise))
        a.box(self.floor, (0, 0, -.009), (2*w-.1, 2*d-.1, .022))
        for n in range(1, len(self.floors)+1):
            holes = []
            if n < len(self.floors):
                holes += [(shaft, (back+.2, d-.2))]*self.elevator+[(well, (back, d-.2))]*self.stairs
            z = n*self.story
            a.wall("concrete", (-w+.2, w-.2), (-d+.2, d-.2), (z-.25, z-.03), holes)
            a.wall("ceiling", (-w+.2, w-.2), (-d+.2, d-.2), (z-.28, z-.25), holes)
            if n < len(self.floors):
                a.wall("floorboards", (-w+.2, w-.2), (-d+.2, d-.2), (z-.03, z), holes)
        self._shell(a, w, d, top)
        for n, names in enumerate(self.floors):
            self._rooms(a, names, n*self.story, back)
        if self.elevator:
            a.block("elevator", ((shaft[0]+shaft[1])/2, d-.2-1.10), name="elevator",
                    floors=len(self.floors), story=self.story, start=self.elevator_start,
                    low_panel=self.low_panel)
        if self.stairs:
            for n in range(len(self.floors)-1):
                self._flights(a, well, back, d-.2, n*self.story)
        if self.front:
            self._entrance(a.turned((0, -d, 0), 0), w)
        elif self.rise:
            self._approach(a.turned((0, -d, 0), 0))

    def _masonry(self, a, x, y, z, width, depth, height):
        # The box UVs run horizontally on the local X face.
        a.box(self.facade, (x, y, z), (depth, width, height), quat=(sqrt(.5), 0, 0, sqrt(.5)))

    def _shell(self, a, w, d, top):
        face = a.turned((0, -d, 0), 0)
        if self.front:
            count = max(1, round((w-2.)/2.5))
            pitch = (w-2.)/count
            bays = [(2.+pitch*i, 2.+pitch*(i+1)-.52) for i in range(count)]
            openings = [(-r, -l) for l, r in reversed(bays)] + [(-1.6, 1.6)] + bays
            self._elevation(face, w+.22, openings, top, True)
        for side in (-1, 1):
            wall = a.turned((side*w, 0, 0), side*90)
            count = max(1, round((2*d-self.CORE)/2.8))
            pitch = (2*d-self.CORE-.2)/count
            bays = [(-d+.72+pitch*i, -d+.18+pitch*(i+1)) for i in range(count)]
            if side < 0:
                bays = [(-r, -l) for l, r in reversed(bays)]
            self._elevation(wall, d-.20, bays, top)
            self._services(wall, side*(d-1.28), top)
        rear = a.turned((0, d, 0), 180)
        self._masonry(rear, 0, 0, top/2+.24, 2*w+.44, .4, top+.48)
        self._coping(rear, 2*w+.44, top)
        self._roof(a, w, d, top)

    def _coping(self, a, length, top):
        trim(a, "cast", (0, -.04, top+.50), (length, .49, .105))
        trim(a, "iron", (0, -.04, top+.58), (length, .46, .06))

    def _elevation(self, a, half, bays, top, street=False):
        base = .14
        if not street:
            a.box("basalt", (0, -.015, (base-self.rise)/2), (2*half, .43, base+self.rise))
        left = -half
        for i, (x0, x1) in enumerate(bays+[(half, half)]):
            width, x = x0-left, (left+x0)/2
            if street:
                a.box("basalt", (x, -.015, (base-self.rise)/2), (width, .43, base+self.rise))
            self._masonry(a, x, -.01, (top+base)/2, width, .42, top-base)
            left = x1
            if x0 == half:
                break
            door = street and x0 < 0 < x1
            x, width = (x0+x1)/2, x1-x0
            if street and not door:
                a.box("basalt", (x, .04, (base-self.rise)/2), (width, .32, base+self.rise))
            for n in range(len(self.floors)):
                z = n*self.story
                low = z+(.55 if n else base)
                high = z+self.story-.40
                if door and n == 0:
                    if high > 2.58:
                        a.box("alloy", (x, .06, (high+2.58)/2), (width, .28, high-2.58))
                else:
                    self._window(a, x, width, low, high, i+3*n+int(street), door)
                end = z+self.story+(.55 if n+1 < len(self.floors) else 0.)
                a.box("alloy", (x, .065, (end+high)/2), (width, .27, end-high))
                trim(a, "iron", (x, -.083, high+.035), (width, .06, .07))
                if end-high > .5:
                    ribs = round(width/.115)
                    for j in range(ribs):
                        trim(a, "fins", (x0+width*(j+.5)/ribs, -.086, (end+high)/2),
                             (.034, .048, end-high-.13))
        self._masonry(a, 0, -.01, top+.24, 2*half, .42, .48)
        trim(a, "iron", (0, -.22, top+.015), (2*half, .055, .043))
        self._coping(a, 2*half, top)

    def _window(self, a, x, width, low, high, index, center):
        mid, height = (high+low)/2, high-low
        a.box("pane", (x, .099, mid), (width, .014, height))
        for side in (-1, 1):
            trim(a, self.facade, (x+side*(width/2-.003), -.116, mid), (.007, .207, height))
            trim(a, "iron", (x+side*(width/2-.04), .075, mid), (.08, .17, height))
        for z in (low+.045, high-.045, high-.56):
            trim(a, "iron", (x, .064, z), (width, .16, .075))
        for shift in ((-.25, 0., .25) if center else (0,)):
            trim(a, "iron", (x+width*shift, .045, mid), (.066, .19, height))
            trim(a, "bronze", (x+width*shift, -.06, mid), (.042, .026, height))
        trim(a, "cast", (x, -.046, low), (width+.06, .48, .087))
        trim(a, "alloy", (x, -.064, low+.06), (width, .43, .035))
        drop = (.13, .47, .12, .76, .29, .16, .11, .56)[index % 8]
        if low > 1:
            trim(a, "blind", (x, .185, high-drop/2), (width-.14, .018, drop))
            trim(a, "alloy", (x, .183, high-drop), (width-.14, .034, .023))

    def _services(self, a, x, top):
        pipe(a, "alloy", (x, -.30, .08-self.rise), (x, -.30, top+.35), .058)
        for n in range(len(self.floors)):
            z = n*self.story
            for h in (.46, 2.8):
                trim(a, "iron", (x, -.276, z+h), (.135, .17, .05))
            trim(a, "iron", (x-.59, -.231, z+2.47), (.68, .036, .48))
            for j in range(8):
                trim(a, "fins", (x-.59, -.26, z+2.28+j*.054), (.63, .05, .027))

    def _roof(self, a, w, d, z):
        a.box("basalt", (0, 0, z-.012), (2*w-.4, 2*d-.4, .036))
        if self.stairs:
            x, y = w-2.35, d-1.65
            a.box("alloy", (x, y, z+1.22), (3.8, 2.65, 2.44))
            trim(a, "iron", (x, y, z+2.46), (3.96, 2.8, .10))
            trim(a, "fins", (x, y-1.35, z+1.07), (1., .06, 2.14))
            trim(a, "steel", (x+.36, y-1.405, z+1.04), (.20, .06, .03))
            trim(a, "iron", (x, y-1.415, z+2.26), (1.39, .27, .07))
            trim(a, "iron", (x-1.908, y, z+1.90), (.036, 2.26, .68))
            for i in range(12):
                trim(a, "fins", (x-1.9, y, z+1.63+i*.05), (.085, 2.15, .03))
        for x in (-w+1.85, -w+4.12):
            a.box("grout", (x, .65, z+.83), (1.75, 2.6, 1.48))
            for i in range(14):
                trim(a, "alloy", (x, -.67, z+.32+i*.079), (1.57, .06, .052))
            for side in (-1, 1):
                a.box("iron", (x+.65*side, .65, z+.064), (.14, 2.69, .125))
                trim(a, "fins", (x+.884*side, .65, z+.83), (.026, 2.34, .92))
            for y in (0., 1.27):
                pipe(a, "iron", (x, y, z+1.57), (x, y, z+1.63), .53)
                pipe(a, "grout", (x, y, z+1.63), (x, y, z+1.66), .10)
                for j in range(-5, 6):
                    u = j*.086
                    trim(a, "steel", (x+u, y, z+1.644), (.014, 2*sqrt(.51**2-u*u), .014))
        for dx in (0., .22):
            pipe(a, "steel", (-w+1.8, 2.1+dx, z+.16), (0, 2.1+dx, z+.16), .06)
            pipe(a, "steel", (0, 2.1+dx, z+.16), (0, d-.36, z+.16), .06)
            for x in (-w+1.8, -w+4.12):
                pipe(a, "steel", (x+dx, 1.91, z+.16), (x+dx, 2.1+dx, z+.16), .06)
        for x in (-w+2.72, -w+4.84, 0):
            trim(a, "cast", (x, 2.2, z+.056), (.17, .57, .114))

    def _rooms(self, a, names, z, back):
        """Walls with doorways between the rooms and toward the hall, and lamps."""
        front, y = -self.depth/2+.2, back-self.HALL
        high, edges = z+self.story-.28, self._edges(names)
        for name, x0, x1 in zip(names, edges, edges[1:]):
            if len(names) > 1:
                mid = (x0+x1)/2
                a.wall("lime", (x0, x1), (y-.06, y+.06), (z, high), [((mid-.65, mid+.65), (z, z+2.2))])
                for side in (-1, 1):
                    a.box("oak", (mid+side*.62, y, z+1.1), (.06, .16, 2.2))
                a.box("oak", (mid, y, z+2.2), (1.30, .16, .05))
                if x1 < edges[-1]:
                    start = front+1.8 if not z and abs(x1) < 1.6 else front
                    a.box("lime", (x1, (start+y)/2, (z+high)/2), (.12, y-start, high-z))
                if name in self.closed:
                    a.block("hinged_door", (mid, y, z), turn=180, name=f"{name}_door", frame=False)
                elif x1-x0 > 4:
                    a.box("oak", (mid+1.25, y-.108, z+1.09), (1.16, .062, 2.18))
                    trim(a, "iron", (mid+1.42, y-.17, z+1.05), (.17, .048, .04))
                if x1-x0 > 4:
                    for side in (-1, 1):
                        trim(a, "board", (mid+side*((x1-x0)/4+.33), y-.068, z+.059),
                             ((x1-x0)/2-.67, .025, .118))
            if len(names) > 1 or z:
                for v in (.26, .72):
                    self._lamp(a, (x0+x1)/2, front+v*(y-front), high)
                if self.furnished and z and x1-x0 >= 6.3 and y-front > 5.4:
                    room = a.turned(((x0+x1)/2, front, z), 0)
                    partition = 1 if x1 < edges[-1] else -1 if x0 > edges[0] else 0
                    self._office(room, (x1-x0)/2, y-front, high-z, partition, name == "meeting")
            elif self.width < 12.8 or self.depth < 10:
                self._lamp(a, 0, (front+y)/2, high)
        for x in (-.3, .3):
            self._lamp(a, x*self.width, y+self.HALL/2, high)

        if self.width >= 12.8 and self.depth >= 10:
            floor = a.turned((0, y, z), 0)
            if self.furnished and len(names) == 1 and not z:
                self._lobby(floor, high-z)
            self._core(floor, high-z)

    def _office(self, a, half, length, height, partition, meeting):
        planter(a, -half+.60, .63, 0, 1.39, 1)
        planter(a, half-.58, .64, 0, 1.05, 2)
        for side in (-1, 1):
            x = side*(half-.57)
            self._lamp(a, x, 2.80, height, along=True)
        if meeting:
            model(a, "dining_table", (0, 2.46, 0), .91)
            proxy(a, (0, 2.46, .40), (2.06, 1.24, .8))
            for x in (-.63, 0., .63):
                self._seat(a, "dining_chair_02", x, 3.40, 0)
                self._seat(a, "dining_chair_02", x, 1.51, pi)
            model(a, "potted_plant_02", (0., 2.46, .80), .41)
            trim(a, "iron", (-half+.09, 2.52, 1.58), (.09, 2.02, 1.19))
            tv = a.turned((-half+.142, 2.52, 1.58), 90)
            tv.picture(self.files["slide.jpg"], (0, 0, 0), 1.96, 1.13, glow=True)
        else:
            if partition:
                side = partition
                art = a.turned((side*(half-.08), 2.42, 0), -side*90)
                self._print(art, 0, 0, 1.78)
                trim(art, "board", (side*(2.42-length/2), -.013, .05), (length-.10, .035, .1))
            for side in (-1, 1):
                x = side*(half-1.18)
                self._countertop(a, x, 1.33)
                self._seat(a, "dining_chair_02", x, 2.1, .11*side)
                model(a, "potted_plant_02", (x+side*.62, 1.26, .765), .36)
                if side < 0:
                    self._countertop(a, x, 3.55)
                    self._seat(a, "dining_chair_02", x+.06, 4.34, -.22)
                else:
                    self._seat(a, "modern_arm_chair_01", x, 3.76, -.75)
                    planter(a, x+.56, 4.58, 0., 1.16, 2)
        cabinet = a.turned((-half+1.12, length-.36, 0), 0)
        cabinet.box("board", (0, 0, .42), (1.73, .49, .84))
        cabinet.box("stone", (0, 0, .858), (1.77, .52, .04))
        for x in (-.63, -.21, .21, .63):
            trim(cabinet, "oak", (x, -.26, .445), (.41, .032, .74))
            trim(cabinet, "iron", (x, -.286, .725), (.17, .027, .019))
        model(cabinet, "potted_plant_02", (-.42, 0., .879), .63)
        self._whiteboard(cabinet)
        if meeting:
            self._shelves(a.turned((half-.38, 3.46, 0), -90))
        elif partition:
            self._plant(a, -half+.48, 2.64, 2, 145)

    def _countertop(self, a, x, y):
        a.box("oak", (x, y, .739), (1.72, .79, .052))
        for side in (-1, 1):
            a.box("alloy", (x+side*.73, y, .36), (.056, .69, .72))
        trim(a, "iron", (x, y-.27, .575), (1.44, .039, .24))
        self._monitor(a, x, y-.16, .765)
        scan(a, self.files, "desk_lamp_arm_01", (x-.63, y+.02, .84), .8, -59)
        scan(a, self.files, "potted_plant_04", (x+.37, y-.19, .765))
        for i, cover in enumerate(("paint", "linen", "clay")):
            trim(a, cover, (x+.54, y+.17+.02*i, .776+.024*i), (.27, .17, .023))
        trim(a, "rubber", (x-.34, y+.11, .775), (.21, .24, .014))
        trim(a, "iron", (x-.35, y+.13, .797), (.065, .091, .036))

    def _lamp(self, a, x, y, z, along=False):
        if along:
            a, x, y = a.turned((x, y, 0), 90), 0, 0
        trim(a, "iron", (x, y, z-.023), (2.46, .137, .05))
        trim(a, "lit_white", (x, y, z-.05), (2.38, .09, .012))

    def _pendant(self, a, x, y, h, ceiling):
        pipe(a, "iron", (x, y, h), (x, y, ceiling), .009)
        pipe(a, "bronze", (x, y, h+.11), (x, y, h+.24), .044)
        a.solid("lit_white", mjtGeom.mjGEOM_ELLIPSOID, [.146]*3, pos=[x, y, h],
                contype=0, conaffinity=0)

    def _core(self, a, height):
        x = -self.width/2+3.76
        a.box("lime", (x, self.HALL+.08, height/2), (2.82, .16, height))
        for j in range(6):
            trim(a, "oak", (x-1.17+.47*j, self.HALL-.012, height/2), (.46, .032, height))
        trim(a, "iron", (x, self.HALL-.04, .06), (2.82, .038, .12))
        rear = self.HALL+self.CORE
        trim(a, "lime", (0, rear-.012, height/2), (3.62, .035, height))
        trim(a, "bronze", (0, rear-.048, 1.13), (1.27, .072, 2.26))
        trim(a, "oak", (0, rear-.09, 1.104), (1.18, .026, 2.208))
        trim(a, "iron", (.43, rear-.118, 1.), (.06, .03, .25))
        trim(a, "brass", (.37, rear-.153, 1.), (.15, .035, .026))
        self._lamp(a, 0, rear-.89, height)
        for x in (-.89, .89):
            trim(a, "bronze", (x, rear-.07, 1.66), (.11, .11, .48))
            trim(a, "lit_white", (x, rear-.137, 1.66), (.064, .03, .38))
        if self.elevator:
            x = -self.width/2+1.30
            trim(a, "alloy", (x, self.HALL+.18, 2.58), (2.1, .065, .09))
            trim(a, "lit_white", (x, self.HALL+.145, 2.58), (1.82, .018, .043))

    def _lobby(self, a, height):
        desk = a.turned((-3.30, 0, 0), 0)
        desk.box("board", (0, 0, height/2), (3.46, .15, height))
        for i in range(44):
            trim(desk, "oak", (-1.677+i*.078, -.103, height/2), (.047, .068, height))
        trim(desk, "light", (0, -.165, height-.12), (3.40, .04, .06))
        trim(desk, "bronze", (0, -.119, .07), (3.46, .07, .14))
        self._clock(desk)
        desk.box("basalt", (0, -1.67, .49), (2.94, .77, .98))
        trim(desk, "light", (0, -2.065, .10), (2.86, .022, .024))
        trim(desk, "cast", (0, -2.07, .55), (3.04, .10, .84))
        desk.box("stone", (0, -1.72, 1.), (3.09, .95, .066))
        trim(desk, "bronze", (.95, -2.133, .556), (.67, .027, .87))
        for x in (-.96, 0., .96):
            self._pendant(desk, x, -1.73, 2.29, height)
        self._monitor(desk, -.26, -1.76, 1.033)
        model(desk, "potted_plant_02", (1., -1.76, 1.033), .48)
        self._seat(desk, "dining_chair_02", -.33, -.68, 0)
        planter(a, -5.72, -.71, 0, 1.43, 1)
        planter(a, -1.98, -.57, 0, 1.03, 2)
        self._amenities(a, height)
        self._lounge(a.turned((3.89, -2.09, 0), 0), height)
        for side in (-1, 1):
            self._lamp(a, side*3.84, -4.53, height)
            self._lamp(a, side*5.97, -2.30, height, along=True)
            for j in range(21):
                trim(a, "oak", (side*3.65, -3.55+j*.18, height-.065), (3.74, .055, .145))
        self._lamp(a, 0, -1.88, height)
        self._lamp(a, 0, -4.15, height)

    def _clock(self, a):
        for finish, y, r in (("bronze", -.178, .32), ("chalk", -.196, .296)):
            pipe(a, finish, (0, y, 1.94), (0, -.138, 1.94), r)
        for j in range(12):
            t = j*pi/6
            pipe(a, "iron", (.234*sin(t), -.203, 1.94+.234*cos(t)),
                 (.27*sin(t), -.203, 1.94+.27*cos(t)), .008)
        for x, z in ((-.145, .116), (.215, .131)):
            pipe(a, "iron", (0, -.212, 1.94), (x, -.212, 1.94+z), .011)

    def _seat(self, a, asset, x, y, yaw):
        model(a, asset, (x, y, 0), yaw=yaw)
        w, d = {"dining_chair_02": (.43, .48), "sofa_02": (1.78, .78),
                "modern_arm_chair_01": (.78, .82)}[asset]
        proxy(a, (x, y, .355), (w, d, .71))

    def _print(self, a, x, y, z):
        trim(a, "bronze", (x, y, z), (1.94, .07, 1.30))
        trim(a, "linen", (x, y-.037, z), (1.88, .012, 1.24))
        pipe(a, "clay", (x+.37, y-.051, z+.12), (x+.37, y-.044, z+.12), .35)
        pipe(a, "teal", (x-.28, y-.052, z-.15), (x-.28, y-.044, z-.15), .36)
        trim(a, "bronze", (x-.27, y-.058, z+.18), (.92, .005, .053))
        trim(a, "paint", (x+.37, y-.059, z-.16), (.73, .005, .047))

    def _lounge(self, a, height):
        a.box("paint", (0, 2.09, height/2), (3.9, .16, height))
        trim(a, "bronze", (0, 1.99, .065), (3.9, .05, .13))
        self._print(a, 0, 1.99, 1.79)
        trim(a, "light", (0, 1.90, height-.11), (3.75, .04, .06))
        trim(a, "rug", (0, 0, .008), (3.56, 3.29, .013))
        self._seat(a, "sofa_02", 0, 1.12, 0)
        for side in (-1, 1):
            self._seat(a, "modern_arm_chair_01", side*1.03, -1., pi-.52*side)
        model(a, "modern_coffee_table_01", (0, .08, 0), 1., pi/2)
        proxy(a, (0, .08, .20), (1.19, .59, .39))
        model(a, "potted_plant_02", (.33, .08, .39), .32)
        for j, finish in enumerate(("board", "chalk", "paint")):
            trim(a, finish, (-.24, .04+j*.01, .409+.028*j), (.32, .225, .028))
        planter(a, 1.83, 1.11, 0., 1.58, 1)
        for x in (-.53, .53):
            self._pendant(a, x, .1, 2.08+x*.36, height)

    def _monitor(self, a, x, y, z):
        trim(a, "alloy", (x, y, z+.016), (.31, .20, .032))
        trim(a, "alloy", (x, y, z+.167), (.065, .06, .30))
        trim(a, "iron", (x, y, z+.328), (.64, .048, .37))
        a.turned((x, y+.03, z+.328), 180).picture(self.files["screen.jpg"], (0, 0, 0), .607, .337, glow=True)
        trim(a, "lit_green", (x+.275, y+.026, z+.147), (.011, .004, .005))
        trim(a, "iron", (x, y+.24, z+.013), (.43, .15, .026))

    def _flights(self, a, well, y0, y1, z):
        """Two flights with a landing in between."""
        (x0, x1), half, wide = well, self.story/2, (y1-y0)/2-.06
        run = x1-x0-1.15
        for turn, y, start, low in ((-90, y0+wide/2, x0+run/2, 0.), (90, y1-wide/2, x0+run/2, half)):
            a.block("stairs", (start, y, z+low), turn=turn, name=f"stairs_{round(10*(z+low))}",
                    rise=half, width=wide-.06, going=run/10, riser=half/10+1e-8, rails=True)
        a.box("concrete", (x1-.575, (y0+y1)/2, z+half-.08), (1.15, y1-y0, .16))
        for j in range(5):
            x = x0+(x1-x0)*j/4
            pipe(a, "alloy", (x, y0-.04, z+self.story), (x, y0-.04, z+self.story+1.), .02)
        pipe(a, "oak", (x0, y0-.04, z+self.story+1.), (x1, y0-.04, z+self.story+1.), .035)

    def _slider(self, a):
        # A wide manual leaf keeps a full chair-width passage in the 3.2 m bay.
        for x in (-1.565, 0., 1.565):
            a.box("iron", (x, .15, 1.15), (.07, .08, 2.30))
        a.box("pane", (.79, .15, 1.15), (1.51, .014, 2.30))
        a.box("alloy", (0, .1, 2.44), (3.2, .20, .28))
        leaf = a.part("entrance:door", (-.79, .04, 0), axis=(1, 0, 0), limit=1.47, slide=True)
        for x in (-1.51, -.05):
            leaf.box("iron", (x, .04, 1.14), (.052, .04, 2.26))
        for z in (.06, 2.24):
            leaf.box("iron", (-.78, .04, z), (1.46, .04, .076))
        leaf.box("pane", (-.78, .04, 1.15), (1.43, .012, 2.12))
        leaf.handle(-1.42, .02, 1.05, .42, vertical=True, finish="nickel", depth=.06)

    def _entrance(self, a, w):
        if self.entrance == "sliding_door":
            self._slider(a)
        elif self.entrance != "open":
            entrance = a.block(self.entrance, (0, .10), name="entrance")
            if self.entrance == "automatic_door":
                # At 0.7 m/s the stock servo lags by more than the 20 mm obstruction threshold.
                for motor in (entrance.left, entrance.right):
                    a.spec.actuator(motor.name).set_to_position(kp=100000, dampratio=1)
        a.box("bronze", (0, -.95, 2.81), (4.55, 1.96, .20))
        trim(a, "iron", (0, -.95, 2.916), (4.59, 1.99, .03))
        trim(a, "alloy", (0, -.95, 2.70), (4.56, 1.97, .04))
        for j in range(16):
            trim(a, "oak", (0, -1.83+j*.11, 2.664), (4.40, .099, .037))
        for x in (-1.54, -.51, .51, 1.54):
            pipe(a, "iron", (x, -1.29, 2.63), (x, -1.29, 2.66), .082)
            pipe(a, "lit_white", (x, -1.29, 2.626), (x, -1.29, 2.63), .061)
        trim(a, "light", (0, -.26, 2.636), (3.12, .043, .018))
        for side in (-1, 1):
            x = side*1.8
            trim(a, "bronze", (side*1.59, -.086, 1.3), (.072, .32, 2.6))
            trim(a, "iron", (x, -.254, 1.94), (.112, .08, .66))
            trim(a, "lit_white", (x, -.303, 1.94), (.056, .024, .56))
            if self.entrance == "automatic_door":
                trim(a, "bronze", (side*1.16, .132, .09), (.76, .044, .15))
        if self.entrance != "open":
            trim(a, "bronze", (0, -.018, 2.297), (3.15, .05, .025))
        trim(a, "iron", (-1.80, -.245, 1.31), (.355, .054, .31))
        for x, z, length, angle in ((-1.87, 1.31, .2, 0), (-1.89, 1.387, .067, .93),
                                    (-1.728, 1.399, .123, pi/2), (-1.727, 1.31, .208, .43)):
            trim(a, "brass", (x, -.283, z), (.026, .022, length),
                 quat=(cos(angle/2), 0, sin(angle/2), 0))
        trim(a, "nickel", (0, .06, .004), (3.16, .23, .009))
        trim(a, "rubber", (0, 1., .005), (2.9, 1.58, .008))
        for j in range(32):
            trim(a, "alloy", (0, .25+.048*j, .010), (2.83, .013, .003))
        if self.rise:
            self._approach(a)
        if w > 4.7:
            self._bed(a, -(w+2.22)/2, -.94, w-2.22, -self.rise)
            if not self.rise:
                self._bed(a, (w+2.22)/2, -.94, w-2.22, 0.)

    def _bed(self, a, x, y, length, z):
        a.box("basalt", (x, y, z+.235), (length, .86, .47))
        trim(a, "bronze", (x, y, z+.475), (length+.02, .88, .044))
        trim(a, "soil", (x, y, z+.497), (length-.09, .79, .023))
        count = int(length/.34)
        for j in range(count):
            scale = (.92, .73, 1.12, .73, .92)[j%5]
            model(a, "potted_plant_02", (x+length*((j+.5)/count-.5), y-.13*(-1)**j, z+.49),
                  scale, j*2.4, leaves=True)
        for side in (-1, 1):
            model(a, "potted_plant_01", (x+side*(length/2-.5), y+.14, z+.49), 1.44, side, leaves=True)

    def _approach(self, a):
        deep = 1.7
        a.box("pavers", (1.2, -deep/2, -self.rise/2), (6.2, deep, self.rise))
        steps = -int(-self.rise//.17)
        a.block("stairs", (0, -deep-steps*.16, -self.rise), name="steps", rise=self.rise,
                width=3., going=.32, rails=False, finish="pavers")
        for j in range(steps):
            trim(a, "iron", (0, -deep-.32*(j+1)+.044, .001-j*self.rise/steps), (3., .034, .003))
        run = 12*self.rise
        a.block("ramp", (4.3+run/2, -.91, -self.rise), turn=90, name="ramp", rise=self.rise,
                width=1.26, rails=False, finish="cast")
        # Recess the supporting plinth under the sloping deck.
        count = max(1, round(run/.10))
        for j in range(count):
            height = self.rise*(1-(j+1)/count)-.026
            if height > 0:
                a.box("basalt", (4.3+run*(j+.5)/count, -.91, -self.rise+height/2),
                      (run/count, 1.24, height))
        for y in (-1.55, -.27):
            start = 1.69 if y < -1 else 4.3
            posts = max(1, round(run/.92))
            for x in ([start, 3.] if start < 4 else [])+[4.3+run*j/posts for j in range(posts+1)]:
                z = -max(0, x-4.3)/12
                pipe(a, "iron", (x, y, z-.04), (x, y, z+.94), .028)
            for h in (.14, .54, .94):
                finish = "bronze" if h == .94 else "iron"
                if start < 4:
                    pipe(a, finish, (start, y, h), (4.3, y, h), .026)
                pipe(a, finish, (4.3, y, h), (4.3+run, y, h-self.rise), .026)

    def _plant(self, a, x, y, j, angle):
        pipe(a, "bronze", (x, y, .01), (x, y, .08), .195)
        a.disc("stone", x, y, .065, .39, .233)
        pipe(a, "soil", (x, y, .452), (x, y, .459), .209)
        specimen(a, self.files, "pachira_aquatica_01", (j, j+4),
                 (2*j-2, 0, 0), (x, y, .45), 1., angle)

    def _whiteboard(self, a):
        trim(a, "alloy", (0, .266, 1.862), (1.75, .046, 1.075))
        a.picture(self.files["whiteboard.jpg"], (0, .232, 1.862), 1.7, 1.024)
        trim(a, "steel", (0, .195, 1.345), (1.7, .105, .025))
        for i in range(3):
            pipe(a, ("paint", "clay", "iron")[i], (.11+.19*i, .181, 1.37), (.26+.19*i, .181, 1.37), .012)

    def _shelves(self, a):
        a.box("board", (0, .137, 1.095), (1.42, .045, 2.19))
        for x in (-.69, .69):
            a.box("oak", (x, 0, 1.1), (.046, .37, 2.2))
        for i in range(6):
            z = .088+.412*i
            a.box("oak", (0, 0, z), (1.38, .36, .042))
            if i == 5:
                break
            for j in range(14):
                x = -.612+j*.063+.338*(i%2)
                h = .21+.026*((i*17+3*j)%6)
                cover = ("iron", "linen", "clay", "teal", "sage", "board", "chalk")[(3*i+j*j+j//3)%7]
                trim(a, cover, (x, -.016, z+.021+h/2), (.061, .26+.014*(j%3), h))
                if j%3:
                    trim(a, "brass", (x, -.148-.007*(j%3), z+.082), (.045, .006, .012))
            if i%2:
                scan(a, self.files, "potted_plant_04", (-.47, -.016, z+.021))

    def _amenities(self, a, height):
        for x, y, j, turn in ((-2.07, -5.14, 3, 65), (2.18, -5.16, 2, 131),
                              (5.93, -4.92, 3, 190), (-5.92, -5.17, 2, 96), (-1., -.32, 3, 35)):
            self._plant(a, x, y, j, turn)
        self._shelves(a.turned((self.width/2-.47, -2.51, 0), -90))
        for x, y in ((-1.7, -3.06), (2.38, -1.04)):
            pipe(a, "bronze", (x, y, 0), (x, y, .044), .213)
            pipe(a, "brass", (x, y, .04), (x, y, 1.77), .021)
            pipe(a, "linen", (x, y, 1.39), (x, y, 1.75), .223)
            pipe(a, "light", (x, y, 1.384), (x, y, 1.39), .211)
            for h in (1.391, 1.749):
                pipe(a, "bronze", (x, y, h), (x, y, h+.019), .225)
        cafe = a.turned((-self.width/2+.65, -3.15, 0), 90)
        cafe.box("paint", (0, 0, .47), (2.35, .72, .94))
        cafe.box("stone", (0, 0, .97), (2.42, .78, .065))
        for j in range(5):
            trim(cafe, "oak", (-.92+.46*j, -.37, .487), (.45, .042, .825))
            trim(cafe, "iron", (-.92+.46*j, -.407, .804), (.16, .04, .024))
        cafe.block("coffee_machine", (.3, -.09, 1.003), name="espresso")
        for j in range(5):
            x = -.76+.13*j
            pipe(cafe, "chalk", (x, -.18, 1.004), (x, -.18, 1.109), .049)
            pipe(cafe, "board", (x, -.18, 1.11), (x, -.18, 1.112), .04)
        model(cafe, "potted_plant_02", (.87, .032, 1.), .62)
        for x in (-.63, .63):
            self._pendant(cafe, x, -.16, 2.16, height)
        trim(a, "rug", (-3.62, -4.10, .009), (2.69, 2.21, .012))
        self._seat(a, "modern_arm_chair_01", -4.37, -4.54, 2.59)
        self._seat(a, "modern_arm_chair_01", -2.89, -4.44, -2.47)
        a.disc("bronze", -3.65, -3.67, .015, .4, .084)
        a.disc("stone", -3.65, -3.67, .415, .038, .378)
        scan(a, self.files, "potted_plant_04", (-3.7, -3.6, .454))
        board = a.turned((-3.30, .1, 0), 180)
        trim(board, "bronze", (0, 0, 1.59), (2.73, .079, 1.32))
        trim(board, "cedar", (0, -.044, 1.59), (2.65, .022, 1.24))
        for j in range(12):
            x, z = -.99+.396*(j%6), 1.82-.52*(j//6)+.043*(j%3)
            board.picture(self.files[f"notice_{j*3 % 4+1}.jpg"], (x, -.06, z), .298, .39)
            trim(board, "clay", (x, -.066, z+.152), (.029, .018, .029))
