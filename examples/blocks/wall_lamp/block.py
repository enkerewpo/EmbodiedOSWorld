from embodiedosworld.blocks import Block


class WallLamp(Block):
    """A lamp with a push button that turns itself off."""
    size = (.2, .12, 1.8)
    seconds = 30.  # how long the lamp stays on

    def build(self, a):
        a.box("iron", (0, 0, .9), (.2, .08, 1.8))
        self.lamp = a.light("lamp", (0, -.05, 1.6), (.16, .24), lumens=600, kelvin=3000)
        self.button = a.button("push", (0, -.05, 1.1))
        self.off_at = 0.

    def step(self):
        if self.button.pressed:
            self.off_at = self.time + self.seconds
        on = self.time < self.off_at
        self.lamp.on = self.button.light.on = on
        self.state = dict(lamp="on" if on else "off")
