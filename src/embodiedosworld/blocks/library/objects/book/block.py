from embodiedosworld.blocks import COLORS, Block


class Book(Block):
    """Hardback book, lying flat."""
    size = (.15, .21, .028)
    loose = True
    color = "blue"

    def build(self, a):
        width, depth, height = self.size
        cover = a.finish(f"cover_{self.color}", COLORS[self.color], rough=.7)
        a.box(a.finish("paper", (.80, .77, .68), rough=.9), (0, 0, height/2), (width-.006, depth-.006, height-.006), mass=.25)
        for z in (.0015, height-.0015):
            a.box(cover, (0, 0, z), (width, depth, .003), mass=.03)
        a.box(cover, (-width/2+.0015, 0, height/2), (.003, depth, height-.006), mass=.01)
