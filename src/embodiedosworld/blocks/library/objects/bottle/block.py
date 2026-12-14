from embodiedosworld.blocks import Block
from embodiedosworld.scenes.kitchen_assets import vessel


class Bottle(Block):
    """Tall water bottle."""
    size = (.064, .064, .185)
    loose = True

    def build(self, a):
        vessel(a.spec, a.body, "bottle")
