"""Artwork paths and display sizes for the supplied image assets."""

from pathlib import Path

from .config import ENEMY_KINDS
from .endless import GIANT_SIZE

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets"
NEW_IMAGE_DIR = ASSET_DIR / "images(new)"

# Full-screen menu art is separate from the sprites rebuilt for each world zoom.
TITLE_BACKGROUND = NEW_IMAGE_DIR / "title_sunset.png"

# All runtime artwork is kept together in assets/images(new).
ARTWORK_FILES = {
    "vending_machine": NEW_IMAGE_DIR / "vending_machine.png",
    "snack": NEW_IMAGE_DIR / "snack.png",
    "field1": NEW_IMAGE_DIR / "field1_bg.png",
    "field2": NEW_IMAGE_DIR / "field2_bg.png",
    "auditorium_logo": NEW_IMAGE_DIR / "auditorium_pixel.png",
    "defender": NEW_IMAGE_DIR / "NaiFrog.png",
    "defender_melee": NEW_IMAGE_DIR / "Naifrog_fight.png",
    "small_frog": NEW_IMAGE_DIR / "NaiFrog.png",
    "bear": NEW_IMAGE_DIR / "Bear.png",
    "small_bear": NEW_IMAGE_DIR / "small_bear.png",
    "niulai": NEW_IMAGE_DIR / "Niulai.png",
    "nailong": NEW_IMAGE_DIR / "nailong.png",
    "naimouse": NEW_IMAGE_DIR / "naimouse.png",
    "milk_egg": NEW_IMAGE_DIR / "naiEgg.png",
    "boss": NEW_IMAGE_DIR / "TungtungtungSahur.png",
    "shark": NEW_IMAGE_DIR / "Tralalero Tralala.png",
    "shark_dash_wake": NEW_IMAGE_DIR / "shark-dash-wake.png",
    "shark_tidal_geyser": NEW_IMAGE_DIR / "shark-tidal-geyser.png",
    "shark_dash_warning": NEW_IMAGE_DIR / "shark-dash-warning.png",
    "shark_geyser_warning": NEW_IMAGE_DIR / "shark-geyser-warning.png",
    "traffic_light": NEW_IMAGE_DIR / "Traffic_light.png",
    "wall": NEW_IMAGE_DIR / "wall-pixel.png",
    "lake": NEW_IMAGE_DIR / "cheng-kung-lake-blue.png",
    "dog": NEW_IMAGE_DIR / "dog.png",
    "bark": NEW_IMAGE_DIR / "bark.png",
    "exclamation_mark": NEW_IMAGE_DIR / "exclamation_mark.png",
    "egg_launcher": NEW_IMAGE_DIR / "naiEgg_launcher.png",
    "egg": NEW_IMAGE_DIR / "naiEgg.png",
}

SPRITE_SIZES = {
    "vending_machine": (41, 68),
    "snack": (19, 22),
    "field1": (810, 553),
    "field2": (810, 553),
    "auditorium_logo": (126, 84),
    "defender": (42, 84),
    "defender_melee": (66, 74),
    "small_frog": (20, 39),
    "bear": (42, 61),
    "small_bear": (42, 56),
    "niulai": (56, 56),
    "nailong": (36, 48),
    "naimouse": (38, 52),
    "milk_egg": (26, 32),
    "boss": (104, 140),
    "shark": (125, 100),
    "shark_dash_wake": (162, 45),
    "shark_tidal_geyser": (100, 102),
    "shark_dash_warning": (300, 31),
    "shark_geyser_warning": (124, 120),
    "traffic_light": (24, 58),
    "wall": (80, 42),
    "lake": (64, 42),
    "dog": (42, 50),
    "bark": (34, 34),
    "exclamation_mark": (22, 22),
    "egg_launcher": (52, 46),
    "egg": (19, 21),
}

# Reuse the same source image at both sizes in each renderer.
for kind in ENEMY_KINDS:
    if not kind.boss:
        name = f"giant_{kind.artwork}"
        ARTWORK_FILES[name] = ARTWORK_FILES[kind.artwork]
        SPRITE_SIZES[name] = tuple(round(side * GIANT_SIZE) for side in SPRITE_SIZES[kind.artwork])

# Align warnings to the visible edge of the decal, above the faint PNG fringe.
SPRITE_CROP_ALPHA = {
    "shark_dash_warning": 30,
    "shark_geyser_warning": 30,
}

# Source boxes trim transparent margins consistently in both renderers.
SPRITE_SOURCE_BOXES = {
    "vending_machine": (74, 60, 951, 1507),
    "snack": (186, 124, 1062, 1147),
    "wall": (45, 69, 1639, 903),
    "defender_melee": (14, 35, 1116, 1282),
    "lake": (100, 74, 1461, 896),
    "naimouse": (88, 31, 366, 413),
    "giant_naimouse": (88, 31, 366, 413),
    "milk_egg": (279, 264, 923, 1076),
}

# Full upgraded sprites share the base sprite's display size and ground anchor.
for base, bounds in {
    "traffic_light": (471, 79, 744, 1132),
    "wall": (27, 58, 1658, 908),
    "lake": (104, 68, 1514, 914),
    "dog": (300, 599, 710, 1413),
    "egg_launcher": (22, 24, 1293, 1188),
    "vending_machine": (85, 70, 940, 1505),
}.items():
    name = f"{base}_lv4"
    ARTWORK_FILES[name] = NEW_IMAGE_DIR / f"{name}.png"
    SPRITE_SIZES[name] = SPRITE_SIZES[base]
    SPRITE_SOURCE_BOXES[name] = bounds

# Tint only the hostile egg, leaving launcher and orbiting eggs unchanged.
MILK_EGG_TINT = (255, 65, 115)
