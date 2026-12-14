from mujoco import mjtGeom

from embodiedosworld.blocks import COLORS, Block


class Plate(Block):
    """Flat plate."""
    size = (.20, .20, .014)
    loose = True
    color = "white"

    def build(self, a):
        glaze = a.finish(f"glaze_{self.color}", COLORS[self.color], rough=.25)
        for z, thick, radius in ((.004, .008, .062), (.011, .006, .10)):
            a.solid(glaze, mjtGeom.mjGEOM_CYLINDER, [radius, thick/2, 0], pos=[0, 0, z], mass=.15)
