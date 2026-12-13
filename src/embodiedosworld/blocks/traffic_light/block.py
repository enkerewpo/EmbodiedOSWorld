from math import cos, pi, sin

from embodiedosworld.blocks import Block
from embodiedosworld.blocks._detail import pipe, trim


def hood(a, z, r):
    # Rounded visor with a longer brow above the lens.
    vertices, faces = [], []
    for j in range(17):
        t = (j/16-.5)*pi*1.15
        for radius, y in ((r, -.193), (r, -.26-.093*cos(t)), (r+.006, -.26-.093*cos(t)), (r+.006, -.193)):
            vertices.append((radius*sin(t), y, z+radius*cos(t)))
        if j:
            for k in range(4):
                u, v = 4*j+k, 4*j+(k+1)%4
                faces.extend(((u-4, v-4, v), (u-4, v, u)))
    a.mesh("iron", vertices, faces, [(0, 0)]*len(vertices))


class TrafficLight(Block):
    """Signal for cars and for people who cross, with a request button. Cars look at the front."""
    size = (.71, .74, 3.48)
    green = 12.
    walk = 8.
    pedestrian_turn = 180.

    def _head(self, a, name, colors, top, pitch):
        r = pitch*.36
        h, z = len(colors)*pitch, top-(len(colors)-1)*pitch/2
        trim(a, "iron", (0, -.16, z), (pitch+.095, .04, h+.075))
        trim(a, "marking", (0, -.183, z), (pitch+.076, .008, h+.053))
        trim(a, "iron", (0, -.19, z), (pitch+.05, .012, h+.025))
        lights = {}
        for i, color in enumerate(colors):
            level = top-i*pitch
            trim(a, "iron", (0, -.102, level), (pitch, .154, pitch-.008))
            pipe(a, "rubber", (0, -.195, level), (0, -.213, level), r+.012)
            hood(a, level, r+.006)
            lights[color] = a.light(f"{name}_{color}", (0, -.215, level), r, color, round=True)
        return lights

    def build(self, a):
        a.disc("iron", 0, 0, 0, 3.38, .064)
        a.disc("iron", 0, 0, 0, .19, .123)
        for h, r in ((.02, .156), (.184, .104), (1.87, .071), (2.54, .079), (3.35, .081)):
            pipe(a, "steel", (0, 0, h), (0, 0, h+.025), r)
        self.cars = self._head(a, "cars", ("red", "amber", "green"), 3.235, .29)
        people = a.turned((0, 0, 0), self.pedestrian_turn)
        self.people = self._head(people, "people", ("red", "green"), 2.33, .258)
        trim(people, "safety", (0, -.086, 1.09), (.15, .128, .29))
        trim(people, "iron", (0, -.152, 1.09), (.123, .014, .252))
        people.text("up", (0, -.16, 1.154), .063)
        self.request = people.button("request", (0, -.16, 1.05), radius=.031, color="red")
        self.phase, self.since, self.asked = "cars", 0., False
        self.state = dict(cars="green", people="red")

    def step(self):
        self.asked |= self.request.pressed
        age = self.time-self.since
        after = {"cars": ("amber", self.asked and age > self.green), "amber": ("clear", age > 2.),
                 "clear": ("people", age > 1.), "people": ("empty", age > self.walk), "empty": ("cars", age > 3.)}
        phase, ready = after[self.phase]
        if ready:
            self.phase, self.since = phase, self.time
            self.asked &= phase != "people"
        cars = {"cars": "green", "amber": "amber"}.get(self.phase, "red")
        people = "green" if self.phase == "people" else "red"
        for lights, shown in ((self.cars, cars), (self.people, people)):
            for color, light in lights.items():
                light.on = color == shown
        self.request.light.on = self.asked
        self.state = dict(cars=cars, people=people)
