from embodiedosworld.blocks import COLORS, Block


class Cube(Block):
    """Wooden cube."""
    size = (.048, .048, .048)
    loose = True
    color = "yellow"
    origin = (0, 0, .024)  # its middle

    def build(self, a):
        a.box(a.finish(f"cube_{self.color}", COLORS[self.color], rough=.55), self.origin, self.size, mass=.08)
