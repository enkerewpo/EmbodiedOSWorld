"""What a person sees of a robot at work, drawn with Dear ImGui. `window.py` and `scripts/teleop.py` fill it."""
from collections import deque
import sys
import time

import numpy as np

NAMES = {"external": "Outside", "wrist": "Wrist", "head": "Head", "head_camera": "Head"}
HISTORY_S = 20
# The fonts of Dear ImGui have only Latin letters. An instruction can be in any language.
CJK = ("/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
       "C:/Windows/Fonts/msyh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
       "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc", "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc",
       "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc")
KEYS = [("W S", "hand forward, back"), ("A D", "hand left, right"), ("R F", "hand up, down"), ("O C", "hand open, close"),
        ("Arrows", "drive, turn"), ("Space", "pause"), ("Esc", "quit")]

# The dark colors of embodiedos.world, with the strength that Dear ImGui gives its own.
COLORS = [
    ("eef3f2", 1., "text"), ("afbcba", .7, "text_disabled"),
    ("141919", 1., "window_bg"), ("202626", .97, "popup_bg"), ("303a39", 1., "border separator table_border_strong"),
    ("202626", 1., "title_bg title_bg_collapsed menu_bar_bg frame_bg"),
    ("55c5ad", .22, "frame_bg_hovered resize_grip"), ("2c4a45", 1., "title_bg_active"), ("55c5ad", .35, "frame_bg_active button header"),
    ("55c5ad", .55, "button_hovered header_hovered resize_grip_hovered"),
    ("55c5ad", .75, "button_active header_active resize_grip_active"),
    ("55c5ad", 1., "slider_grab plot_histogram separator_hovered"),
    ("72d6c0", 1., "check_mark slider_grab_active separator_active plot_lines"),
]


class Panel:
    """Other threads call `receive` and read `axes`, `grip`, `paused` and `closed`. `run` needs the main thread.

    `control` is called with each wish of the person: `pause`, `main` and `side`, the cameras to show, and `view`,
    how far the outside camera is turned, raised and drawn back.
    """

    def __init__(self, control=lambda **wish: None, driving=False, gamepad=False):
        self.control, self.driving, self.gamepad = control, driving, gamepad
        self.news, self.pictures, self.textures = deque(), {}, {}
        self.cameras, self.main, self.side = [], None, None
        self.waiting, self.started = ("Starting the simulator", None), time.monotonic()
        self.state, self.history, self.lines = {}, deque(), deque(maxlen=200)
        self.task, self.result, self.ends = "", None, None
        self.view, self.paused, self.closed = [0., 0., 1.], False, False
        self.axes, self.grip, self.speed = [0.]*5, None, .5
        self.rates = deque(maxlen=60)

    def receive(self, **message):
        self.news.append(message)

    # What arrives

    def _read(self):
        while self.news:
            message = self.news.popleft()
            if "waiting" in message:
                self.waiting = message["waiting"], message.get("part")
            for name in message.get("cameras", ()):
                if name not in self.cameras:
                    self.cameras.append(name)
                    self.main, self.side = self.main or name, self.side or (name if self.main else None)
            if pictures := message.get("pictures"):
                self.waiting = None
                self.pictures.update(pictures)
                for name, (rgb, width, height) in pictures.items():
                    self._upload(name, rgb, width, height)
            if state := message.get("state"):
                self.state = state
                self.rates.append((time.monotonic(), state["time"]))
                if not self.history or state["time"] > self.history[-1]["time"]:
                    self.history.append(state)
                while self.history[0]["time"] < state["time"]-HISTORY_S:
                    self.history.popleft()
            at = self.state.get("time", 0.)
            if (task := message.get("task")) and task != self.task:
                self.task = task
                self.lines.append((at, "task", task))
            if (action := message.get("action")) and (not self.lines or self.lines[-1][2] != action):
                self.lines.append((at, "action", action))
            if "result" in message:
                self.result, self.ends = message["result"] or "Finished", time.monotonic()+20

    def _upload(self, name, rgb, width, height):
        from OpenGL import GL as gl
        if name not in self.textures:
            self.textures[name] = gl.glGenTextures(1)
            gl.glBindTexture(gl.GL_TEXTURE_2D, self.textures[name])
            for key, value in ((gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR), (gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR),
                               (gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE), (gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)):
                gl.glTexParameteri(gl.GL_TEXTURE_2D, key, value)
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.textures[name])
        gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, 1)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGB, width, height, 0, gl.GL_RGB, gl.GL_UNSIGNED_BYTE, rgb)

    # What the person does

    def _inputs(self):
        ui, key = self.ui, self.ui.Key
        if ui.is_key_pressed(key.escape):
            self._close()
        if ui.is_key_pressed(key.space, False):
            self._pause()
        if not self.driving:
            return
        pairs = ((key.w, key.s), (key.a, key.d), (key.r, key.f), (key.up_arrow, key.down_arrow),
                 (key.left_arrow, key.right_arrow))
        axes = [float(ui.is_key_down(a))-float(ui.is_key_down(b)) for a, b in pairs]
        opening, closing = ui.is_key_down(key.o), ui.is_key_down(key.c)
        if self.gamepad:
            def push(name):
                return ui.internal.get_key_data(getattr(key, "gamepad_"+name)).analog_value
            sticks = (("l_stick_up", "l_stick_down"), ("l_stick_left", "l_stick_right"), ("r1", "l1"),
                      ("r_stick_up", "r_stick_down"), ("r_stick_left", "r_stick_right"))
            axes = [a or push(up)-push(down) for a, (up, down) in zip(axes, sticks)]
            opening = opening or ui.is_key_down(key.gamepad_face_down)
            closing = closing or ui.is_key_down(key.gamepad_face_right)
        self.axes = axes
        self.grip = True if opening or self._held == "open" else False if closing or self._held == "close" else None

    def _close(self):
        self.closed = True
        self.params.app_shall_exit = True

    def _pause(self):
        if self.result is None and self.waiting is None:
            self.paused = not self.paused
            self.control(pause=self.paused)

    def _show(self, name):
        """This camera in the large place. The one that was there takes the place of the other."""
        if name != self.main:
            self.main, self.side = name, self.main if name == self.side or not self.side else self.side
            self.control(main=self.main, side=self.side)

    def _turn(self):
        """The mouse on the large picture moves the outside camera."""
        ui = self.ui
        if self.main != "external" or not ui.is_item_hovered() and not ui.is_item_active():
            return
        io, before = ui.get_io(), list(self.view)
        if ui.is_mouse_double_clicked(0):
            self.view = [0., 0., 1.]
        elif ui.is_item_active() and ui.is_mouse_dragging(0, 2):
            self.view[0] = (self.view[0]-.3*io.mouse_delta.x+180) % 360-180
            self.view[1] = min(60., max(-35., self.view[1]+.3*io.mouse_delta.y))
        if io.mouse_wheel:
            self.view[2] = min(4., max(.4, self.view[2]*.9**io.mouse_wheel))
        if self.view != before:
            self.control(view=list(self.view))

    # What it looks like

    def _window(self, title, x, y, width, height):
        """Begin a window of Dear ImGui at a place given in parts of the whole. The person can move it."""
        ui, whole = self.ui, self.ui.get_main_viewport().size
        when = ui.Cond_.always if self._resized else ui.Cond_.first_use_ever
        ui.set_next_window_pos(ui.ImVec2(x*whole.x, y*whole.y), when)
        ui.set_next_window_size(ui.ImVec2(width*whole.x, height*whole.y), when)
        return ui.begin(title)[0]

    def _picture(self, name):
        """The picture as large as the window allows. Returns whether it was clicked."""
        ui = self.ui
        room, (_, w, h) = ui.get_content_region_avail(), self.pictures.get(name, (None, 4, 3))
        scale = max(.01, min(room.x/w, room.y/h))
        corner = ui.get_cursor_pos()
        ui.set_cursor_pos(ui.ImVec2(corner.x+max(0., room.x-w*scale)/2, corner.y+max(0., room.y-h*scale)/2))
        place = ui.get_cursor_screen_pos()
        clicked = ui.invisible_button("picture", ui.ImVec2(w*scale, h*scale))
        if name in self.textures:
            ui.get_window_draw_list().add_image(ui.ImTextureRef(int(self.textures[name])), place,
                                                ui.ImVec2(place.x+w*scale, place.y+h*scale))
        return clicked

    def _episode(self):
        ui = self.ui
        ui.begin_disabled(self.result is not None)
        if ui.button("Continue" if self.paused else "Pause"):
            self._pause()
        ui.end_disabled()
        for name in self.cameras:
            ui.same_line()
            if ui.radio_button(NAMES.get(name, name), name == self.main):
                self._show(name)
        ui.same_line()
        if ui.button("Reset view"):
            self.view = [0., 0., 1.]
            self.control(view=list(self.view))
        facts = [f"{self.state['time']:.1f} s"] if self.state else []
        if self.paused:
            facts.append("paused")
        elif len(self.rates) > 5 and self.result is None and time.monotonic()-self.rates[-1][0] < 1:
            wall, simulated = (b-a for a, b in zip(self.rates[0], self.rates[-1]))
            facts += [f"{(len(self.rates)-1)/wall:.0f} pictures/s", f"{simulated/wall:.1f}x real time"]
        elif self.state and self.result is None:
            facts.append("waiting for the next command")
        ui.same_line()
        ui.text("  ".join(facts))
        ui.separator()
        ui.text_wrapped(self.task or "No instruction yet")
        if self.result is not None:
            ui.text_wrapped(self.result)
        if self.ends:
            ui.text_disabled(f"Closes in {self.ends-time.monotonic():.0f} s. Click to keep it open")

    def _robot(self):
        ui, state = self.ui, self.state
        if "base" in state:
            ui.text("Speed    {:.2f} m/s, {:.0f} deg/s".format(state["base"][0], np.degrees(state["base"][1])))
        if "gripper" in state:
            ui.text(f"Gripper  {1000*state['gripper']:.0f} mm open")
        if "hand" in state:
            ui.text("Hand     {:.2f}, {:.2f}, {:.2f} m".format(*state["hand"]))

    def _curves(self):
        plot, history = self.plot, list(self.history)
        if len(history) < 2:
            return
        now, when = history[-1]["time"], np.array([s["time"] for s in history])
        charts = []
        if "base" in history[-1]:
            charts.append(("Speed, m/s", [("forward", [s["base"][0] for s in history])], .1))
        if "gripper" in history[-1]:
            charts.append(("Gripper, mm", [("opening", [1000*s["gripper"] for s in history])], 5))
        if "joints" in history[-1]:
            joints = np.degrees([s["joints"] for s in history])
            charts.append(("Joints, °", [(str(i+1), joints[:, i]) for i in range(joints.shape[1])], 5))
        # As many as fit with readable numbers. A larger window shows more.
        free, room = plot.AxisFlags_, self.ui.get_content_region_avail().y
        charts = charts[:max(1, int(room/95))]
        height = max(90., room/max(1, len(charts))-5)
        accent = self.ui.get_style_color_vec4(self.ui.Col_.plot_lines)
        for title, lines, least in charts:
            values = np.concatenate([np.asarray(v, float) for _, v in lines])
            low, high = values.min(), values.max()
            spare = max(least, .1*(high-low))
            if plot.begin_plot(f"{title}##curve", self.ui.ImVec2(-1, height), plot.Flags_.no_legend | plot.Flags_.no_mouse_text
                               | plot.Flags_.no_inputs | plot.Flags_.no_menus):
                plot.setup_axes("", "", free.no_tick_labels | free.no_tick_marks, 0)
                plot.setup_axes_limits(now-HISTORY_S, now, low-spare, high+spare, plot.Cond_.always)
                for name, v in lines:
                    plot.plot_line(name, when, np.ascontiguousarray(v, float),
                                   plot.Spec(line_color=accent) if len(lines) == 1 else plot.Spec())
                plot.end_plot()

    def _log(self):
        ui = self.ui
        for at, kind, text in self.lines:
            ui.text(f"{at:6.1f} ")
            ui.same_line()
            ui.text_wrapped(text)
        if len(self.lines) != self._seen:
            self._seen = len(self.lines)
            ui.set_scroll_here_y(1.)

    def _drive(self):
        ui = self.ui
        _, self.speed = ui.slider_float("##speed", self.speed, .1, 1., "")
        ui.same_line()  # The handle would hide a number on the slider.
        ui.text(f"top speed {self.speed:.1f} m/s")
        self._held = None
        for text, name in (("Open the hand", "open"), ("Close the hand", "close")):
            ui.button(text)
            if ui.is_item_active():
                self._held = name
            ui.same_line()
        ui.new_line()
        for i, (name, what) in enumerate(KEYS):
            if i % 2:
                ui.same_line(230)
            ui.text(f"{name:7} {what}")

    def _wait(self):
        ui = self.ui
        text, part = self.waiting
        if self._window("Starting", .3, .42, .4, .13):
            ui.text(text)
            ui.progress_bar(-ui.get_time() if part is None else part, ui.ImVec2(-1, 0))
            ui.text(f"{time.monotonic()-self.started:.0f} s")
        ui.end()

    def _draw(self):
        ui = self.ui
        if self._size is None:
            self._begin()
        size = tuple(ui.get_main_viewport().size)
        self._resized, self._size = size != self._size, size
        self._read()
        self._inputs()
        if self.ends and (time.monotonic() > self.ends or ui.is_mouse_clicked(0)):
            # A person who clicks is still looking.
            if time.monotonic() > self.ends:
                self._close()
            self.ends = None
        if self.waiting:
            self._wait()
            return
        hint = " (drag to look around, scroll to zoom)" if self.main == "external" else ""
        if self._window(f"Camera: {NAMES.get(self.main, self.main)}{hint}###main", .005, .01, .66, .84):
            self._picture(self.main)
            self._turn()
        ui.end()
        if self._window("Episode", .005, .86, .66, .13):
            self._episode()
        ui.end()
        if self.side:
            if self._window(f"Camera: {NAMES.get(self.side, self.side)}###side", .67, .01, .325, .33) and self._picture(self.side):
                self._show(self.side)
            ui.end()
        top = .35
        if self.driving:
            if self._window("Drive", .67, top, .325, .19):
                self._drive()
            ui.end()
            top += .2
        if self._window("Robot", .67, top, .325, .83-top):
            self._robot()
            self._curves()
        ui.end()
        if self._window("Instructions and commands", .67, .84, .325, .15):
            self._log()
        ui.end()

    def _fonts(self):
        from imgui_bundle import hello_imgui as hello
        import os
        own = self.ui.ImFontConfig()
        own.size_pixels = 13.
        self.ui.get_io().fonts.add_font_default_bitmap(own)
        if base := next((path for path in CJK if os.path.exists(path)), None):
            merged = hello.FontLoadingParams()
            merged.merge_to_last_font, merged.inside_assets = True, False
            hello.load_font(base, 13., merged)

    def _begin(self):
        ui = self.ui
        # The arrow keys drive the robot. They should not walk through the buttons.
        ui.get_io().config_flags = int(ui.ConfigFlags_.nav_enable_gamepad) if self.gamepad else 0
        ui.style_colors_dark()
        style = ui.get_style()
        for color, strength, names in COLORS:
            for name in names.split():
                style.set_color_(getattr(ui.Col_, name), ui.ImVec4(*(int(color[i:i+2], 16)/255 for i in (0, 2, 4)), strength))

    def run(self, title="EmbodiedOSWorld"):
        """Show the panel until the person closes it, or `close` is called."""
        try:
            from imgui_bundle import hello_imgui as hello, imgui, implot
        except ImportError:
            print(f"The window needs imgui-bundle, which is not available for this computer ({sys.platform})", file=sys.stderr)
            return
        self.ui, self.plot = imgui, implot
        self._held, self._seen, self._size = None, 0, None
        implot.create_context()
        self.params = params = hello.RunnerParams()
        params.app_window_params.window_title = title
        params.app_window_params.window_geometry.size = (1360, 820)
        params.imgui_window_params.default_imgui_window_type = hello.DefaultImGuiWindowType.no_default_window
        params.ini_disable = True
        params.fps_idling.enable_idling = False
        params.fps_idling.vsync_to_monitor = False
        params.fps_idling.fps_max = 40.  # Drawing more often takes the GPU from the simulator.
        params.callbacks.load_additional_fonts = self._fonts
        # Hello ImGui puts its own theme over anything that is set before the first picture.
        params.imgui_window_params.tweaked_theme.theme = hello.ImGuiTheme_.imgui_colors_dark
        params.callbacks.show_gui = self._draw
        hello.run(params)
        self.closed = True

    def close(self):
        if params := getattr(self, "params", None):
            params.app_shall_exit = True
