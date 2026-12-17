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

    def _picture(self, name, width, height, label):
        """The picture as large as the place allows. Returns whether it was clicked."""
        ui = self.ui
        corner, (_, w, h) = ui.get_cursor_screen_pos(), self.pictures.get(name, (None, 4, 3))
        scale = min(width/w, height/h)
        size = ui.ImVec2(w*scale, h*scale)
        place = ui.ImVec2(corner.x+(width-size.x)/2, corner.y+(height-size.y)/2)
        paint = ui.get_window_draw_list()
        paint.add_rect_filled(corner, ui.ImVec2(corner.x+width, corner.y+height), ui.get_color_u32((.03, .035, .04, 1)), 6)
        if name in self.textures:
            paint.add_image_rounded(ui.ImTextureRef(int(self.textures[name])), place,
                                    ui.ImVec2(place.x+size.x, place.y+size.y), ui.ImVec2(0, 0), ui.ImVec2(1, 1),
                                    ui.get_color_u32((1, 1, 1, 1)), 6)
        clicked = ui.invisible_button("picture "+name, ui.ImVec2(width, height))
        text = NAMES.get(name, name)+label
        room = ui.calc_text_size(text)
        paint.add_rect_filled(ui.ImVec2(place.x+10, place.y+10), ui.ImVec2(place.x+26+room.x, place.y+18+room.y),
                              ui.get_color_u32((0, 0, 0, .55)), 5)
        paint.add_text(ui.ImVec2(place.x+18, place.y+14), ui.get_color_u32((1, 1, 1, .95)), text)
        return clicked

    def _head(self, text):
        ui = self.ui
        ui.dummy(ui.ImVec2(0, 4))
        ui.push_font(self.bold, 0)
        ui.text_colored(MUTED, text.upper())
        ui.pop_font()

    def _bar(self):
        ui, icons = self.ui, self.icons
        ui.begin_disabled(self.result is not None or self.waiting is not None)
        label = f"{icons.ICON_FA_PLAY}  Go on" if self.paused else f"{icons.ICON_FA_PAUSE}  Pause"
        if ui.button(label+"###pause", ui.ImVec2(100, 0)):
            self._pause()
        ui.end_disabled()
        ui.same_line(0, 16)
        for name in self.cameras:
            chosen = name == self.main
            if chosen:
                ui.push_style_color(ui.Col_.button, ACCENT)
            if ui.button(NAMES.get(name, name)):
                self._show(name)
            if chosen:
                ui.pop_style_color()
            ui.same_line(0, 4)
        if self.view != [0., 0., 1.]:
            ui.same_line(0, 16)
            if ui.button(f"{icons.ICON_FA_ROTATE_LEFT}  Reset view"):
                self.view = [0., 0., 1.]
                self.control(view=list(self.view))
        facts = []
        if self.state:
            facts.append(f"{self.state['time']:.1f} s")
        if len(self.rates) > 5 and not self.paused and self.result is None and time.monotonic()-self.rates[-1][0] < 1:
            wall, simulated = (b-a for a, b in zip(self.rates[0], self.rates[-1]))
            facts += [f"{(len(self.rates)-1)/wall:.0f} pictures/s", f"{simulated/wall:.1f}x real time"]
        elif self.paused:
            facts.append("paused")
        elif self.state and self.result is None:
            facts.append("waiting for the next command")
        text = "    ".join(facts)
        ui.same_line(max(ui.get_cursor_pos_x(), ui.get_window_width()-ui.calc_text_size(text).x-16))
        ui.align_text_to_frame_padding()
        ui.text_colored(MUTED, text)

    def _robot(self):
        ui, state = self.ui, self.state
        rows = []
        if "base" in state:
            rows.append(("Speed", "{:.2f} m/s, {:.0f} °/s".format(state["base"][0], np.degrees(state["base"][1]))))
        if "gripper" in state:
            rows.append(("Gripper", f"{1000*state['gripper']:.0f} mm open"))
        if "hand" in state:
            rows.append(("Hand", "{:.2f}, {:.2f}, {:.2f} m".format(*state["hand"])))
        if rows and ui.begin_table("robot", 2):
            ui.table_setup_column("name", ui.TableColumnFlags_.width_fixed, 80)
            ui.table_setup_column("value")
            for name, value in rows:
                ui.table_next_row()
                ui.table_next_column()
                ui.text_colored(MUTED, name)
                ui.table_next_column()
                ui.text(value)
            ui.end_table()

    def _curves(self, room):
        """At most `room` of them."""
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
        free = plot.AxisFlags_
        for title, lines, least in charts[:max(0, room)]:
            values = np.concatenate([np.asarray(v, float) for _, v in lines])
            low, high = values.min(), values.max()
            spare = max(least, .1*(high-low))
            if plot.begin_plot(f"{title}##curve", self.ui.ImVec2(-1, 112), plot.Flags_.no_legend | plot.Flags_.no_mouse_text
                               | plot.Flags_.no_inputs | plot.Flags_.no_menus):
                plot.setup_axes("", "", free.no_tick_labels | free.no_tick_marks, 0)
                plot.setup_axes_limits(now-HISTORY_S, now, low-spare, high+spare, plot.Cond_.always)
                for name, v in lines:
                    plot.plot_line(name, when, np.ascontiguousarray(v, float), plot.Spec(line_weight=2.))
                plot.end_plot()

    def _log(self):
        ui = self.ui
        height = max(90., ui.get_content_region_avail().y)
        if ui.begin_child("log", ui.ImVec2(0, height)):
            for at, kind, text in self.lines:
                ui.text_colored(MUTED, f"{at:6.1f}")
                ui.same_line(52)
                ui.push_text_wrap_pos(0.)
                ui.text_colored(TEXT if kind == "task" else SOFT, text)
                ui.pop_text_wrap_pos()
            if len(self.lines) != self._seen:
                self._seen = len(self.lines)
                ui.set_scroll_here_y(1.)
        ui.end_child()

    def _drive(self):
        ui = self.ui
        ui.align_text_to_frame_padding()
        ui.text_colored(MUTED, "Top speed")
        ui.same_line(88)
        ui.set_next_item_width(-64)
        _, self.speed = ui.slider_float("##speed", self.speed, .1, 1., "")
        ui.set_item_tooltip("Top speed of the base. The robot may allow less")
        ui.same_line()
        ui.text(f"{self.speed:.1f} m/s")
        self._held = None
        for text, name in (("Open the hand", "open"), ("Close the hand", "close")):
            ui.button(text)
            if ui.is_item_active():
                self._held = name
            ui.same_line()
        ui.new_line()
        if ui.begin_table("keys", 4):
            for i in range(2):
                ui.table_setup_column(f"key {i}", ui.TableColumnFlags_.width_fixed, 46)
                ui.table_setup_column(f"what {i}")
            for name, what in KEYS:
                ui.table_next_column()
                ui.text(name)
                ui.table_next_column()
                ui.text_colored(MUTED, what)
            ui.end_table()

    def _wait(self):
        ui = self.ui
        text, part = self.waiting
        size = ui.get_content_region_avail()
        width, left = min(640., size.x-80), ui.get_cursor_pos_x()
        ui.set_cursor_pos_y(ui.get_cursor_pos_y()+.38*size.y)
        for line, font, scale in ((text, self.bold, 26.), (f"{time.monotonic()-self.started:.0f} s", None, 0.)):
            ui.set_cursor_pos_x(left+(size.x-width)/2)
            ui.push_font(font, scale)
            ui.text_colored(TEXT if font else MUTED, line)
            ui.pop_font()
            if font:
                ui.set_cursor_pos_x(left+(size.x-width)/2)
                ui.progress_bar(-ui.get_time() if part is None else part, ui.ImVec2(width, 8), "")

    def _draw(self):
        ui = self.ui
        self._read()
        self._inputs()
        if self.ends and (time.monotonic() > self.ends or ui.is_mouse_clicked(0)):
            # A person who clicks is still looking.
            if time.monotonic() > self.ends:
                self._close()
            self.ends = None
        self._bar()
        ui.dummy(ui.ImVec2(0, 2))
        if self.waiting:
            self._wait()
            return
        area, side = ui.get_content_region_avail(), 380.
        if ui.begin_child("left", ui.ImVec2(area.x-side-12, 0)):
            room = ui.get_content_region_avail()
            task = self.task or "No instruction yet"
            ui.push_font(self.bold, 18.)
            foot = ui.calc_text_size(task, wrap_width=room.x).y+20.
            ui.pop_font()
            if not self.driving or self.result is not None:
                foot += 48.  # for the result, also before it is there, so that the picture keeps its size
            hint = "    drag to look around, scroll to zoom" if self.main == "external" else ""
            self._picture(self.main, room.x, room.y-foot, hint)
            self._turn()
            ui.dummy(ui.ImVec2(0, 2))
            ui.push_font(self.bold, 18.)
            if self.result is not None:
                ui.text_colored(GOOD if self.result.startswith("PASS") else TEXT, self.result)
            ui.push_text_wrap_pos(0.)
            ui.text(task)
            ui.pop_text_wrap_pos()
            ui.pop_font()
            if self.ends:
                ui.text_colored(MUTED, f"Closes in {self.ends-time.monotonic():.0f} s. Click to keep it open")
        ui.end_child()
        ui.same_line(0, 12)
        if ui.begin_child("right", ui.ImVec2(side, 0)):
            if self.side and self._picture(self.side, side, .75*side*.8, ""):
                self._show(self.side)
            if self.driving:
                self._head("Drive")
                self._drive()
            self._head("Robot")
            self._robot()
            self._curves(int((ui.get_content_region_avail().y-100)/118))
            self._head("Instructions and commands")
            self._log()
        ui.end_child()

    def _fonts(self):
        from imgui_bundle import hello_imgui as hello
        import os
        base = next((path for path in CJK if os.path.exists(path)), None)
        for weight in ("Regular", "Bold"):
            font = hello.load_font(f"fonts/Roboto/Roboto-{weight}.ttf", 15.)
            merged = hello.FontLoadingParams()
            merged.merge_to_last_font = True
            hello.load_font("fonts/Font_Awesome_6_Free-Solid-900.otf", 13., merged)
            if base:
                merged = hello.FontLoadingParams()
                merged.merge_to_last_font, merged.inside_assets = True, False
                hello.load_font(base, 15., merged)
            if weight == "Bold":
                self.bold = font

    def _style(self):
        ui = self.ui
        ui.style_colors_dark()
        style = ui.get_style()
        style.window_padding, style.frame_padding = ui.ImVec2(16, 12), ui.ImVec2(12, 6)
        style.frame_rounding = style.child_rounding = style.grab_rounding = 6.
        style.item_spacing, style.scrollbar_size = ui.ImVec2(8, 6), 10.
        style.window_border_size = 0.
        for name, color in dict(window_bg=(.075, .082, .094, 1), button=(.16, .175, .2, 1), button_hovered=(.22, .24, .28, 1),
                                button_active=ACCENT, frame_bg=(.14, .15, .175, 1), frame_bg_hovered=(.18, .195, .225, 1),
                                frame_bg_active=(.2, .22, .25, 1), slider_grab=ACCENT, slider_grab_active=ACCENT,
                                plot_histogram=ACCENT, text=TEXT).items():
            style.set_color_(getattr(ui.Col_, name), ui.ImVec4(*color))

    def run(self, title="EmbodiedOSWorld"):
        """Show the panel until the person closes it, or `close` is called."""
        try:
            from imgui_bundle import hello_imgui as hello, icons_fontawesome_6, imgui, implot
        except ImportError:
            print(f"The window needs imgui-bundle, which is not available for this computer ({sys.platform})", file=sys.stderr)
            return
        self.ui, self.plot, self.icons = imgui, implot, icons_fontawesome_6
        self._held, self._seen = None, 0
        implot.create_context()
        self.params = params = hello.RunnerParams()
        params.app_window_params.window_title = title
        params.app_window_params.window_geometry.size = (1360, 820)
        params.imgui_window_params.show_menu_bar = False
        params.ini_disable = True
        params.fps_idling.enable_idling = False
        params.fps_idling.vsync_to_monitor = False
        params.fps_idling.fps_max = 40.  # Drawing more often takes the GPU from the simulator.
        params.callbacks.load_additional_fonts = self._fonts
        params.callbacks.setup_imgui_style = self._style
        params.callbacks.show_gui = self._draw
        if self.gamepad:
            params.callbacks.post_init = lambda: setattr(
                imgui.get_io(), "config_flags", imgui.get_io().config_flags | imgui.ConfigFlags_.nav_enable_gamepad)
        hello.run(params)
        self.closed = True

    def close(self):
        if params := getattr(self, "params", None):
            params.app_shall_exit = True


ACCENT, GOOD = (.2, .47, .96, 1.), (.35, .8, .45, 1.)
TEXT, SOFT, MUTED = (.93, .94, .96, 1.), (.72, .75, .8, 1.), (.52, .56, .62, 1.)
