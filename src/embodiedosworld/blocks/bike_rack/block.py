from math import sin, cos, pi

from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import pipe


class BikeRack(Block):
    """Row of Sheffield stands."""
    stands = 3
    finish = "steel"

    @property
    def size(self):
        return .85*(self.stands-1)+.2, 1.05, .87

    def build(self, a):
        for j in range(self.stands):
            x = (j-(self.stands-1)/2)*.85
            for s in (-1, 1):
                y = s*.42
                a.disc("iron", x, y, 0, .035, .084)
                a.disc(self.finish, x, y, .035, .68, .027)
                start = (x, y, .715)
                for k in range(1, 6):
                    t = k*pi/10
                    end = (x, s*(.31+.11*cos(t)), .715+.11*sin(t))
                    pipe(a, self.finish, start, end, .027)
                    start = end
            a.rod(self.finish, (x, -.31, .825), (x, .31, .825), .027)
            a.rod(self.finish, (x, -.42, .36), (x, .42, .36), .016)
