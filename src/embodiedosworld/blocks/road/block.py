from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import road_paint, texture


class Road(Block):
    """Asphalt with lane marks and a pavement on both sides. It runs from left to right."""
    length = 40.
    lanes = 2
    lane = 3.2
    pavement = 3.
    flat = True

    @property
    def size(self):
        return self.length, self.lanes*self.lane+2*self.pavement, .01

    def build(self, a):
        paint = dict(contype=0, conaffinity=0)
        wide = self.lanes*self.lane
        texture(a, self.files, "tarmac", "asphalt_pit_lane", 2., (1.5, 1.85, 2.3))
        road_paint(a, self.files)
        a.box("tarmac", (0, 0, 0.), (self.length, wide, .006), **paint)
        for side in (-1, 1):
            a.box("floor", (0, side*(wide+self.pavement)/2, 0.), (self.length, self.pavement, .010), **paint)
            a.box("kerb", (0, side*(wide/2+.07), 0.), (self.length, .14, .016), **paint)
            a.box("paintwork", (0, side*(wide/2-.25), .0035), (self.length, .10, .002), **paint)
        for k in range(1, self.lanes):
            for i in range(int(self.length/4)):
                a.box("paintwork", (-self.length/2+2+4*i, -wide/2+k*self.lane, .0035), (2., .12, .002), **paint)
