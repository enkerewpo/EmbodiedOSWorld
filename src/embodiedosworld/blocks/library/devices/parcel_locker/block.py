from embodiedosworld.blocks import Block
from embodiedosworld.blocks.shapes import trim


class ParcelLocker(Block):
    """Parcel lockers. Press the number on the panel and that door springs open. Push it to close it."""
    columns = 4
    rows = 4

    @property
    def size(self):
        return .50*self.columns+.50, .56, 1.95

    def places(self):
        """One shelf behind every door, numbered from the top left."""
        return {f"box_{n}": (x, .02, z-.18, .40, .40) for n, x, z in self._boxes()}

    def _boxes(self):
        left = -self.size[0]/2
        for n in range(self.columns*self.rows):
            column, row = divmod(n, self.rows)
            yield n+1, left+.25+.5*column, 1.69-.43*row

    def build(self, a):
        wide = self.size[0]
        a.box("paint", (0, .27, .98), (wide, .02, 1.94))
        a.box("paint", (0, 0, 1.94), (wide, .56, .03))
        a.box("iron", (0, 0, .09), (wide, .54, .18))
        for k in range(self.columns+1):
            a.box("paint", (-wide/2+.01+.5*k, 0, 1.05), (.02, .54, 1.76))
        trim(a, "iron", (0, -.021, 1.97), (wide+.04, .598, .036))
        trim(a, "light", (0, -.302, 1.94), (wide-.09, .025, .017))
        trim(a, "steel", (0, -.273, .126), (wide-.06, .014, .028))
        self.doors = {}
        for n, x, z in self._boxes():
            a.box("steel", (x, 0, z-.195), (.48, .54, .015))
            a.box("iron", (x+.20, -.235, z), (.04, .03, .05))
            door, motor = a.motor(f"door_{n}", (x-.235, -.275, z), (0, 0, -1), (0, 1.8), speed=1.6, force=4,
                                  acceleration=4., turns=True, stiffness=8)
            door.box("paint" if n % self.rows == 0 else "chalk", (x, -.275, z), (.468, .016, .40))
            trim(door, "iron", (x-.16, -.284, z+.14), (.112, .004, .065))
            door.text(str(n), (x-.16, -.287, z+.14), .04)
            trim(door, "iron", (x+.19, -.285, z), (.056, .008, .097))
            trim(door, "steel", (x+.197, -.297, z), (.018, .026, .088))
            self.doors[n] = motor
        desk = a.turned((wide/2-.25, -.28, 0), 0)
        desk.box("paint", (0, .28, .98), (.46, .52, 1.60))
        desk.box("screen", (0, .012, 1.40), (.32, .012, .22), contype=0, conaffinity=0)
        trim(desk, "iron", (0, .002, 1.04), (.408, .016, .415))
        trim(desk, "safety", (0, .004, 1.63), (.40, .027, .062))
        desk.picture(self.files["label.jpg"], (0, -.011, 1.63), .40, .062)
        trim(desk, "iron", (0, .002, .694), (.24, .023, .108))
        trim(desk, "lit_screen", (0, -.012, .704), (.164, .009, .011))
        self.shown = desk.display("display", (0, .004, 1.42), ["--", *(f"{n:02d}" for n in self.doors)], .09, "green")
        self.keys = {}
        for n in self.doors:
            column, row = (n-1) % 4, (n-1)//4
            x, z = -.135+.095*column, 1.18-.085*row
            self.keys[n] = desk.button(f"key_{n}", (x, -.006, z), n, radius=.013, color="green")
        self.latest, self.wide = None, set()
        self.state = dict(open=[])

    def step(self):
        for n, key in self.keys.items():
            door = self.doors[n]
            if key.pressed:
                door.target, self.latest = 1.8, n
            elif door.position > 1.5:
                self.wide.add(n)
            elif n in self.wide and door.position < 1.2:
                door.target = 0.
                self.wide.remove(n)
            key.light.on = door.target > 0
        shown = [n for n, door in self.doors.items() if door.position > .3]
        self.shown.show(f"{self.latest:02d}" if self.latest in shown else "--")
        self.state = dict(open=shown)
