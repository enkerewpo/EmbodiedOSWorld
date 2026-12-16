from math import cos, pi, sin

from embodiedosworld.scenes.furniture import model, planter
from embodiedosworld.blocks import Block
from embodiedosworld.blocks.shapes import scan, pipe, texture, trim


class Cafe(Block):
    """Neighborhood coffee bar with striped canvas awnings and sidewalk tables."""
    canvas = "clay"
    size = (10.6, 13.8, 4.9)

    def build(self, a):
        texture(a, self.files, "porcelain", "white_bricks", 1.6, (1., .93, .81))
        texture(a, self.files, "patio", "concrete_pavers", 2.5)
        texture(a, self.files, "walnut", "wood_floor_deck", 2., (.55, .82, 1.))
        a.finish("juniper", (.024, .092, .081), .36)
        a.box("porcelain", (0, 3.9, 2.2), (9.98, .25, 4.4))
        a.box("walnut", (0, 0, .013), (9.9, 7.9, .026))
        trim(a, "patio", (0, -6.17, .012), (9.97, 4.35, .006))
        a.box("ceiling", (0, 0, 3.86), (10., 8., .29))
        a.box("porcelain", (0, 0, 4.145), (10., 8., .55))
        trim(a, "juniper", (0, 0, 4.45), (10.17, 8.17, .1))
        for s in (-1, 1):
            a.box("porcelain", (s*4.86, 1.65, 1.92), (.28, 4.51, 3.84))
            a.box("pane", (s*4.86, -2.23, 1.92), (.016, 3.21, 3.84))
            for y in (-3.9, -2.26, -.66):
                a.box("juniper", (s*4.86, y, 1.92), (.2, .17, 3.84))
            a.box("juniper", (2.83*s, -3.94, .245), (4.1, .16, .49))
            a.box("pane", (2.83*s, -3.94, 1.896), (4.1, .016, 2.83))
            for j in range(4):
                trim(a, "juniper", (s*(.78+1.36*j), -3.94, 1.77), (.087, .18, 3.54))
            trim(a, "walnut", (2.84*s, -4.04, .5), (4.05, .31, .078))
            self._awning(a.turned((s*2.88, -4.05, 0), 0))
            for j in range(2):
                self._table(a.turned((s*(1.96+1.91*j), -6.21-.27*j, .016), s*(9-21*j)))
            planter(a, s*4.17, -3.18, .026, 1.67, 1)
            planter(a, s*.99, -4.61, .016, 1.14, 2)
        a.box("juniper", (0, -3.96, 3.516), (10., .28, .614))
        trim(a, "brass", (0, -4.128, 3.79), (10., .056, .041))
        trim(a, "light", (0, -4.126, 3.252), (9.89, .052, .036))
        a.picture(self.files["sign.jpg"], (0, -4.102, 3.5), 3.2, .42)
        a._emission((.02, .02, .02))
        self._menu(a.turned((-.96, -7.17, .015), -19))
        for j in range(7):
            x = (j-3)*1.24
            pipe(a, "iron", (x, -2.34, 2.29), (x, -2.34, 3.73), .012)
            pipe(a, "brass", (x, -2.34, 2.3), (x, -2.34, 2.49), .083)
            pipe(a, "light", (x, -2.34, 2.07), (x, -2.34, 2.30), .155)
            a._lamp((x, -2.34, 2.069), .155, lumens=800, kelvin=2700, round=True)
        a.box("walnut", (0, .56, .55), (7.79, 1.01, 1.1))
        a.box("stone", (0, .56, 1.13), (7.94, 1.14, .07))
        trim(a, "light", (0, -.007, 1.072), (7.77, .044, .039))
        for j in range(4):
            scan(a, self.files, "bar_chair_round_01", (1.42+j*.68, -.41, .026))
            a.collide((1.42+j*.68, -.41, .397), (.4, .4, .74))
        a.block("coffee_machine", (-1.5, .39, 1.17))
        for z in (1.43, 2.21, 2.99):
            trim(a, "walnut", (0, 3.51, z), (8.46, .49, .07))
            trim(a, "light", (0, 3.43, z-.052), (8.38, .064, .035))
            for j in range(24):
                pipe(a, ("chalk", "brass", "paint")[j%3], (-3.81+.33*j, 3.44, z+.04),
                     (-3.81+.33*j, 3.44, z+.21+.051*(j%4)), .096)

    def _awning(self, a):
        for j in range(15):
            x, mat = (j-7)*.271, self.canvas if j%2 == 0 else "linen"
            trim(a, mat, (x, -1.29, 2.87), (.271, 2.66, .038), quat=(cos(.117), sin(.117), 0, 0))
            trim(a, mat, (x, -2.58, 2.46), (.271, .03, .234))
        for x in (-1.99, 1.99):
            pipe(a, "iron", (x, 0, 2.77), (x, -2.56, 2.51), .026)
            pipe(a, "iron", (x, 0, 2.06), (x, -1.66, 2.60), .019)
        pipe(a, "iron", (-2., -2.55, 2.52), (2., -2.55, 2.52), .026)

    def _table(self, a):
        model(a, "outdoor_table_chair_set_01", (0, 0, 0))
        a.collide((0, 0, .36), (.58, .58, .72))
        for s in (-1, 1):
            model(a, "dining_chair_02", (0, .66*s, 0), .96, 0 if s > 0 else pi)
            a.collide((0, .66*s, .407), (.45, .46, .815))
            pipe(a, "chalk", (.11, s*.19, .73), (.11, s*.19, .806), .044)
            pipe(a, "board", (.11, s*.19, .806), (.11, s*.19, .808), .037)
        model(a, "potted_plant_02", (-.125, 0, .73), .34)

    def _menu(self, a):
        a.box("oak", (0, 0, .669), (.67, .072, 1.01))
        a.picture(self.files["menu.jpg"], (0, -.04, .669), .599, .94)
        for s in (-1, 1):
            for y in (-.24, .24):
                a.rod("oak", (s*.32, y, 0), (s*.32, 0, 1.163), .03)
