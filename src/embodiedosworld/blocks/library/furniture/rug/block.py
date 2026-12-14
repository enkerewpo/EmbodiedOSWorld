from embodiedosworld.blocks import Block


class Rug(Block):
    """Woven rug."""
    size = (2.20, 1.63, .004)
    clearance = True
    flat = True

    def build(self, a):
        a.box("rug", (0, 0, .002), self.size, contype=0, conaffinity=0)
