"""Stage the Windows Start menu metadata and application icon for Conda."""

from pathlib import Path
from shutil import copyfile
from sys import prefix

from stoner_image import APP_ICON

MENU_DIR = Path(prefix) / "Menu"
MENU_DIR.mkdir(exist_ok=True)
METADATA = Path(__file__).with_name("stoner_image.json")
copyfile(METADATA, MENU_DIR / METADATA.name)
copyfile(APP_ICON, MENU_DIR / APP_ICON.name)
