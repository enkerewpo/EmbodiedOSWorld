from embodiedosworld.blocks import Block
from embodiedosworld.scenes.kitchen_assets import vessel


class Glass(Block):
    """Drinking glass."""
    size = (.06, .06, .082)
    loose = True

    def build(self, a):
        vessel(a.spec, a.body, "glass")
