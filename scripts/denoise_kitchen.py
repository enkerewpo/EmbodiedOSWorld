"""Apply Open Image Denoise 2.3.0 to AgX PNGs. No view-specific parameters."""
import argparse
import ctypes as ct
from pathlib import Path

import numpy as np
from PIL import Image


def denoise(lib, source, output, *, reference=False):
    # Explicit signatures keep pointers intact on both ARM and x86-64.
    ptr, integer, size, string = ct.c_void_p, ct.c_int, ct.c_size_t, ct.c_char_p
    def api(name, result, *args):
        fn = getattr(lib, "oidn"+name)
        fn.argtypes = args
        fn.restype = result
        return fn

    device = api("NewDevice", ptr, integer)(1)  # CPU
    def check():
        msg = string()
        if api("GetDeviceError", integer, ptr, ct.POINTER(string))(device, ct.byref(msg)):
            raise RuntimeError(msg.value)
    api("CommitDevice", None, ptr)(device)
    check()
    version = api("GetDeviceInt", integer, ptr, string)(device, b"version")
    print("OIDN", version)
    if version != 20300:
        raise RuntimeError("Expected OIDN 2.3.0")
    output.mkdir(exist_ok=True, parents=True)
    for path in sorted(source.glob("*.png")):
        pixels = np.asarray(Image.open(path).convert("RGB"), dtype="f")/255
        h, w, _ = pixels.shape
        result = np.empty_like(pixels)
        filt = api("NewFilter", ptr, ptr, string)(device, b"RT")
        bind = api("SetSharedFilterImage", None, ptr, string, ptr, integer, size, size, size, size, size)
        for name, data in ((b"color", pixels), (b"output", result)):
            bind(filt, name, data.ctypes.data, 3, w, h, 0, 0, 0)
        api("SetFilterBool", None, ptr, string, ct.c_bool)(filt, b"srgb", True)
        api("CommitFilter", None, ptr)(filt)
        api("ExecuteFilter", None, ptr)(filt)
        check()
        api("ReleaseFilter", None, ptr)(filt)
        rgb = result
        if not reference:
            # The kitchen print retains some grain and compensates for
            # the mixed LED / daylight exposure in display-linear units.
            rgb = (.94*result+.06*pixels).clip(0, 1)
            linear = np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)
            linear *= np.array([.81, .94, 1.095], dtype="f")
            rgb = np.where(linear <= .0031308, 12.92*linear, 1.055*linear**(1/2.4)-.055)
        Image.fromarray(np.uint8(np.rint(rgb.clip(0, 1)*255))).save(output/path.name)
        print(path.name, w, h)
    api("ReleaseDevice", None, ptr)(device)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library")
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reference", action="store_true",
                        help="Keep the original AgX balance and omit the grain mix")
    args = parser.parse_args()
    denoise(ct.CDLL(args.library), args.source, args.output, reference=args.reference)
