"""What every block has in common."""

COLORS = {"red": (.62, .07, .05), "orange": (.85, .31, .05), "yellow": (.82, .56, .05),
          "green": (.13, .36, .13), "teal": (.07, .33, .36), "blue": (.07, .20, .52),
          "white": (.78, .76, .70), "black": (.03, .03, .035), "brown": (.30, .15, .07)}


class Block:
    """Subclass this in a file of your own. Plain class attributes are the options of the block."""
    size = (1., 1., 1.)   # width, depth, height in meters. The front faces -y, the origin is on the floor.
    loose = False         # It can be picked up and knocked over.
    flat = False          # Other things may stand on it.
    main = None           # The part that a task means when it names the whole block, such as the body of a fridge.
    clearance = False     # Its moving parts keep clear of each other, so they may push against everything.
    origin = (0, 0, 0)    # The point that a robot is told when it asks where the block is.
    rooms = ()            # Places that a robot must be able to get to, such as the rooms of a building.
    files = {}            # Models and pictures, beside block.py or downloaded: path to the file on this computer.

    def __init__(self, **options):
        for key, value in options.items():
            if key not in self.options():
                raise ValueError(f"{type(self).__name__.lower()} has no option '{key}'. "
                                 f"Use {', '.join(self.options()) or 'none'}")
            if key == "color" and value not in COLORS:
                raise ValueError(f"unknown color '{value}'. Use {', '.join(COLORS)}")
            setattr(self, key, value)
        self.state = {}
        self.time = 0.

    @classmethod
    def options(cls):
        found = {}
        for base in reversed(cls.__mro__[:-1]):
            if base is not Block:
                found.update({k: v for k, v in vars(base).items()
                              if k not in vars(Block) and not k.startswith("_") and not k.isupper()
                              and isinstance(v, (bool, int, float, str, list, tuple, type(None)))})
        return found

    def places(self):
        """Areas where things can stand: name to (x, y, z, width, depth). The one called `top` also goes by the name
        of the block."""
        return {}

    def build(self, a):
        raise NotImplementedError

    def step(self):
        """Runs every millisecond. Read buttons, set motors and lights, write self.state."""
