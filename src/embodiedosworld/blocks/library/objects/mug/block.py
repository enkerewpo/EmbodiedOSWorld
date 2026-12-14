from embodiedosworld.blocks import Block
from embodiedosworld.scenes.kitchen_assets import vessel


class Mug(Block):
    """Red mug with a handle."""
    size = (.064, .10, .075)
    loose = True

    def build(self, a):
        vessel(a.spec, a.body, "mug")
