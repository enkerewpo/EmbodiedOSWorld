"""How the commands talk. Results go to standard output. Progress and problems go to standard error.

A terminal gets colors and progress bars. A pipe or an agent gets the same words as plain lines.
"""
from contextlib import contextmanager
import json
import shutil
import sys
import textwrap
import time

from rich.console import Console
from rich.progress import BarColumn, DownloadColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.text import Text

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(errors="replace")  # Some Windows consoles cannot show every character.


class Problem(RuntimeError):
    """Something the user can fix. `fix` says how."""

    def __init__(self, message, fix=None, logs=()):
        super().__init__(message)
        self.fix, self.logs = fix, [str(path) for path in logs]


def _console(stderr=False):
    return Console(stderr=stderr, highlight=False, markup=False, emoji=False, soft_wrap=True)


def say(text="", style=None, *, stderr=False):
    _console(stderr).print(Text(text, style=style or ""))


def rows(table, *, stderr=False):
    """Lines of a name and a text. Long texts continue below themselves on a terminal."""
    console = _console(stderr)
    left = max(len(name) for name, *_ in table)+4
    width = max(40, shutil.get_terminal_size().columns-1) if console.is_terminal else 10**6
    for name, text, *style in table:
        lines = textwrap.wrap(text, width, initial_indent=" "*left, subsequent_indent=" "*left,
                              break_long_words=False, break_on_hyphens=False) or [" "*left]
        console.print(Text.assemble((f"  {name}".ljust(left), style[0] if style else "dim"), "\n".join(lines)[left:]))


def step(name, text):
    """One finished step."""
    console = _console(True)
    mark = "✓" if (console.encoding or "").lower().startswith("utf") else "ok"
    console.print(Text.assemble((f"{mark} ", "green"), name.ljust(12), (text, "dim")))


@contextmanager
def working(text):
    """Say what takes time, with a clock on a terminal."""
    console = _console(True)
    if not console.is_terminal:
        console.print(text)
        yield
        return
    with Progress(SpinnerColumn(), TextColumn("{task.description}"), TimeElapsedColumn(),
                  console=console, transient=True) as bar:
        bar.add_task(text, total=None)
        yield


built = None  # a window that shows how far the scene is puts its function here


def building(percent):
    """Called between the long steps from a scene file to the first picture. The numbers are those of the street."""
    if built:
        built(percent)


@contextmanager
def downloading(name, size):
    """Yields a function that takes the number of bytes that have just arrived."""
    console = _console(True)
    if not console.is_terminal:
        total = f" of {size/1e6:.1f} MB" if size else " MB"
        done, said = 0, time.monotonic()
        console.print(f"Downloading {name}, 0.0{total}")

        def arrived(count):
            nonlocal done, said
            done += count
            if time.monotonic()-said >= 2:
                said = time.monotonic()
                console.print(f"Downloading {name}, {done/1e6:.1f}{total}")

        yield arrived
        console.print(f"Downloaded {name}")
        return
    with Progress(SpinnerColumn(), TextColumn("Downloading {task.description}"), BarColumn(), DownloadColumn(),
                  console=console, transient=True) as bar:
        task = bar.add_task(name, total=size or None)
        yield lambda count: bar.advance(task, count)


def fail(exc, as_json=False):
    """Report a problem and how to fix it. The exit code is 2."""
    message = f"No such file or folder: {exc.filename}" if isinstance(exc, FileNotFoundError) and exc.filename else str(exc)
    fix, logs = getattr(exc, "fix", None), getattr(exc, "logs", [])
    if as_json:
        print(json.dumps(dict(ok=False, status="error", error=message, fix=fix, logs=logs, exit_code=2), indent=2))
        return 2
    say(f"ERROR  {message}", "bold red", stderr=True)
    if fix:
        say(f"\nHow to fix it\n{textwrap.indent(fix, '  ')}", stderr=True)
    if logs:
        say("\nLogs\n"+"\n".join(f"  {path}" for path in logs), stderr=True)
    return 2
