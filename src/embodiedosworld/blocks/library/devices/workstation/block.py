from embodiedosworld.blocks import Block


class Workstation(Block):
    """Office desk with a screen, a keyboard and a power button that turns the screen on."""
    size = (1.40, .70, 1.25)

    def places(self):
        return {"desk": (-.42, -.10, .763, .44, .40)}

    def build(self, a):
        a.box("oak", (0, 0, .74), (1.40, .70, .044))
        for x in (-.62, .62):
            a.box("iron", (x, 0, .359), (.056, .56, .718))
        a.box("iron", (.10, .20, .768), (.26, .18, .012))
        a.box("iron", (.10, .22, .90), (.04, .02, .26))
        a.box("iron", (.10, .19, 1.06), (.64, .03, .38))
        screen, self.screen = a.switch("screen", (.10, .180, 1.065), (0, -.008, 0))
        a.box("lens", (.10, .1745, 1.065), (.60, .002, .33), contype=0, conaffinity=0)
        screen.box("lens", (.10, .182, 1.065), (.60, .001, .33), contype=0, conaffinity=0, mass=1e-4)
        screen.picture(self.files["screen.jpg"], (.10, .180, 1.065), .60, .33, glow=True)
        a.box("iron", (.06, -.12, .768), (.44, .14, .016))
        for i in range(4):
            a.box("chalk", (.06, -.17+.032*i, .777), (.42, .024, .004))
        a.box("chalk", (.40, -.12, .772), (.06, .10, .022))
        self.power = a.button("power", (.385, .174, .895), radius=.009, color="green")
        self.on = True
        self.state = dict(screen="on")

    def step(self):
        self.on ^= self.power.pressed
        self.screen.on = self.power.light.on = self.on
        self.state = dict(screen="on" if self.on else "off")
