from embodiedosworld.blocks import Block
from embodiedosworld.scenes.furniture import model, proxy


class Sofa(Block):
    """Two-seat sofa."""
    size = (2.06, .94, .81)
    clearance = True

    def places(self):
        return {"top": (0, -.15, .437, 1.50, .45)}

    def build(self, a):
        model(a, "sofa_02", (0, 0, 0), 1.14)
        proxy(a, (0, 0, .218), (2.06, .90, .436))
        proxy(a, (0, .34, .62), (2.06, .19, .368))
