"""Configure the Stoner Image user guide and its HTML theme."""

import tomllib
from pathlib import Path

from better import better_theme_path
from sphinx.application import Sphinx

project = "Stoner Image"
author = "Gavin Burnell"
project_copyright = "2026 University of Leeds"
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


def setup(app: Sphinx) -> None:
    """Register styling for the Windows offline help.

    Args:
        app (Sphinx):
            Sphinx instance building the user guide.
    """
    app.connect("builder-inited", _add_offline_styles)


def _add_offline_styles(app: Sphinx) -> None:
    """Load the offline stylesheet after the builder has been selected.

    Args:
        app (Sphinx):
            Sphinx instance building the user guide.
    """
    if app.builder.name == "htmlhelp":
        app.add_css_file("htmlhelp.css")
