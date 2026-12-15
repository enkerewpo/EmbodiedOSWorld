# Episodes

An episode is the script of one test. It names the scene, the robot and how long the test lasts, says at which moment the user says what, and points to the BDDL goal that decides the score.

| File | What happens |
| --- | --- |
| [`changes.json`](changes.json) | Panda lifts a cup while orders change and a camera fails. `./quickstart` runs this one |
| [`pour.json`](pour.json) | Panda pours water from a glass into a bowl |
| [`scenes/apartment.json`](scenes/apartment.json) | Apartment: put the yellow cube into the blue bowl |
| [`scenes/patio.json`](scenes/patio.json) | Patio: set the green mug beside the blue bowl |
| [`scenes/street.json`](scenes/street.json) | TIAGo on the crosswalk, with an hour of simulated time to [drive it yourself](../docs/setup.md#watch-it-live) |
| [`scenes/connected.json`](scenes/connected.json) | TIAGo carries a cube out to the patio and comes back |
| [`scoreboard/`](scoreboard) | The frozen standard test of the [scoreboard](../docs/scoreboard.md): nine tasks, each as planned, with a change of plans and with a failing device |

The important fields, in the order of the file:

| Field | Meaning |
| --- | --- |
| `scene`, `robot` | Where the test happens and with which robot |
| `end_tick` | Length of the test in milliseconds of simulated time |
| `camera_ticks`, `pose_ticks` | Milliseconds between two pictures, and between two poses in the recording. A long test needs less space with a larger `pose_ticks`. Without it, every millisecond is stored |
| `lidar` | The 3D lidar on a robot with a base: `16-ring`, the default, or `mid360` for the Livox Mid-360 |
| `events` | What the user says, and which device fails, at which `tick` |
| `checks` | The BDDL goal for each order. The goal must stay true for `hold_ticks` |

[Instructions and faults](../docs/events.md) explains the events, and [Tasks and scoring](../docs/tasks.md) the goals.
