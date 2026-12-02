from pathlib import Path


def apply_theme(widget):
    """Apply the shared UI theme to a page and its child widgets."""
    path = Path(__file__).with_name("theme.qss")
    widget.setStyleSheet(path.read_text(encoding="utf-8"))
