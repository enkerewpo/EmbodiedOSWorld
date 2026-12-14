from embodiedosworld.blocks import Block
from embodiedosworld.scenes.environments import chair


class DiningChair(Block):
    """Leather dining chair."""
    size = (.44, .58, .97)
    clearance = True

    def places(self):
        return {"top": (0, -.03, .481, .34, .30)}

    def build(self, a):
        chair(a, 0, 0)
