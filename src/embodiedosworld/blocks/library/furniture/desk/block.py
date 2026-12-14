from embodiedosworld.blocks import Block


class Desk(Block):
    """Desk with an oak top."""
    size = (1.40, .70, .76)
    clearance = True

    def places(self):
        return {"top": (0, 0, .763, 1.32, .62)}

    def build(self, a):
        a.box("oak", (0, 0, .74), (1.40, .70, .044))
        for x in (-.62, .62):
            a.box("iron", (x, 0, .359), (.056, .56, .718))
