"""Configure application preferences for Stoner Image.

The module defines the preferences dialog, saved settings and the palettes used
by the explicit light and dark themes.
"""

from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from .units import DEFAULT_LENGTH_UNIT, LENGTH_UNITS, LengthUnit

THEME_MODES = {
    "system": Qt.ColorScheme.Unknown,
    "light": Qt.ColorScheme.Light,
    "dark": Qt.ColorScheme.Dark,
}
FONT_SIZES = range(8, 33)


def font_size_preference(settings: QSettings) -> int:
    """Read the saved font size in points.

    Args:
        settings (QSettings):
            Store from which to read the font size preference.

    Returns:
        (int):
            The saved size, or zero for the system default or an invalid setting.
    """
    try:
        size = settings.value("font_size", 0, type=int)
    except (TypeError, ValueError, OverflowError):
        return 0
    return size if size in FONT_SIZES else 0


def length_unit_preference(settings: QSettings) -> LengthUnit:
    """Read the saved measurement unit, falling back to centimetres.

    Args:
        settings (QSettings):
            Store from which to read the length unit preference.

    Returns:
        (LengthUnit):
            Unit for lengths, scale and derived areas.
    """
    symbol = settings.value("length_unit", DEFAULT_LENGTH_UNIT.symbol, type=str)
    return LENGTH_UNITS.get(symbol, DEFAULT_LENGTH_UNIT)


class PreferencesDialog(QDialog):
    """Edit the application's appearance and measurement preferences.

    Args:
        theme (str):
            Initial theme, one of ``system``, ``light`` or ``dark``.
        parent (QWidget):
            Widget that owns the dialog.

    Keyword Parameters:
        font_size (int):
            Initial size in points, or zero to follow the system font size.
        length_unit (LengthUnit):
            Initial unit of length for calibration and area measurements.

    Attributes:
        theme (QComboBox):
            Theme selector with the theme identifier stored as item data.
        font_size (QComboBox):
            Font size selector with the point size stored as item data.
        length_unit (QComboBox):
            Length unit selector with the unit symbol stored as item data.
    """

    def __init__(
        self, theme: str, parent: QWidget, *, font_size: int = 0, length_unit: LengthUnit = DEFAULT_LENGTH_UNIT
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setMinimumWidth(360)
        self.theme = QComboBox()
        for mode in THEME_MODES:
            self.theme.addItem(mode.capitalize(), mode)
        self.theme.setCurrentIndex(self.theme.findData(theme))
        self.font_size = QComboBox()
        self.font_size.addItem("System default", 0)
        for size in FONT_SIZES:
            self.font_size.addItem(f"{size} pt", size)
        self.font_size.setCurrentIndex(self.font_size.findData(font_size))
        self.length_unit = QComboBox()
        for unit in LENGTH_UNITS.values():
            self.length_unit.addItem(f"{unit.name.capitalize()}s ({unit.symbol})", unit.symbol)
        self.length_unit.setCurrentIndex(self.length_unit.findData(length_unit.symbol))
        restart_notice = QLabel("Restart Stoner Image to apply font size changes.")
        restart_notice.setWordWrap(True)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.addRow("&Theme", self.theme)
        form.addRow("&Font size", self.font_size)
        form.addRow("&Length unit", self.length_unit)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)
        layout.addLayout(form)
        layout.addWidget(restart_notice)
        layout.addWidget(buttons)


def application_palette(dark: bool) -> QPalette:
    """Build a Fusion palette with distinct foreground and disabled colours.

    Args:
        dark (bool):
            Whether to use the dark theme colours.

    Returns:
        (QPalette):
            The requested palette for the application and its widgets.
    """
    roles = QPalette.ColorRole
    palette = QPalette()
    for role, light, night in (
        (roles.Window, "#f5f5f5", "#232629"),
        (roles.WindowText, "#202124", "#f0f0f0"),
        (roles.Base, "#ffffff", "#1b1d20"),
        (roles.AlternateBase, "#f1f3f4", "#2a2d31"),
        (roles.Text, "#202124", "#f0f0f0"),
        (roles.Button, "#e8eaed", "#2d3136"),
        (roles.ButtonText, "#202124", "#f0f0f0"),
        (roles.PlaceholderText, "#526176", "#a1acbc"),
        (roles.ToolTipBase, "#ffffff", "#343e4c"),
        (roles.ToolTipText, "#17212e", "#e5ebf4"),
        (roles.Highlight, "#225e9f", "#94bfff"),
        (roles.HighlightedText, "#ffffff", "#132644"),
        (roles.Link, "#245e9f", "#9fc5ff"),
        (roles.LinkVisited, "#67478e", "#c2a8f1"),
    ):
        palette.setColor(role, QColor(night if dark else light))
    for role in (roles.Text, roles.WindowText, roles.ButtonText, roles.PlaceholderText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#8d99aa" if dark else "#687587"))
    return palette
