"""Tools for people and agents who build scenes, tasks and blocks. `python -m embodiedosworld.author` runs them."""
from ..blocks import catalog
from ..scenes import files
from .block import block
from .scene import attempt, check, check_task, episode


def assets():
    """Everything a scene file can contain, ready to print as JSON."""
    return dict(base=list(files.BASES), floor=list(files.FLOORS), walls=list(files.SIDES),
                ground=list(files.GROUNDS), blocks=catalog())


__all__ = ["assets", "attempt", "block", "check", "check_task", "episode"]
