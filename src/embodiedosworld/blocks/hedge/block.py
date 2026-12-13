from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import foliage, scan, specimen, texture, trim


class Hedge(Block):
    """Ferns and shrubs with a row of flowers in a stone trough."""
    length = 3.
    variant = 0
    tall = False

    @property
    def size(self):
        return self.length+1.5, 2.7, 2.1

    def build(self, a):
        texture(a, self.files, "trough", "granite_tile", 1.75, (.84, .86, .81))
        z, length = (.47 if self.tall else .24), self.length
        a.box("trough", (0, 0, z/2), (length, .86, z))
        trim(a, "iron", (0, 0, z), (length+.014, .87, .029))
        trim(a, "soil", (0, 0, z+.012), (length-.09, .78, .02))
        size = 1.15 if self.tall else .8
        count = max(1, round(length/(.42*size)))
        for i in range(count):
            j = (i+self.variant) % 2
            x = ((i+.5)/count-.5)*(length-.5*size)
            specimen(a, self.files, "fern_02", [j], ((-.03, 1.)[j], 0, 0), (x, .12*(-1)**i, z), size, i*137+33*self.variant)
            if self.tall:
                scan(a, self.files, "shrub_04", (x-.2, .1, z), .8+.12*(i % 3), 75*i)
        for i in range(round(length/.3)):
            j = 4+i % 3
            specimen(a, self.files, "flower_gazania", [j], ((.57, .2, .2)[j-4], (.2, .2, .22)[j-4], 0) if j < 6 else (-.2, .22, 0),
                     ((i+.5)*.3-length/2, -.31, z+.01), 1.5, i*97)
        foliage("fern_02.0")
        foliage("flower_gazania.0")
