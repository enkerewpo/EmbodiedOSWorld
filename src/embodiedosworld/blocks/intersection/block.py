from math import cos, pi, sin

from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import pipe, road_paint, specimen, texture, trim


class Intersection(Block):
    """Four arms with level, non-contact road dressing. Origin at the intersection center."""
    span = 94.
    east = 7.6
    external_east = False  # keep a separately named crossing in an existing scene
    flat = True

    @property
    def size(self):
        return self.span, self.span, .012

    def build(self, a):
        texture(a, self.files, "asphalt", "asphalt_pit_lane", 2., (1.5, 1.85, 2.3))
        road_paint(a, self.files)
        texture(a, self.files, "flags", "concrete_pavement", 2.55, (1.14, 1.12, 1.05))
        texture(a, self.files, "edging", "granite_tile", 1.9, (1.48, 1.48, 1.43))
        texture(a, self.files, "channel", "concrete_wall_008", 1.6, (.50, .56, .64))
        texture(a, self.files, "warning", "concrete_wall_008", 1., (1.58, .77, .09))
        a.finish("stud", (.76, .40, .056))
        # Layers are ordered in millimeters so even the tactile caps are below 12 mm.
        trim(a, "asphalt", (0, 0, .001), (self.span, self.span, .002))
        for i in range(4):
            arm = a.turned((0, 0, 0), 90*i)
            x = self.east if i == 0 else 7.6
            self._corner(arm)
            self._mark(arm, x)
            if i or not self.external_east:
                arm.block("crosswalk", (x, 0), name=f"zebra_{i}")
            for side in (-1, 1):
                edge = arm.turned((0, side*3.2, 0), 0)
                self._curb(edge, x, side)
                self._drain(edge, x+3.15, side)
        for x, y in ((3.3, -.82), (self.east+1.98, 1.36), (-12., -1.6)):
            specimen(a, self.files, "water_manhole_cover", (0, 1), (0, 0, -.029),
                     (x, y, .0003), turn=27, depth=.15)

    def _corner(self, a):
        # Round the quadrant by nesting gutter, curb and sidewalk under the two straight runs.
        end, c = self.span/2, 5.6
        for mat, radius, h in (("channel", 2.59, .003), ("edging", 2.4, .0088), ("flags", 2.18, .009)):
            pipe(a, mat, (c, c, 0), (c, c, h), radius)
        for x0, x1, y0 in ((c, end, 3.40), (3.40, c, c)):
            trim(a, "flags", ((x0+x1)/2, (end+y0)/2, .005), (x1-x0, end-y0, .010))
        for j in range(1, 6):
            t = j*pi/12
            trim(a, "grout", (c-2.29*cos(t), c-2.29*sin(t), .009),
                 (.22, .012, .0006), quat=(cos(t/2), 0, 0, sin(t/2)))

    def _mark(self, a, x):
        end = self.span/2
        trim(a, "paintwork", (x+2.35, 1.53, .003), (.37, 2.92, .002))
        for i in range(int((end-x-1.5)/4)):
            trim(a, "paintwork", (x+3.55+4*i, 0, .003), (2.13, .126, .002))
        for y in (-2.87, 2.87):
            trim(a, "paintwork", ((end+x+2.55)/2, y, .003), (end-x-2.55, .084, .002))

    def _curb(self, a, x, side):
        end = self.span/2
        for left, right in ((5.6, x-1.63), (x+1.63, end)):
            mid, run = (left+right)/2, right-left
            trim(a, "channel", (mid, -.005*side, .002), (run, .39, .004))
            trim(a, "edging", (mid, .108*side, .0058), (run, .216, .0116))
            for j in range(1, min(12, int(run/.9)+1)):
                trim(a, "rubber", (left+j*.9, .108*side, .0117), (.01, .215, .0004))
        trim(a, "channel", (x, -.1*side, .002), (3.26, .2, .004))
        trim(a, "edging", (x, .102*side, .0026), (3.26, .21, .0052))
        trim(a, "warning", (x, .529*side, .0103), (3., .61, .0008))
        for j in range(-2, 3):
            trim(a, "grout", (x+j*.6, .529*side, .0108), (.008, .61, .0006))
        self._studs(a, x, .529*side)

    @staticmethod
    def _studs(a, x, y):
        # Batch the truncated cones into one mesh per landing.
        verts, faces = [], []
        for i in range(40):
            for j in range(8):
                base = len(verts)
                for r, z in ((.016, .0106), (.011, .012)):
                    for k in range(8):
                        t = pi*k/4
                        verts.append((x+(i-19.5)*.075+r*cos(t), y+(j-3.5)*.075+r*sin(t), z))
                for k in range(8):
                    u, v = base+k, base+(k+1)%8
                    faces.extend(((u, v, v+8), (u, v+8, u+8)))
                for k in range(1, 7):
                    faces.extend(((base+8, base+8+k, base+9+k), (base, base+1+k, base+k)))
        a.mesh("stud", verts, faces, [(0., 0.)]*len(verts))

    def _drain(self, a, x, side):
        trim(a, "iron", (x, -.173*side, .003), (.57, .32, .006))
        trim(a, "rubber", (x, -.17*side, .0035), (.52, .274, .007))
        for j in range(-5, 6):
            trim(a, "iron", (x+.045*j, -.17*side, .004), (.024, .29, .008))
