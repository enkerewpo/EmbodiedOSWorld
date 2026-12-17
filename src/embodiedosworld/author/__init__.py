"""Tools for people and agents who build scenes, tasks and blocks. The `eosworld` command runs them."""
from ..blocks import catalog
from ..scenes import files
from .block import block
from .scene import attempt, check, check_task, episode


def assets():
    """The robots and everything a scene file can contain, ready to print as JSON."""
    from ..rendering.daylight import DEFAULTS, SKIES
    from ..robots import ROBOTS
    light = dict(defaults=dict(DEFAULTS), time="local solar hours [0,24) or HH:MM",
                 date="YYYY-MM-DD", speed="nonnegative solar seconds per simulated second; 0 holds time", sky=list(SKIES), lamps="boolean; when omitted, each lamp switches below a name-derived solar elevation threshold from 5 to 7 degrees",
                 exposure="exposure compensation in stops")
    robots = {name: dict(mobile=robot.mobile, max_width_m=robot.max_width, hand_height_m=robot.hand_height)
              for name, robot in ROBOTS.items()}
    return dict(robots=robots, light=light, base=list(files.BASES), floor=list(files.FLOORS), walls=list(files.SIDES),
                ground=list(files.GROUNDS), blocks=catalog())


__all__ = ["assets", "attempt", "block", "check", "check_task", "episode"]
