from embodiedosworld.blocks import Block
from embodiedosworld.blocks.shapes import pipe, trim


class StreetLamp(Block):
    """Tapered column with a raked arm and a finned LED head."""
    size = (.45, 1.75, 4.79)

    def build(self, a):
        a.finish("graphite", (.095, .109, .115), .38, .56)
        a.disc("iron", 0, 0, 0, .06, .155)
        for base, h, r in ((.055, .62, .102), (.67, 2.28, .072), (2.95, 1.56, .055)):
            a.disc("graphite", 0, 0, base, h, r)
            pipe(a, "iron", (0, 0, base), (0, 0, base+.046), r+.01)
        trim(a, "iron", (0, -.099, .354), (.102, .02, .32))
        for z in (.23, .47):
            pipe(a, "steel", (0, -.107, z), (0, -.115, z), .009)
        pipe(a, "graphite", (0, 0, 4.46), (0, -1.16, 4.625), .042)
        pipe(a, "graphite", (0, 0, 4.13), (0, -.7, 4.56), .021)
        trim(a, "iron", (0, -1.16, 4.61), (.318, .74, .09))
        trim(a, "graphite", (0, -1.16, 4.66), (.29, .69, .038))
        for j in range(7):
            trim(a, "iron", (0, -.93-.07*j, 4.684), (.247, .019, .017))
        for x in (-.067, .067):
            trim(a, "lit_white", (x, -1.21, 4.56), (.11, .52, .012))
            a._lamp((x, -1.21, 4.553), (.11, .52), lumens=2400, kelvin=4000)
