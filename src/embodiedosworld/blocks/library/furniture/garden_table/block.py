from embodiedosworld.blocks import Block
from embodiedosworld.scenes.furniture import model, proxy


class GardenTable(Block):
    """Garden table with folding chairs."""
    size = (.70, .70, .73)
    clearance = True

    def places(self):
        return {"top": (0, 0, .727, .50, .50)}

    def build(self, a):
        model(a, "outdoor_table_chair_set_01", (0, 0, 0))
        proxy(a, (0, 0, .70), (.59, .59, .052))
        proxy(a, (0, 0, .337), (.40, .40, .674))
