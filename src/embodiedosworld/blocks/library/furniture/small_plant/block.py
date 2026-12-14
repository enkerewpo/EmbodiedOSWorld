from embodiedosworld.blocks import Block
from embodiedosworld.scenes.furniture import planter


class SmallPlant(Block):
    """Small potted plant, can stand on a table."""
    size = (.35, .33, .42)
    clearance = True

    def build(self, a):
        planter(a, 0, 0, 0, .50)
