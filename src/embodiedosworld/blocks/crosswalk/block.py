from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import road_paint, trim


class Crosswalk(Block):
    """Zebra crossing. People walk from the front to the back."""
    length = 6.4  # width of the road
    width = 3.
    flat = True

    @property
    def size(self):
        return self.width, self.length, .01

    def places(self):
        return {"crossing": (0, 0, 0, self.width, self.length)}

    def build(self, a):
        road_paint(a, self.files)
        count = int(self.length/.9)
        for i in range(count):
            trim(a, "paintwork", (0, (i-(count-1)/2)*.9, .006), (self.width, .45, .002))
