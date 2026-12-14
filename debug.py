import ctypes, sys
import glfw
print("glfw", glfw.init())
glfw.window_hint(glfw.VISIBLE, 0)
w = glfw.create_window(64, 64, "x", None, None)
print("window", w); glfw.make_context_current(w)
gl = ctypes.WinDLL("opengl32"); gl.glGetString.restype = ctypes.c_char_p
print([gl.glGetString(k) for k in (0x1F00, 0x1F01, 0x1F02)])
k = ctypes.WinDLL("kernel32"); b = ctypes.create_unicode_buffer(400); k.GetModuleFileNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
k.GetModuleFileNameW(gl._handle, b, 400); print(b.value, sys._base_executable)
glfw.destroy_window(w)
import mujoco as mj
m = mj.MjModel.from_xml_string("<mujoco><worldbody><geom type='sphere' size='.1'/><light pos='0 0 2'/></worldbody></mujoco>")
d = mj.MjData(m); mj.mj_forward(m, d)
r = mj.Renderer(m, 64, 64); print("renderer"); r.update_scene(d); print("sum", r.render().sum())
r.enable_depth_rendering(); print("depth", r.render().min()); r.close(); print("closed")
from embodiedosworld.quickstart import probe
import os; os.environ["MUJOCO_GL"] = "wgl"; probe(); print("probe done")
