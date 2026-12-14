from embodiedosworld.blocks import Block
from embodiedosworld.scenes.environments import bench


class GardenBench(Block):
    """Painted wooden bench."""
    size = (1.23, .53, .94)
    clearance = True

    def places(self):
        return {"top": (0, -.05, .461, 1.10, .34)}

    def build(self, a):
        bench(a, 0, 0)
