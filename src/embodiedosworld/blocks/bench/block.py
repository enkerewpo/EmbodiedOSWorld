from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import pipe, trim


class Bench(Block):
    """Slatted timber seat on steel frames, with optional armrests."""
    length = 1.92
    arms = True

    @property
    def size(self):
        return self.length, .65, .91

    def build(self, a):
        a.collide((0, 0, .31), (self.length, .53, .30))
        a.collide((0, .257, .64), (self.length, .074, .44))
        for j in range(6):
            trim(a, "oak", (0, -.235+j*.09, .44), (self.length, .079, .049))
        for j in range(4):
            trim(a, "oak", (0, .20+.014*j, .563+j*.088),
                 (self.length, .043, .078), quat=(.997, -.079, 0, 0))
        for side in (-1, 1):
            x = side*(self.length/2-.20)
            for y in (-.19, .19):
                a.box("iron", (x, y, .219), (.062, .055, .42))
                trim(a, "iron", (x, y, .026), (.12, .115, .037))
            trim(a, "iron", (x, 0, .394), (.062, .529, .048))
            pipe(a, "iron", (x, .205, .37), (x, .29, .85), .028)
            if self.arms:
                pipe(a, "iron", (x, -.17, .45), (x, -.17, .655), .021)
                pipe(a, "iron", (x, -.17, .655), (x, .23, .655), .021)
                trim(a, "oak", (x, .016, .683), (.063, .41, .026))
