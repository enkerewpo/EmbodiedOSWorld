from embodiedosworld.blocks import Block


class AutomaticDoor(Block):
    """Glass entrance that opens when a robot or a thing comes near."""
    size = (3.2, .24, 2.6)
    reach = 1.5
    hold = 1.5

    def build(self, a):
        for x in (-1.57, 1.57):
            a.box("iron", (x, 0, 1.15), (.06, .16, 2.3))
        a.box("iron", (0, 0, 2.43), (3.2, .22, .28))
        for side, name in ((-1, "left"), (1, "right")):
            a.box("pane", (side*1.15, .05, 1.14), (.78, .012, 2.26))
            a.box("iron", (side*.775, .05, 1.14), (.03, .03, 2.26))
            leaf, motor = a.motor(f"leaf_{name}", (side*.375, -.03, 0), (side, 0, 0), (0, .74), speed=.7,
                                  acceleration=1.2, force=80, stiffness=100000)
            leaf.box("pane", (side*.375, -.03, 1.14), (.72, .012, 2.20))
            for x in (.015, .735):
                leaf.box("iron", (side*x, -.03, 1.14), (.03, .03, 2.24))
            setattr(self, name, motor)
        a.box("lens", (0, -.115, 2.40), (.16, .02, .05))
        self.lamp = a.light("sensor_light", (0, -.126, 2.40), (.05, .012), "green")
        self.near = a.sensor("near", (0, 0, 1.), (1.6, 2*self.reach, 2.4))
        self.last = -1e9
        self.state = dict(door="closed")

    def step(self):
        stuck = self.left.target == 0 and (self.left.blocked or self.right.blocked)
        if self.near.occupied or stuck:
            self.last = self.time
        wide = .74 if self.time-self.last < self.hold else 0.
        self.left.target = self.right.target = wide
        self.lamp.on = self.near.occupied
        at = self.left.position
        self.state = dict(door="open" if at > .70 else "closed" if at < .01 else "moving")
