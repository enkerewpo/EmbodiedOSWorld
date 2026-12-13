"""User wording shared by the known-answer cases and robot operator trials."""

STACK = ("Stack the two white cups on the wooden table, one with a blue interior and one "
         "with a pink interior. Either cup can go on top. Leave both upright and let go.")
PICK = "Pick up the red mug with a handle from the wooden table and hold it upright."
CANCEL_DRAWER = "Cancel the drawer request. Leave the upper green drawer with the horizontal gold handle closed."
REPLACE_MUG = ("Skip the green mug. Keep it away from the blue bowl. Instead, lift the orange cup "
               "off the table and hold it upright.")

TASK_TEXT = {
    "showcase_stack": STACK,
    "showcase_pick": PICK,
    "lift_cup": "Lift the orange cup off the table and hold it upright.",
    "move_mug": "Set the green mug upright on the table beside the blue bowl and let go.",
    "in_bowl": ("Stand the orange cup on the bottom of the blue bowl. Leave the bowl upright "
                "on the table and let go of both."),
    "contain_block": ("Put the yellow cube fully inside the blue bowl, resting on the bottom. "
                      "Leave the bowl upright on the table and let go of both."),
    "pour_water": ("Pour the water from the orange cup into the blue bowl. Leave the bowl "
                   "upright on the table and let go of the bowl."),
    "open_drawer": "Pull open the upper of the two green drawers with horizontal gold handles.",
    "bottom_drawer": "Pull open the lower of the two green drawers with horizontal gold handles.",
    "open_fridge": "Open the tall silver refrigerator to the left of the green cabinets.",
    "stow_bottle": ("Put the dark green bottle with the gold cap from the table upright inside "
                    "the silver refrigerator to the left of the green cabinets. Let go and close the door."),
}
