import numpy as np

from embodiedosworld.blocks import Block


class Ramp(Block):
    """Ramp for wheels. It starts at the front and climbs toward the back."""
    rise = .34
    width = 1.2
    slope = 12  # meters forward for one meter up
    rails = True
    finish = "concrete"

    @property
    def size(self):
        return self.width+.1, self.rise*self.slope, self.rise+1.

    def build(self, a):
        length = self.rise*self.slope
        tilt = np.arctan(1/self.slope)
        a.box(self.finish, (0, .025*np.sin(tilt), self.rise/2-.025/np.cos(tilt)), (self.width, np.hypot(length, self.rise), .05),
              quat=[np.cos(tilt/2), np.sin(tilt/2), 0, 0])
        for x in (-self.width/2-.02, self.width/2+.02):
            for k, high in ((0, 0.), (1, self.rise)):
                y = -length/2+.06+k*(length-.12)
                if self.rails:
                    a.rod("nickel", (x, y, high), (x, y, high+.9), .016)
            if self.rails:
                a.rod("nickel", (x, -length/2+.06, .9), (x, length/2-.06, self.rise+.9), .019)
