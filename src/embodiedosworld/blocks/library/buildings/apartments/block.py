from hashlib import sha256

from embodiedosworld.scenes.furniture import planter
from embodiedosworld.blocks import Block
from embodiedosworld.blocks.shapes import texture, trim


class Apartments(Block):
    """Limestone apartment corner with recessed balconies over shop windows."""
    floors = 5
    facade = "sandstone"  # or "red", "white"

    TINT = {"sandstone": (1., .94, .82), "red": (.62, .34, .23), "white": (1.25, 1.18, 1.07)}
    WARM, NEUTRAL = (1., .41, .10), (1., .63, .36)  # blackbodies of 2700 K and 4000 K, linear sRGB

    @property
    def size(self):
        return 14.7, 13.1, 3.15*self.floors+1.1

    def build(self, a):
        if self.facade not in self.TINT:
            raise ValueError(f"facade: unknown '{self.facade}'. Use {', '.join(self.TINT)}")
        stone = self.facade
        texture(a, self.files, stone, "concrete_panels", 3.3, self.TINT[stone])
        texture(a, self.files, "slate", "concrete_tile_facade", 2.3)
        seed = a.rename("windows")
        top = self.floors*3.15
        a.box("slate", (0, 0, top/2), (11.6, 10.4, top))
        a.box(stone, (0, 0, top+.27), (12.55, 11.58, .54))
        trim(a, "iron", (0, 0, top+.56), (12.67, 11.7, .07))
        for side, (face, half) in enumerate(((a.turned((0, -5.27, 0), 0), 6.2),
                                            (a.turned((5.89, 0, 0), 90), 5.22))):
            for j in range(6):
                x = half*(j/2.5-1)
                face.box(stone, (x, -.18, top/2), (.49, .73, top))
                if j == 5:
                    break
                x += half/5
                for i in range(self.floors):
                    z = 3.15*i
                    trim(face, "iron", (x, -.06, z+1.5), (half*.4-.42, .15, 2.75))
                    trim(face, "pane", (x, -.16, z+1.5), (half*.4-.58, .02, 2.56))
                    occupancy = sha256(f"{seed}:{side}:{i}:{j}".encode()).digest()
                    warm, level = occupancy[1]/255, .0005+.0015*occupancy[2]/255
                    glow = tuple(level*(w*warm+n*(1-warm)) for w, n in zip(self.WARM, self.NEUTRAL))
                    face._emission(glow if occupancy[0] < 150 else (0., 0., 0.),
                                   diffuse=(.055, .065, .07))
                    trim(face, "iron", (x+.27, -.18, z+1.5), (.057, .07, 2.65))
                    if (i*3+j*2)%7 < 3:
                        trim(face, "linen", (x, -.148, z+2.44), (half*.4-.59, .012, .68))
                    if i and j in (1, 3):
                        face.box(stone, (x, -.65, z), (half*.4, 1.26, .18))
                        trim(face, "iron", (x, -1.24, z+1.07), (half*.4, .047, .053))
                        for k in range(13):
                            trim(face, "iron", (x+half*(k-6)/30, -1.24, z+.56), (.025, .028, 1.))
                        planter(face, x+.38*(-1)**i, -.861, z+.1, 1.17, 2)
            for i in range(1, self.floors+1):
                trim(face, stone, (0, -.32, 3.15*i-.046), (2*half+.56, .57, .41))
            trim(face, "iron", (0, -.89, 3.04), (2*half+.57, 1.74, .16))
            trim(face, "light", (0, -.84, 2.94), (2*half, .10, .054))
            face._lamp((0, -.84, 2.912), (2*half, .10), lumens=240*half, kelvin=3000)
