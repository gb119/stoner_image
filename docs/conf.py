"""Configure the Stoner Image user guide and its HTML theme."""

import tomllib
from pathlib import Path

from better import better_theme_path

project = "Stoner Image"
author = "Gavin Burnell"
with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as project_file:
    release = tomllib.load(project_file)["project"]["version"]

language = "en"
exclude_patterns = ["_build"]

html_theme = "better"
html_theme_path = [better_theme_path]
html_static_path = ["_static"]
html_css_files = ["custom.css"]
html_title = "Stoner Image user guide"
html_logo = "../src/stoner_image/resources/stoner-image.ico"
html_favicon = html_logo
html_copy_source = False
htmlhelp_basename = "stoner_image"
