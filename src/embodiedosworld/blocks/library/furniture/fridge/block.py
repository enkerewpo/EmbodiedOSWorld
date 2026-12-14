from embodiedosworld.blocks import Block
from embodiedosworld.scenes import joinery


class Fridge(Block):
    """Refrigerator in an oak surround."""
    size = (.84, .82, 2.35)
    clearance = True
    main = "fridge"

    def places(self):
        return {"top": (0, -.07, 1.127, .56, .36)}

    def build(self, a):
        # The kitchen that it comes from gives its place in the room.
        joinery.refrigeration(a.moved((-.82, 1.17, 0)))
