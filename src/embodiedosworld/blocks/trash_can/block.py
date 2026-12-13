from math import cos, pi, sin

from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import pipe, trim


class TrashCan(Block):
    """Litter basket with a hood and a replaceable liner."""
    finish = "paint"
    size = (.55, .55, 1.04)

    def build(self, a):
        a.disc("iron", 0, 0, 0, .78, .222)
        for j in range(24):
            t = j*pi/12
            trim(a, self.finish, (.225*cos(t), .225*sin(t), .417), (.03, .049, .65),
                 quat=(cos(t/2), 0, 0, sin(t/2)))
        for z, r in ((.07, .244), (.735, .245), (.965, .263)):
            pipe(a, "iron", (0, 0, z), (0, 0, z+.043), r)
        for x in (-.211, .211):
            trim(a, "iron", (x, 0, .873), (.033, .12, .23))
        pipe(a, "steel", (0, 0, .777), (0, 0, .791), .232)
        pipe(a, "lens", (0, 0, .791), (0, 0, .793), .19)
        pipe(a, self.finish, (0, 0, 1.), (0, 0, 1.023), .245)
