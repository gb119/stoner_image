"""Palettes for the explicit light and dark appearance settings."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QVBoxLayout,
    QWidget,
)

THEME_MODES = {
    "system": Qt.ColorScheme.Unknown,
    "light": Qt.ColorScheme.Light,
    "dark": Qt.ColorScheme.Dark,
}


class PreferencesDialog(QDialog):
    """Edit the application's theme preference."""

    def __init__(self, theme: str, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.setMinimumWidth(360)
        self.theme = QComboBox()
        for mode in THEME_MODES:
            self.theme.addItem(mode.capitalize(), mode)
        self.theme.setCurrentIndex(self.theme.findData(theme))
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.addRow("&Theme", self.theme)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)
        layout.addLayout(form)
        layout.addWidget(buttons)


def application_palette(dark: bool) -> QPalette:
    """Return a Fusion palette with readable foreground and disabled colours."""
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
        palette.setColor(
            QPalette.ColorGroup.Disabled, role, QColor("#8d99aa" if dark else "#687587")
        )
    return palette
