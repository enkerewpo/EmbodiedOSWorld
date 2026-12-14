from embodiedosworld.blocks import Block


class PalletRack(Block):
    """Warehouse rack with beams, boards and cartons."""
    size = (2.8, 1.0, 3.35)
    levels = 3
    full = True

    def places(self):
        return {f"level_{n}": (0, 0, self._height(n), 2.5, .85) for n in range(1, self.levels+1)}

    def _height(self, n):
        return .12+(n-1)*1.15

    def build(self, a):
        top = self._height(self.levels)+.9
        for x in (-1.37, 1.37):
            for y in (-.46, .46):
                a.box("teal", (x, y, top/2), (.07, .07, top))
            for k in range(int(top/.6)):
                a.box("teal", (x, 0, .3+.6*k), (.03, .86, .04))
        for n in range(1, self.levels+1):
            z = self._height(n)
            for y in (-.46, .46):
                a.box("safety", (0, y, z-.07), (2.68, .05, .10))
            a.box("oak", (0, 0, z-.012), (2.66, .94, .02))
            if self.full and n > 1:
                for i, (x, w, h) in enumerate(((-.95, .60, .42), (-.28, .52, .55), (.36, .58, .36), (1., .50, .48))):
                    h *= 1-.2*((i+n) % 3)
                    a.box("carton", (x, .05*((i+n) % 2), z+h/2), (w, .62, h))
                    a.box("trim", (x, .05*((i+n) % 2), z+h+.0005), (w, .05, .001))
