from embodiedosworld.blocks import Block
from math import pi

from embodiedosworld.scenes.furniture import model, proxy


class CoffeeTable(Block):
    """Low wooden table."""
    size = (1.20, .60, .39)
    clearance = True

    def places(self):
        return {"top": (0, 0, .391, 1.10, .50)}

    def build(self, a):
        model(a, "modern_coffee_table_01", (0, 0, 0), yaw=pi/2)
        proxy(a, (0, 0, .366), (1.20, .60, .048))
        for x in (-.52, .52):
            for y in (-.23, .23):
                proxy(a, (x, y, .171), (.055, .055, .342))
