"""`eosworld robot`: one simulated robot that stays, for every other command and program on this computer."""
import json
import signal
import socketserver
import sys

from .. import console, robot
from ..simulation import Simulation
from .tools import RobotTools

WINDOWS = sys.platform == "win32"


class Ask(socketserver.StreamRequestHandler):
    timeout = 10

    def handle(self):
        try:
            answer = self.server.tools.answer(*json.loads(self.rfile.readline(65536)))
            self.wfile.write(json.dumps(answer).encode()+b"\n")
        except (OSError, ValueError, TypeError):
            pass  # Who asked has gone, or did not ask in this form.


def run(args, output):
    place = robot.SHARED
    if place.exists():
        try:
            robot.request("tools/list", {}, place)
        except OSError:
            place.unlink()  # Left behind by a robot that could not clean up.
        else:
            raise console.Problem("A robot already runs on this computer", fix="Use it with `eosworld call`, or stop it first")
    # A shell lets its background jobs ignore SIGINT.
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.default_int_handler)
    place.parent.mkdir(parents=True, exist_ok=True)
    with Simulation(args.robot, scene=args.scene, kitchen=args.kitchen or False) as sim:
        if args.window:
            sim.open_window()
        tools = RobotTools(sim)
        sim.cameras["external"].render()  # The first picture is slow, and whoever asks should not wait for it.
        with (socketserver.TCPServer if WINDOWS else socketserver.UnixStreamServer)(
                ("127.0.0.1", 0) if WINDOWS else str(place), Ask) as server:
            try:
                if WINDOWS:
                    place.write_text("{}:{}".format(*server.server_address))
                else:
                    place.chmod(0o600)
                server.tools, server.timeout = tools, .03 if sim.window else None
                print(json.dumps(dict(status="ready", robot=args.robot)) if args.json else
                      f"Ready. {args.robot} answers `eosworld tools`, `eosworld call state`, `eosworld mcp` and Robot() until you stop it",
                      file=output, flush=True)
                while True:
                    server.handle_request()
                    if sim.window:
                        sim.window.idle()
            except KeyboardInterrupt:
                return 0
            finally:
                place.unlink(missing_ok=True)
