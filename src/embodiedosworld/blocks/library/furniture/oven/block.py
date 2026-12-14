from embodiedosworld.blocks import Block
from embodiedosworld.scenes import joinery


class Oven(Block):
    """Range with an oven below."""
    size = (.66, .77, .91)
    clearance = True
    main = "stove"

    def places(self):
        return {"top": (0, -.02, .903, .50, .46)}

    def build(self, a):
        # The kitchen that it comes from gives its place in the room.
        joinery.oven(a.moved((-1.597, 1.16, 0)))
