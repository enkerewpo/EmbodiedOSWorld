from embodiedosworld.blocks import Block


class Basket(Block):
    """Open wooden box."""
    size = (.30, .22, .09)
    loose = True

    def build(self, a):
        width, depth, _ = self.size
        a.box("oak", (0, 0, .005), (width, depth, .010), mass=.30)
        for side in (-1, 1):
            a.box("oak", (side*(width/2-.005), 0, .05), (.010, depth, .08), mass=.08)
            a.box("oak", (0, side*(depth/2-.005), .05), (width-.020, .010, .08), mass=.10)
        a.inside((0, 0, .05), (width-.020, depth-.020, .08))
