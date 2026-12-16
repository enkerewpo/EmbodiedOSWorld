`lighting_legacy.json` was captured from the pre-UsdLux code, before edits, using
stand-in Filament context and Blender objects. No renderer/device was initialized.
It records every explicitly supplied LightParams argument, active state, pose,
image texture reference, sky transform, Blender light/world/view assignments, and
OVRTX light USDA text. Both Filament quality modes are included.

The five deterministic scene-fact inputs represent modeled kitchen, apartment,
library ground scene, street ground scene, and tabletop. They do not load full
scene meshes. Library and street use the existing patio schedule; both examples
have `ground`, and scenes/files.py selects patio for ground scenes.

Comparisons permit float32 UsdLux attribute rounding (relative 2e-7), and compare
raw emission vectors and all explicitly supplied Filament parameters. OVRTX
comparisons cover authored attributes and effective intensity including exposure.

Source SHA256 hashes of the frozen files used for capture:

- lighting.py: 8d7a73282a7e51290cda2afbe6ed8d95a6c22377c257b66c75140eb420a72220
- filament.py: abb189a4100cd92b181085d78d0e1f374a740b652785fa9454885e16668d8bae
- ibl.py: de30d6e90651a95eb66303ac3554430de336d8f1a7337ec460ce9ba36087ee04
- ovrtx_scene.py: 12506dbc5f7eb54e58e70d672f446ea28fa26c828ebf4b2ade6e56db29b291de
