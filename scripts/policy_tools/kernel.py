"""Persistent trial Python with no sockets or exec, communicating via inherited pipes."""
import base64
import contextlib
import ctypes
import errno
import io
import json
import os
import sys
import traceback

# Programs may use these. They load before the sandbox closes.
from PIL import Image  # noqa: F401
import numpy as np  # noqa: F401
import scipy  # noqa: F401
from scipy.spatial.transform import Rotation  # noqa: F401
from .geometry import backproject, propose_grasps  # noqa: F401


def restrict():
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = ctypes.c_void_p
    ctx = ctypes.c_void_p(lib.seccomp_init(0x7fff0000))
    if not ctx or lib.seccomp_attr_set(ctx, 4, 1):  # TSYNC
        raise RuntimeError("Cannot synchronize filter")
    for name in ("execve execveat socket socketpair connect bind listen accept accept4 "
                 "ptrace process_vm_readv process_vm_writev pidfd_getfd io_uring_setup "
                 "kill tkill tgkill setns unshare mount").split():
        nr = lib.seccomp_syscall_resolve_name(name.encode())
        if nr == -1 or lib.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, nr, 0):
            raise RuntimeError("Cannot install filter")
    if lib.seccomp_load(ctx):
        raise RuntimeError("Cannot enforce filter")
    lib.seccomp_release(ctx)


def send(**kw):
    print(json.dumps(kw, allow_nan=False, default=lambda v: v.tolist()), file=sys.__stdout__, flush=True)


def request(method, **params):
    send(method=method, params=params)
    answer = json.loads(sys.stdin.readline())
    if "error" in answer:
        raise ValueError(answer["error"])
    return answer["ok"]


def encode(image):
    img = np.asarray(image)
    if img.dtype == bool:
        img = img.astype(np.uint8) * 255
    stream = io.BytesIO()
    Image.fromarray(img).save(stream, "PNG")
    return base64.b64encode(stream.getvalue()).decode("ascii")


def decode(data):
    with Image.open(io.BytesIO(base64.b64decode(data)), formats=["PNG"]) as image:
        return np.array(image)


def camera(name="external"):
    c = request("camera", name=name)
    return (decode(c["rgb_png"]), decode(c["depth_png"])*0.001,
            np.array(c["K"]), np.array(c["T_base_camera"]))


def state():
    return request("state")


def act(kind, **kwargs):
    return request("action", kind=kind, **kwargs)


def wait(ticks):
    request("wait", ticks=int(ticks))
    return state()


def tcp(xyz, wxyz, speed=0.15):
    return act("tcp", xyz_m=xyz, wxyz=wxyz, speed_m_s=speed)


def joints(q, speed=0.5):
    return act("joints", position_rad=q, speed_rad_s=speed)


def grip(width, force=25):
    return act("gripper", width_m=width, force_n=force)


def detect(rgb, query, threshold=0.25, count=5):
    return request("detect", image=encode(rgb), query=query, threshold=threshold, count=count)


def segment(rgb, boxes):
    result = request("segment", image=encode(rgb), boxes=boxes)
    return [decode(m) > 0 for m in result["masks"]]


def serve():
    """Read JSON strings as cells. The parent answers tool requests on stdin."""
    def show(image):
        if len(images) >= 4:
            raise ValueError("Up to four images per cell")
        images.append(encode(image))

    ns = {k: globals()[k] for k in ("np scipy Rotation backproject propose_grasps camera "
                                   "state act wait tcp joints grip detect segment").split()}
    ns["show"] = show
    send(ready=True)
    for line in sys.stdin:
        images = []
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
            try:
                exec(compile(json.loads(line), "<cell>", "exec"), ns)
            except BaseException:
                traceback.print_exc(limit=5)
        send(text=stream.getvalue()[:16000], images=images)


if __name__ == "__main__":
    restrict()
    os.chdir("/tmp")
    serve()
