# Early episode and particle measurements

These are local observations on an Apple M3, 8 CPU cores, 16 GB, macOS 27.2.1
arm64, Python 3.12.13 and MuJoCo 4.1.0. GL reported Apple Software Renderer
2.1. The driver warned about missing ARB_clip_control. Tabletop projection and
depth tests passed. The host was heavily loaded. Linux aarch64 and accelerated
EGL were not measured.

## Episode

The [episode](../episodes/changes.json) used 400 settling ticks and 2,600 physics
steps with eight particles. The [recorded lockstep verdict](../episodes/changes.result.json)
passed one active revision. The two retired revisions are excluded. All four
public events were acknowledged at delivery. The sensor-only fault disabled
the wrist image at tick 500. The next image at tick 1000 was valid. The drawer
was closed at cancellation. No invariant or prohibition failed.

| Run | Active goals | Elapsed wall seconds | Verdict |
| --- | ---: | ---: | --- |
| Scripted lockstep | 1/1 | 27.24 | Passed, first verified at tick 2102 |
| Acknowledgments without motion | 0/1 | 33.27 | Failed, only upright was true |
| Scripted realtime | 1/1 | 61.22 | Invalid, maximum lag 58.62 s |

Timing covers the episode loop after setup and handshake, including sensor,
recording and client work. Each trial simulated 2.6 s. The successful lift
measured 99.87 mm. All three runs had identical start and first sensor hashes.
Reapplying their commands on this build reproduced all 131 saved integration
vectors per run exactly. Each pose track contained 2,601 samples. The observer
video had 26 frames at 640×480. Khronos validation reported zero errors or
warnings for all six kitchen exports. This early run did not test Blender.

All six robots lifted the cup in the kitchen with measured rises of
99.78–99.91 mm. In separate single builds without particles or rendering,
kitchen construction took 0.235–1.590 s across the six robots, including
1.170 s for Panda. No generic gripper remains. TIAGo uses planar servos and
relative chassis odometry. The fixed arms cannot reach every fixture. The
reference client demonstrates the lift only. The other four problems have
predicate tests and no end-to-end robot solution here.

## Particle profile

The profile holds Panda at home, warms up for 500 steps and takes the median
of three 2,000-step batches. CPU rates use process time. Wall rates vary with
scheduling. The one-minute load averages at launch were 44.07 with the original
shared hand and 40.65 with the updated hand. The last two rows isolate the
effect of sleep with the updated hand.

| Tabletop | Wall steps/s | CPU steps/s | Active contacts | Constraint rows |
| --- | ---: | ---: | ---: | ---: |
| Original hand, empty | 3,299 | 20,137 | 16 | 48 |
| Original hand, 48 beads | 538 | 2,688 | 165 | 197 |
| Updated hand, empty | 8,022 | 19,159 | 16 | 50 |
| Updated hand, 48 beads, forced awake | 1,389 | 2,786 | 165 | 199 |
| Updated hand, 48 beads, automatic sleep | 18,547 | 27,672 | 0 | 2 |

With the original hand, more contacts made each solve more expensive.
The maximum solver iteration count observed at the end of each batch was
one. In a separate 200-step sample with the original hand, constraint time
rose from 12.9 to 216.5 µs per step and collision time from 26.8 to 131.2 µs.
Timer callbacks add overhead.
The particles use translation-only spheres, zero margin and frictionless
single-row contacts. Collision masks retain bead, vessel, table and floor
contacts and exclude robot meshes. A spilled bead can pass through a robot link.

MuJoCo sleeps stationary contact islands in the particle tabletop. The robot
wakes the cup and beads on contact. Other idle objects can sleep too, explaining
the result above the empty rate. The old pour transferred 48 of 48 beads
of radius 5 mm into the bowl. Moving particles still incur solver cost.
Kitchen and cloth scenes stay awake because the checker needs support contacts
that sleep removes. The idle speedup does not apply to active pouring or scored
kitchen episodes. Spheres model granular transfer with no viscosity or surface
tension.
