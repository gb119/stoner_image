"""Exercise the user guide and About actions through the Help menu."""

from importlib.metadata import version
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from stoner_image import app


def _help_action(window, text):
    """Find an action by its label in the Help menu."""
    menu = next(action.menu() for action in window.menuBar().actions() if action.text() == "&Help")
    return next(action for action in menu.actions() if action.text() == text)


def test_user_guide_opens_the_bundled_chm_on_windows(window, monkeypatch, tmp_path):
    """Use the Windows file association when the offline guide is available."""
    guide = tmp_path / "stoner_image.chm"
    guide.touch()
    launch = Mock()
    browser = Mock()
    monkeypatch.setattr(app, "USER_GUIDE_FILE", guide)
    monkeypatch.setattr(app, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(app.os, "startfile", launch, raising=False)
    monkeypatch.setattr(app.QDesktopServices, "openUrl", browser)

    _help_action(window, "&User Guide").trigger()

    launch.assert_called_once_with(guide)
    browser.assert_not_called()


@pytest.mark.parametrize(("platform", "has_guide"), [("linux", True), ("win32", False), ("win32", True)])
def test_user_guide_falls_back_to_the_published_guide(window, monkeypatch, tmp_path, platform, has_guide):
    """Open the online guide when Windows HTML Help is unavailable."""
    guide = tmp_path / "stoner_image.chm"
    if has_guide:
        guide.touch()
    launch = Mock(side_effect=OSError("No file association"))
    browser = Mock(return_value=True)
    monkeypatch.setattr(app, "USER_GUIDE_FILE", guide)
    monkeypatch.setattr(app, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(app.os, "startfile", launch, raising=False)
    monkeypatch.setattr(app.QDesktopServices, "openUrl", browser)

    _help_action(window, "&User Guide").trigger()

    browser.assert_called_once()
    assert browser.call_args.args[0].toString() == "https://gb119.github.io/stoner_image/index.html"


def test_about_displays_the_installed_version(window, monkeypatch):
    """Read the version from distribution metadata when showing About."""
    about = Mock()
    monkeypatch.setattr(app.QMessageBox, "about", about)

    _help_action(window, "&About Stoner Image").trigger()

    about.assert_called_once_with(window, "About Stoner Image", f"Stoner Image\nVersion {version('stoner-image')}")


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "--pdb"]))
