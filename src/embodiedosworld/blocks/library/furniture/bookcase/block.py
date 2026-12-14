from embodiedosworld.blocks import Block
from embodiedosworld.scenes.environments import books
from embodiedosworld.scenes.furniture import model, proxy


class Bookcase(Block):
    """Tall bookcase full of books."""
    size = (1.38, .58, 2.06)
    clearance = True

    def build(self, a):
        model(a, "wooden_bookshelf_worn", (0, 0, 0))
        proxy(a, (0, 0, 1.03), (1.36, .56, 2.06))
        for j, z in enumerate((.38, .67, .948, 1.278, 1.68)):
            books(a, -.51+.17*(j % 3), -.08, z, 5+j)
