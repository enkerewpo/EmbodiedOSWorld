# Collect data

Any episode can be saved with its camera images, joint positions, commands and score. Use the recordings to see why a system made a decision, or to train a policy.

## Record and browse two episodes

You need [all the robots](setup.md#more-examples). The first command records TIAGo doing a task correctly. The second records a Panda that never moves, so it fails.

```sh
uv run scripts/collect_data.py out/review \
  --robot tiago --task replace --privileged
uv run scripts/collect_data.py out/review \
  --robot panda --task lift_cup --control idle --seed 18
uv run scripts/view_data.py out/review
```

The last command opens a viewer in your browser. Filter episodes by task, robot or result, step through the images, and click a plot to jump to that moment. Point at a depth image to read the distance. `--privileged` saves object positions as well, which adds a 3D view.

## Record your own system

Add `--record-fps` to the worker, then start [your client](connect.md) in a second terminal.

```sh
uv run eow serve episodes/changes.json out/trial --record-fps 10
```

The data goes to `out/trial/recording/`. Recording does not change what your client receives. Use lockstep if you can, because saving many images may be too slow for realtime.

## Drive the robot yourself

One command starts the simulator with an episode and opens a window to drive in. The data is labeled as human control.

```sh
uv run scripts/teleop.py --episode episodes/scenes/street.json
```

For a worker that already runs, pass its address with `--address`.

| Motion | Keyboard | `--gamepad` |
| --- | --- | --- |
| Jog tool along base X/Y/Z, orientation fixed | W/S, A/D, R/F | Left stick, shoulder buttons for Z |
| Open/close | O/C | Lower/right face button |
| Drive/steer | Arrows | Right stick |
| Pause | Space | |
| Quit | Esc, or close the window | |

The large picture follows a robot that moves around. Drag it to look around, scroll to zoom and double-click to go back. Choose another camera above it, or click the small picture. The right side shows the state of the robot and the instructions it received.

The window aims at 30 pictures per second with the `fast` level of Filament. On a MacBook Air with M3 and 16 GB of memory, the street runs at about 28. Set `EOW_RENDER_QUALITY=quality` for softer shadows and fewer pictures.

Add `--gamepad` to use a controller. Stop TIAGo's base before moving its arm. If you quit early, the episode ends without a score.

## Record many scripted episodes

Scripted runs give you successful examples without a model. Each uses the next seed after `--seed`.

```sh
uv run scripts/collect_data.py out/lifts --task lift_cup \
  --seed 10000 --count 20 --randomize all
```

`--randomize all` varies each scene. You can also name single factors, such as `--randomize position yaw`.

| Factor | Uniform draws |
| --- | --- |
| `position` | ±80 mm per axis around (0.46, 0) m. Set `--xy-mm` up to 100. Other objects move to the periphery. |
| `yaw` | ±180° (`--yaw-deg`) around the nearly circular cup |
| `distractors` | Independent 50% presence for mug, bowl and two blocks |
| `lighting` | Intensity 0.7–1.3 and independent RGB gains 0.8–1.2 for diffuse, specular and diffuse headlight |
| `cameras` | Per mount and axis ±4 mm (`--camera-mm`), local XYZ ±2° (`--camera-deg`). Calibration follows pose. |
| `texture` | Oak, planks, tile or marble |

These scripts read the true object positions, so they say nothing about how well a camera-based system would do.

## Keep recordings away from the system you test

A recording contains future instructions, true positions and scoring rules. Do not let a system read recordings of the episodes you will test it on.

Next, [train a policy](training.md) or look up the [file format](data-format.md).
