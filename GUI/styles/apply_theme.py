from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette


def apply_theme(widget):
    """Apply the shared UI theme to a page and its child widgets."""
    path = Path(__file__).with_name("theme.qss")
    icons = (Path(__file__).resolve().parent.parent / "assets" / "icons").as_posix()
    widget.setStyleSheet(path.read_text(encoding="utf-8").replace("@ICONS@", icons))


def use_light_mode(app):
    """Keep the app light even when Windows is in dark mode: otherwise anything the
    stylesheet doesn't colour (tab panes, scroll areas, pop-ups, message boxes) turns black."""
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):          # Qt 6.8+
        hints.setColorScheme(Qt.ColorScheme.Light)
    palette = QPalette()
    for role, colour in ((QPalette.ColorRole.Window, "#FFF6D9"),
                         (QPalette.ColorRole.Base, "#FFFFFF"),
                         (QPalette.ColorRole.AlternateBase, "#FFFDF7"),
                         (QPalette.ColorRole.Button, "#FFFFFF"),
                         (QPalette.ColorRole.ToolTipBase, "#FFFFFF"),
                         (QPalette.ColorRole.WindowText, "#1F2937"),
                         (QPalette.ColorRole.Text, "#1F2937"),
                         (QPalette.ColorRole.ButtonText, "#1F2937"),
                         (QPalette.ColorRole.ToolTipText, "#1F2937"),
                         (QPalette.ColorRole.PlaceholderText, "#9CA3AF"),
                         (QPalette.ColorRole.Highlight, "#FFEDD5"),
                         (QPalette.ColorRole.HighlightedText, "#9A3412")):
        palette.setColor(role, QColor(colour))
    app.setPalette(palette)
