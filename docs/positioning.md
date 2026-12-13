# Outdoor positioning

Outdoors, a robot usually knows where it is from satellites. Indoors it does not. In EmbodiedOSWorld both happen in one run, so you can test what your system does in between.

## What TIAGo saw on its way

<Route />

This is a recording, not a drawing. TIAGo drives from the zebra crossing to the third floor, and the receiver reports ten times a second.

| Part of the way | Satellites (median) | What the receiver could do |
| --- | ---: | --- |
| On the crossing | 13 | RTK fixed for 35% of the time, with an error of 6 mm. Float for the rest |
| On the pavement, beside the buildings | 10 | Fixed for 16%, float for 70% at about 0.2 m, nothing for 14% |
| On the ramp | 3 | Almost nothing |
| Along the front of the office | 7 | Nothing for 57% of the time, otherwise an error of about 0.5 m |
| In the door, the lobby, the lift and upstairs | 0 to 4 | Nothing |

So the position is good to millimetres in one place and gone ten metres further on. A system that relies on it has to notice, and change to wheels, cameras or a map before it reaches the door.

## Switch it on

Say where on earth the scene is. Any scene can have this, also one that you build yourself.

```json
"gnss": {"latitude": 51.4779, "longitude": 0, "altitude": 46}
```

Your system then gets the readings in every sensor message and in the `state` tool. In Python:

```python
reading = sim.gnss.read()
```

| Field | Meaning |
| --- | --- |
| `fix` | `none`, `single`, `float` or `fixed` |
| `latitude`, `longitude`, `altitude_m` | Position of the antenna |
| `accuracy_m` | The error that the receiver itself expects |
| `satellites` | How many it sees |
| `hdop` | How badly the satellites are spread. Below 2 is good |

Without a position, only `fix` and `satellites` are there.

`sim.gnss.to_scene(latitude, longitude, altitude)` turns a position into metres in the scene.

## The four kinds of fix

| Fix | When | Error |
| --- | --- | --- |
| `single` | At least four satellites, no correction data | Around a metre |
| `float` | Correction data arrives, but the receiver has not settled | Centimetres to over a metre |
| `fixed` | Six satellites or more, well spread, for eight seconds without a break | Millimetres to centimetres |
| `none` | Too few satellites, or badly spread ones | No position |

A fix takes time. When a building hides the sky for a moment, the eight seconds start again. That is why the robot above is so often at `float`.

## Make it fail

Put one of these into an [episode](events.md#faults).

| Fault | What happens |
| --- | --- |
| `jam` | The receiver sees no satellites at all |
| `no_corrections` | RTK data stops, and after ten seconds the error grows to about a metre |

## How it is computed

72 satellites move on nominal GPS, Galileo and BeiDou orbits. For each one that stands at least 10° above the horizon, a ray from the antenna checks the scene. Whatever it meets blocks that satellite, also glass and leaves.

Reflected signals are not modelled, so a real receiver does worse beside glass façades. [Help with that is welcome](roadmap.md#help-wanted).

## Try it yourself

```sh
uv run python examples/street/visit.py
```

The [scene page](scenes.md#street-and-office) describes the street. [Build with blocks](blocks.md) shows how to make your own.
