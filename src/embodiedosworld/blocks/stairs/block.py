from embodiedosworld.blocks import Block


class Stairs(Block):
    """Straight flight of steps. It starts at the front and climbs towards the back."""
    rise = 3.2
    width = 1.2
    riser = .17  # highest step
    going = .28
    rails = True
    finish = "concrete"

    @property
    def count(self):
        return max(1, -int(-self.rise//self.riser))

    @property
    def size(self):
        return self.width+.1, self.count*self.going, self.rise+1.

    def build(self, a):
        high, start = self.rise/self.count, -self.size[1]/2
        for i in range(self.count):
            top = (i+1)*high
            low = max(0., top-high-.16)
            a.box(self.finish, (0, start+(i+.5)*self.going, (top+low)/2), (self.width, self.going, top-low))
        if self.rails:
            rail(a, self.width, start, -start, 0., self.rise)


def rail(a, width, y0, y1, z0, z1, finish="nickel"):
    for x in (-width/2-.02, width/2+.02):
        a.rod(finish, (x, y0+.06, z0+.92), (x, y1-.06, z1+.92), .019)
        for k in (0, .5, 1):
            y = y0+.06+k*(y1-y0-.12)
            z = z0+k*(z1-z0)
            a.rod(finish, (x, y, z), (x, y, z+.92), .014)
