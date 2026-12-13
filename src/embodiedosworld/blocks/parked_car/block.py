from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import brighten, scan


class ParkedCar(Block):
    """A parked car under a tied dust cover."""
    scale = 1.

    @property
    def size(self):
        return tuple(d*self.scale for d in (2.45, 4.8, 2.15))

    def build(self, a):
        scan(a, self.files, "covered_car", (0, 0, .003), self.scale)
        brighten("covered_car.1", (2.1, 2.15, 2.2))
        a.collide((0, 0, .70*self.scale), tuple(d*self.scale for d in (1.72, 4.24, 1.4)))
