from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import specimen


class Hydrant(Block):
    """Cast-iron hydrant with chained caps."""
    variant = 0
    size = (.55, .55, 1.06)

    def build(self, a):
        i = self.variant % 2
        specimen(a, self.files, "fire_hydrant", range(7*i, 7*i+7),
                 (.6*i-.3, 0, 0), (0, 0, .008), 1.13)
        a.collide((0, 0, .444), (.26, .29, .88))
