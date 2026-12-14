from embodiedosworld.blocks import Block
from embodiedosworld.scenes.kitchen_assets import vessel


class SmallBottle(Block):
    """Short water bottle."""
    size = (.064, .064, .165)
    loose = True

    def build(self, a):
        vessel(a.spec, a.body, "bottle2")
