from embodiedosworld.blocks import Block
from embodiedosworld.scenes.furniture import planter


class Plant(Block):
    """Tall potted plant."""
    size = (.60, .60, 1.35)
    clearance = True

    def build(self, a):
        planter(a, 0, 0, 0, 1., 1)
