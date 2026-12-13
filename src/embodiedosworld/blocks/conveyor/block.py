import numpy as np

from embodiedosworld.blocks import Block


class Conveyor(Block):
    """Belt that carries things from left to right, with a start and an emergency stop button."""
    length = 4.
    height = .80
    speed = .25

    @property
    def size(self):
        return self.length, .80, self.height+.12

    def places(self):
        return {"belt": (0, 0, self.height+.001, self.length-.4, .40)}

    def build(self, a):
        half, top = self.length/2, self.height
        belt, self.belt = a.belt("belt", (0, 0, 0), (1, 0, 0), .20, self.speed)
        belt.box("rubber", (-.10, 0, top-.02), (self.length-.2, .50, .04))
        for i in range(round(self.length/.2)-2):
            belt.box("iron", (-half+.2+.2*i, 0, top+.0005), (.012, .48, .001), contype=0, conaffinity=0)
        for y in (-.29, .29):
            a.box("steel", (0, y, top-.01), (self.length, .06, .12))
        for x in np.linspace(-half+.25, half-.25, max(2, round(self.length/1.5))):
            for y in (-.28, .28):
                a.box("steel", (x, y, top/2-.04), (.06, .06, top-.08))
            a.box("steel", (x, 0, .22), (.05, .50, .05))
        for x in (-half+.05, half-.05):
            a.rod("nickel", (x, -.26, top-.04), (x, .26, top-.04), .04)
        a.box("safety", (half-.5, -.35, top+.0), (.26, .06, .14))
        self.start = a.button("start", (half-.44, -.38, top), radius=.018, color="green")
        self.halt = a.button("stop", (half-.56, -.38, top), radius=.026, color="red", finish="rust")
        self.running = True
        self.state = dict(running=True)

    def step(self):
        if self.start.pressed:
            self.running = True
        if self.halt.pressed:
            self.running = False
        self.belt.speed += np.clip(self.speed*self.running-self.belt.speed, -.0005, .0005)
        self.start.light.on, self.halt.light.on = self.running, not self.running
        self.state = dict(running=self.running)
