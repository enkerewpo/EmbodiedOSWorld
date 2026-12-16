"""Tools for people and agents who build scenes, tasks and blocks. The `eow` command runs them."""
from ..blocks import catalog
from ..scenes import files
from .block import block
from .scene import attempt, check, check_task, episode


def assets():
    """Everything a scene file can contain, ready to print as JSON."""
    from ..rendering.daylight import DEFAULTS, SKIES
    light = dict(defaults=dict(DEFAULTS), time="local solar hours [0,24) or HH:MM",
                 date="YYYY-MM-DD", speed="nonnegative solar seconds per simulated second; 0 holds time", sky=list(SKIES), lamps="boolean; when omitted, each lamp switches below a name-derived solar elevation threshold from 5 to 7 degrees",
                 exposure="exposure compensation in stops")
    return dict(light=light, base=list(files.BASES), floor=list(files.FLOORS), walls=list(files.SIDES),
                ground=list(files.GROUNDS), blocks=catalog())


__all__ = ["assets", "attempt", "block", "check", "check_task", "episode"]
