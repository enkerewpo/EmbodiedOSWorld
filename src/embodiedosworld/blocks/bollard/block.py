from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import pipe


class Bollard(Block):
    """Powder-coated bollard with a recessed reflector."""
    band = "marking"
    height = .86

    @property
    def size(self):
        return .24, .24, self.height

    def build(self, a):
        h = self.height
        a.disc("iron", 0, 0, 0, h-.02, .077)
        for z, r, thick, mat in ((.01, .115, .04, "iron"), (h-.15, .078, .046, self.band),
                                 (h-.042, .081, .035, "steel"), (h-.007, .07, .007, "iron")):
            pipe(a, mat, (0, 0, z), (0, 0, z+thick), r)
