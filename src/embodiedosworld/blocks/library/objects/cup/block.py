from embodiedosworld.blocks import COLORS, Block
from embodiedosworld.scenes.kitchen_assets import vessel


class Cup(Block):
    """Cup without a handle."""
    size = (.06, .06, .082)
    loose = True
    color = "orange"

    def build(self, a):
        vessel(a.spec, a.body, "cup", COLORS[self.color])
