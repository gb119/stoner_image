"""Measure thin-film area from microscope images.

The package provides image acquisition, colour adjustment, region selection,
and a Qt application for calibrated area measurements.
"""

from pathlib import Path

APP_ICON = Path(__file__).with_name("resources") / "stoner-image.ico"
APP_USER_MODEL_ID = "Gb119.StonerImage"
