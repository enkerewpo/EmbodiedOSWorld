from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import scan, foliage, trim


class Tree(Block):
    """Street tree in a slotted cast-iron grate or a raised planting bed."""
    kind = "small"
    bed = False

    @property
    def size(self):
        return (17., 17., 13.7) if self.kind == "jacaranda" else (5.8, 6., 6.25)

    def build(self, a):
        asset, scale, radius = {"jacaranda": ("jacaranda_tree", .52, .29),
                                "small": ("tree_small_02", 1., .09)}[self.kind]
        level = .25 if self.bed else .015
        scan(a, self.files, asset, (0, 0, level-.012), scale)
        foliage("jacaranda_tree.2" if self.kind == "jacaranda" else "tree_small_02.1")
        a.collide((0, 0, 1.14), (2*radius, 2*radius, 2.28))
        if self.bed:
            a.box("kerb", (0, 0, .13), (1.55, 1.55, .26))
            trim(a, "soil", (0, 0, .261), (1.38, 1.38, .01))
            for i in range(4):
                side = a.turned((0, 0, .26), 90*i)
                for j in range(3):
                    scan(side, self.files, "shrub_04", (-.64+j*.36, -.49, 0), .88, 7*j)
        else:
            trim(a, "iron", (0, 0, .011), (1.48, 1.48, .01))
            trim(a, "soil", (0, 0, .015), (1.38, 1.38, .006))
            for i in range(4):
                side = a.turned((0, 0, 0), 90*i)
                for j in range(12):
                    r = .2+.044*j
                    trim(side, "iron", (0, -r, .019), (2*r+.032, .029, .009))
                trim(side, "iron", (0, -.45, .02), (.046, .52, .01))
