from embodiedosworld.blocks import Block
from embodiedosworld.scenes.furniture import model, proxy


class Armchair(Block):
    """Upholstered armchair."""
    size = (.82, .98, 1.02)
    clearance = True

    def build(self, a):
        model(a, "modern_arm_chair_01", (0, 0, 0))
        proxy(a, (0, 0, .39), (.80, .91, .78))
