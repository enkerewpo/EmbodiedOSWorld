from embodiedosworld.blocks import Block
from embodiedosworld.scenes.environments import sideboard


class Sideboard(Block):
    """Sideboard with two drawers, a pair of doors and a plant on top."""
    size = (1.60, .60, 1.21)
    clearance = True

    def places(self):
        return {"top": (-.20, 0, .807, 1.10, .42),
                "drawer_top": (-.455, -.02, .512, .40, .30), "drawer_bottom": (-.455, -.02, .222, .40, .30)}

    def build(self, a):
        sideboard(a, 0, -.25)
