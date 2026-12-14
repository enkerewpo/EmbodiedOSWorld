from embodiedosworld.blocks import Block


class SideTable(Block):
    """Small round table."""
    size = (.48, .48, .55)
    clearance = True

    def places(self):
        return {"top": (0, 0, .551, .32, .32)}

    def build(self, a):
        a.disc("iron", 0, 0, 0, .012, .17)
        a.disc("iron", 0, 0, .012, .51, .018)
        a.disc("oak", 0, 0, .522, .028, .24)
