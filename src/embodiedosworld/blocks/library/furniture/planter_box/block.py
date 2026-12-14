from embodiedosworld.blocks import Block
from embodiedosworld.scenes.furniture import model, proxy


class PlanterBox(Block):
    """Long wooden planter."""
    size = (.92, .42, .80)
    clearance = True

    def build(self, a):
        model(a, "planter_box_01", (0, 0, 0))
        proxy(a, (0, 0, .20), (.90, .40, .40))
        for j in range(3):
            model(a, "potted_plant_02", (-.28+.28*j, 0, .364), .52, j*1.7, leaves=True)
