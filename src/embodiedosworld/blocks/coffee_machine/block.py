from embodiedosworld.blocks import Block


class CoffeeMachine(Block):
    """Press the button and coffee runs into the cup below. Stands on a countertop."""
    size = (.30, .40, .40)
    seconds = 8.

    def places(self):
        return {"tray": (0, -.10, .041, .12, .10)}

    def build(self, a):
        a.box("iron", (0, 0, .015), (.30, .40, .03))
        a.box("steel", (0, -.10, .036), (.20, .16, .010))
        a.box("iron", (0, .10, .20), (.292, .18, .36))
        a.box("iron", (0, -.04, .33), (.30, .288, .12))
        a.box("steel", (0, -.04, .395), (.28, .26, .01))
        for x in (-.02, .02):
            a.disc("nickel", x, -.10, .245, .03, .008)
        self.brew = a.button("brew", (.07, -.18, .33), radius=.015, color="white")
        self.lamps = {name: a.light(name+"_light", (x, -.181, .33), (.028, .010), color)
                      for name, x, color in (("ready", -.10, "green"), ("busy", -.05, "amber"))}
        # The coffee waits inside the spout until it is needed.
        stream, self.stream = a.switch("stream", (0, -.10, .245), (0, 0, -.10))
        for x in (-.02, .02):
            stream.solid("board", 5, [.0025, .05, 0], pos=[x, 0, .06], contype=0, conaffinity=0, mass=1e-4)
        self.until, self.cups = 0., 0
        self.state = dict(coffee="ready", cups=0)

    def step(self):
        busy = self.time < self.until
        if self.brew.pressed and not busy:
            self.until, busy = self.time+self.seconds, True
            self.cups += 1
        self.stream.on = busy and self.until-self.time < self.seconds-2
        self.lamps["busy"].on, self.lamps["ready"].on = busy, not busy
        self.state = dict(coffee="brewing" if busy else "ready", cups=self.cups)
