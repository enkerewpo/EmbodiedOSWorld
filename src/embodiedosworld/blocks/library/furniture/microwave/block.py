from embodiedosworld.blocks import Block
from embodiedosworld.scenes import joinery


class Microwave(Block):
    """Microwave, can stand on a countertop."""
    size = (.72, .51, .39)
    clearance = True
    main = "microwave"

    def places(self):
        return {"top": (-.07, 0, .041, .36, .22)}

    def build(self, a):
        # The kitchen that it comes from gives its place in the room.
        joinery.microwave(a.moved((.76, 1.28, 1.458)))
