from embodiedosworld.blocks import Block
from embodiedosworld.scenes.furniture import model, proxy


class DiningTable(Block):
    """Wooden dining table."""
    size = (1.99, 1.23, .77)
    clearance = True

    def places(self):
        return {"top": (0, 0, .717, 1.70, .90)}

    def build(self, a):
        model(a, "dining_table", (0, 0, 0), .88)
        proxy(a, (0, 0, .671), (1.80, 1.01, .09))
        for x in (-.75, .75):
            for y in (-.40, .40):
                proxy(a, (x, y, .313), (.085, .085, .626))
