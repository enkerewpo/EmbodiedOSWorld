from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import pipe, trim


class VendingMachine(Block):
    """Press a number and a can falls into the tray. It is refilled a few seconds later."""
    size = (1.04, .82, 1.86)
    cans = ("clay", "paint", "brass", "safety", "sage", "steel")

    def build(self, a):
        for x, wide in ((-.49, .04), (.355, .31)):
            a.box("enamel", (x, 0, .93), (wide, .78, 1.80))
        a.box("enamel", (-.07, .355, .93), (.82, .06, 1.78))
        a.box("enamel", (-.07, 0, 1.785), (.82, .772, .08))
        # The tray is open towards the front, behind a clear flap.
        a.box("enamel", (-.07, .118, .255), (.82, .536, .44))
        a.box("enamel", (-.07, -.268, .14), (.82, .236, .21))
        trim(a, "iron", (0, 0, .015), (.98, .72, .03))
        trim(a, "marking", (-.13, .32, 1.1), (.67, .01, 1.3))
        a.box("pane", (-.13, -.375, 1.12), (.67, .012, 1.26))
        trim(a, "light", (-.13, -.33, 1.745), (.62, .03, .02))
        a.picture(self.files["label.jpg"], (.355, -.393, 1.64), .26, .15)
        self.falls, self.keys, self.drop = {}, {}, {}
        for n, finish in enumerate(self.cans, 1):
            column, shelf = (n-1) % 3, (n-1)//3
            x, z = -.35+.22*column, 1.27-.45*shelf
            if not column:
                trim(a, "steel", (-.13, .06, z-.01), (.67, .50, .016))
            for depth in range(4):
                self._can(a, finish, x, -.10+.10*depth, z)
            can, self.falls[n] = a.motor(f"can_{n}", (x, -.28, z), (0, 0, -1), (0, z-.25), speed=2.6, force=30,
                                         acceleration=9)
            self._can(can, finish, x, -.28, z)
            self.drop[n] = z-.25
            a.text(str(n), (x, -.20, z-.035), .032, "iron")
            self.keys[n] = a.button(f"key_{n}", (.305+.10*((n-1) % 2), -.39, 1.28-.09*((n-1)//2)), n, radius=.016,
                                    color="green")
        a.box("pane", (-.13, -.38, .355), (.66, .008, .20))
        trim(a, "steel", (-.13, -.394, .472), (.64, .014, .018))
        trim(a, "iron", (.355, -.392, .86), (.20, .008, .12))
        a.box("lit_screen", (.355, -.397, .895), (.12, .004, .012), contype=0, conaffinity=0)
        self.shown = a.display("display", (.355, -.392, 1.42), ["--", *self.keys], .06, "green")
        self.chosen, self.since, self.sold = None, 0., 0
        self.state = dict(tray="empty", sold=0)

    @staticmethod
    def _can(a, finish, x, y, z):
        pipe(a, finish, (x, y, z), (x, y, z+.115), .033)
        pipe(a, "steel", (x, y, z+.115), (x, y, z+.121), .028)

    def step(self):
        pressed = next((n for n, key in self.keys.items() if key.pressed), None)
        if pressed and self.chosen is None:
            self.chosen, self.since, self.sold = pressed, self.time, self.sold+1
        if self.chosen and self.time > self.since+6:
            self.chosen = None
        for n, fall in self.falls.items():
            fall.target = self.drop[n] if n == self.chosen else 0.
            self.keys[n].light.on = n == self.chosen
        self.shown.show(self.chosen or "--")
        down = self.chosen and self.falls[self.chosen].position > self.drop[self.chosen]-.02
        self.state = dict(tray="full" if down else "empty", sold=self.sold)
