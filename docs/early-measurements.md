# Episode and physics timings

These CPU measurements used a loaded Apple M3 (8 cores, 16 GB), macOS 27.2.1 arm64, Python 3.12.13 and MuJoCo 4.1.0. Apple Software Renderer 2.1 warned about missing ARB_clip_control. Projection and depth tests passed.

## Episode

[Run the episode](first-episode.md) and compare `result.json` with the [recorded verdict](../episodes/changes.result.json). Each run covers 2.6 simulated seconds after 400 settling ticks. Wall time includes sensing, recording and the client after setup and handshake.

| Run | Active goals | Elapsed wall seconds | Verdict |
| --- | ---: | ---: | --- |
| Scripted lockstep | 1/1 | 27.24 | Passed, first verified at tick 2102 |
| Acknowledgments without motion | 0/1 | 33.27 | Failed, only upright was true |
| Scripted realtime | 1/1 | 61.22 | Invalid, maximum lag 58.62 s |

All runs shared start and first sensor hashes. Command replay matched all 131 saved state vectors per run on this build. Each pose track had 2,601 samples and each 640×480 preview had 26 frames. Six glTF exports passed Khronos validation.

## Robot checks

Panda lifted the cup 99.87 mm. See [six-robot kitchen checks](scene-measurements.md#compact-kitchen) for the range across arms.

In [tabletop demos](motion.md#test-all-six-arms), six upright lifts reached 99.8–99.9 mm and placement error was 0.1–0.2 mm. One bead pour transferred all 48 spheres of radius 5 mm.

TIAGo clearance from arm links 2–7 and the open hand to the torso, head and base measured 22.35 mm at reset and 22.31 mm at the folded [PAL endpoint](https://github.com/pal-robotics/tiago_robot/blob/734095ca1844d989c50033833b90c44f6a9264b1/tiago_bringup/config/motions/tiago_motions_general.yaml#L95-L105). The static test excludes the shoulder mount and intermediate motion.

## Particle profile

Panda at home, 500 warmup steps, median of three 2,000-step batches. CPU rates use process time.

| Tabletop | Wall steps/s | CPU steps/s | Active contacts | Constraint rows |
| --- | ---: | ---: | ---: | ---: |
| Original hand, empty | 3,299 | 20,137 | 16 | 48 |
| Original hand, 48 beads | 538 | 2,688 | 165 | 197 |
| Updated hand, empty | 8,022 | 19,159 | 16 | 50 |
| Updated hand, 48 beads, forced awake | 1,389 | 2,786 | 165 | 199 |
| Updated hand, 48 beads, automatic sleep | 18,547 | 27,672 | 0 | 2 |

Sleeping removes idle contacts, including other objects. Moving beads still incur solver cost. Kitchen and cloth stay awake for support checks. Beads exclude robot meshes and approximate granular transfer.
