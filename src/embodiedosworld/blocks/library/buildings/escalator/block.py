import numpy as np

from embodiedosworld.blocks import Block


class Escalator(Block):
    """Moving steps with a stop button. It starts at the front and climbs toward the back."""
    rise = 3.2
    width = .8
    speed = .5
    up = True

    @property
    def run(self):
        return self.rise/np.tan(np.pi/6)

    @property
    def size(self):
        return self.width+.5, self.run+2., self.rise+1.25

    def places(self):
        low, high = (0, -self.run/2-.7, 0, .7, .5), (0, self.run/2+.7, self.rise, .7, .5)
        return dict(entry=low, exit=high) if self.up else dict(entry=high, exit=low)

    def build(self, a):
        half, w = self.run/2, self.width
        high = .20
        going = high/np.tan(np.pi/6)
        a.box("steel", (0, -half-.5, .005), (w+.4, 1., .01))
        a.box("steel", (0, half+.5, self.rise-.04), (w+.4, 1., .08))
        # All steps are one part. It jumps back by one step, where the next step was.
        steps, self.belt = a.belt("steps", (0, 0, 0), (0, going, high), np.hypot(going, high),
                                  self.speed if self.up else -self.speed)
        for i in range(-1, round(self.rise/high)):
            steps.box("iron", (0, -half+(i+.5)*going, i*high-.06), (w, going-.004, .12))
            steps.box("safety", (0, -half+i*going+.015, i*high+.001), (w, .02, .002), contype=0, conaffinity=0)
        tilt = np.pi/6
        for side in (-1, 1):
            x = side*(w/2+.06)
            turned = dict(quat=[np.cos(tilt/2), np.sin(tilt/2), 0, 0])
            a.box("steel", (x+side*.05, 0, self.rise/2-.10), (.10, np.hypot(self.run, self.rise)+.2, .44), **turned)
            a.box("pane", (x, 0, self.rise/2+.48), (.012, np.hypot(self.run, self.rise)-.1, .62), **turned)
            a.rod("rubber", (x, -half-.1, .86), (x, half-.05, self.rise+.86), .032)
            for y, z in ((-half-.1, 0.), (half-.05, self.rise)):
                a.rod("rubber", (x, y, z), (x, y, z+.86), .032)
        post = a.turned((w/2+.22, -half-.55, 0), 0)
        post.box("steel", (0, 0, .45), (.12, .10, .9))
        self.stop = post.button("stop", (0, -.05, .80), radius=.022, color="red", finish="rust")
        self.running = True
        self.state = dict(running=True)

    def step(self):
        if self.stop.pressed:
            self.running = not self.running
        wanted = (self.speed if self.up else -self.speed)*self.running
        self.belt.speed += np.clip(wanted-self.belt.speed, -.0004, .0004)
        self.stop.light.on = not self.running
        self.state = dict(running=self.running)
