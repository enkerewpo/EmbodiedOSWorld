from embodiedosworld.blocks import Block


class Parcel(Block):
    """Narrow cardboard parcel of 350 g, standing upright."""
    size = (.06, .12, .18)
    loose = True

    def build(self, a):
        width, depth, height = self.size
        a.box(a.finish("cardboard", (.46, .29, .15), rough=.88), (0, 0, height/2), self.size, mass=.35, friction=[.6, .005, .0001])
        free = dict(contype=0, conaffinity=0, mass=0)
        a.box(a.finish("tape", (.60, .43, .25), rough=.35), (0, 0, height/2), (.022, depth+.0008, height+.0008), **free)
        a.box(a.finish("label", (.80, .79, .75), rough=.6), (-width/2, 0, .115), (.001, .084, .060), **free)
