from embodiedosworld.blocks import Block
from embodiedosworld.scenes.kitchen_assets import vessel


class Bowl(Block):
    """Wide shallow bowl."""
    size = (.184, .184, .055)
    loose = True

    def build(self, a):
        vessel(a.spec, a.body, "bowl")
