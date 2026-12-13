from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import trim


class AccessGate(Block):
    """Entrance gate of an office. The reader opens two glass wings, which wait until the way is clear."""
    size = (1.42, 1.30, 1.06)
    hold = 4.

    def build(self, a):
        for side, name in ((-1, "left"), (1, "right")):
            x = side*.60
            a.box("steel", (x, 0, .48), (.20, 1.26, .96))
            trim(a, "iron", (x, 0, .98), (.21, 1.28, .03))
            trim(a, "iron", (x, 0, .03), (.21, 1.28, .06))
            wing, motor = a.motor(f"wing_{name}", (side*.28, 0, .55), (side, 0, 0), (0, .42), speed=.9, force=60,
                                  acceleration=2.5)
            wing.box("pane", (side*.255, 0, .56), (.49, .014, .72))
            trim(wing, "nickel", (side*.015, 0, .56), (.014, .02, .72))
            setattr(self, name, motor)
        self.reader = a.button("badge", (.60, -.64, .84), radius=.03, color="green", finish="lens")
        self.lamps = {"open": a.light("open_light", (.60, -.633, .70), (.09, .012), "green"),
                      "closed": a.light("closed_light", (.60, -.633, .67), (.09, .012), "red")}
        self.way = a.sensor("way", (0, 0, .6), (.95, 1.1, 1.2))
        self.until = -1.
        self.state = dict(gate="closed")

    def step(self):
        if self.reader.pressed:
            self.until = self.time+self.hold
        stuck = self.left.target == 0 and (self.left.blocked or self.right.blocked)
        if self.time < self.until and self.way.occupied or stuck:
            self.until = self.time+1.5
        is_open = self.time < self.until
        self.left.target = self.right.target = .42 if is_open else 0.
        self.lamps["open"].on, self.lamps["closed"].on = is_open, not is_open
        at = self.left.position
        self.state = dict(gate="open" if at > .40 else "closed" if at < .01 else "moving")
