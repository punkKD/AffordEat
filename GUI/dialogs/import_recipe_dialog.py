import html
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)

from GUI.components.background_task import BackgroundTask
from GUI.components.flow_layout import FlowLayout
from GUI.components.recipe_view import clear_layout
from Recipes.recipe_import import MAX_IMAGES
from GUI.styles.apply_theme import apply_theme


# a recipe website's link, pasted text (e.g. a video's caption) or screenshots -> a draft
# for the editor. Links and text are read free; "Read it with AI" (1 AI call) is offered
# only when that fails. Screenshots are always read by AI: 1 call for all of them.
# After Accept, .draft is the draft (Recipes/recipe_import.py)
class ImportRecipeDialog(QDialog):
    def __init__(self, importer, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import a recipe")
        self.resize(620, 520)
        self._importer = importer
        self._task = None
        self.draft = None
        self.shots = []              # the chosen screenshots' file paths

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        heading = QLabel("Import a recipe")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        intro = QLabel("From a recipe website, text you copied (such as a video's caption) "
                       "or screenshots. You check it in the editor before it's saved.")
        intro.setObjectName("questionDescription")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        tabs = QHBoxLayout()
        self.link_tab = QPushButton("Link")
        self.text_tab = QPushButton("Paste text")
        self.shots_tab = QPushButton("Screenshots")
        for index, button in enumerate((self.link_tab, self.text_tab, self.shots_tab)):
            button.setObjectName("choiceChip")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, i=index: self._show(i))
            tabs.addWidget(button)
        tabs.addStretch()
        layout.addLayout(tabs)

        self._pages = QStackedWidget()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://... a recipe page")
        link_hint = QLabel("Recipe websites work best. Video links (YouTube, TikTok, "
                           "Instagram) can't be read yet: copy the caption or description "
                           "and paste it as text.")
        link_hint.setObjectName("questionDescription")
        link_hint.setWordWrap(True)
        page = QWidget()
        link_page = QVBoxLayout(page)
        link_page.setContentsMargins(0, 0, 0, 0)
        link_page.addWidget(self.url_input)
        link_page.addWidget(link_hint)
        link_page.addStretch()
        self._pages.addWidget(page)
        self.text_input = QPlainTextEdit()
        self.text_input.setObjectName("notesInput")
        self.text_input.setPlaceholderText("Paste the recipe's name, ingredients and steps")
        self._pages.addWidget(self.text_input)

        page = QWidget()
        shots_page = QVBoxLayout(page)
        shots_page.setContentsMargins(0, 0, 0, 0)
        shots_hint = QLabel(
            f"Screenshots of a recipe, e.g. from a video or an app. Up to {MAX_IMAGES}, read "
            "together in <b>1 AI call</b>." if importer.images_available else
            "Reading screenshots needs an image AI key, the same one Scan Items uses "
            "(e.g. GEMINI_API_KEY in .env).")
        shots_hint.setObjectName("questionDescription")
        shots_hint.setWordWrap(True)
        shots_page.addWidget(shots_hint)
        self._thumbs = FlowLayout(spacing=8)
        shots_page.addLayout(self._thumbs)
        choose_row = QHBoxLayout()
        self.choose_button = QPushButton("Choose screenshots…")
        self.choose_button.setObjectName("secondaryButton")
        self.choose_button.clicked.connect(self._choose)
        self.choose_button.setEnabled(importer.images_available)
        choose_row.addWidget(self.choose_button)
        self.clear_shots_button = QPushButton("Clear")
        self.clear_shots_button.setObjectName("linkButton")
        self.clear_shots_button.clicked.connect(lambda: self._set_shots([]))
        choose_row.addWidget(self.clear_shots_button)
        choose_row.addStretch()
        shots_page.addLayout(choose_row)
        shots_page.addStretch()
        self._pages.addWidget(page)
        layout.addWidget(self._pages, 1)

        self.message = QLabel()
        self.message.setObjectName("fieldError")
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.RichText)
        self.message.hide()
        layout.addWidget(self.message)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.ai_button = QPushButton("Read it with AI · 1 AI call")
        self.ai_button.setObjectName("secondaryButton")
        self.ai_button.setToolTip("Uses one AI call to read the recipe")
        self.ai_button.clicked.connect(lambda: self._read(True))
        self.ai_button.hide()
        buttons.addWidget(self.ai_button)
        self.read_button = QPushButton("Read recipe · no AI")
        self.read_button.setObjectName("greenButton")
        self.read_button.clicked.connect(lambda: self._read(False))
        buttons.addWidget(self.read_button)
        layout.addLayout(buttons)
        self._show(0)
        apply_theme(self)

    def _show(self, index):
        self._pages.setCurrentIndex(index)
        self.link_tab.setChecked(index == 0)
        self.text_tab.setChecked(index == 1)
        self.shots_tab.setChecked(index == 2)
        self.ai_button.hide()
        self.message.hide()
        self._finish()

    # ---------- screenshots ----------

    def _choose(self):
        files, _filter = QFileDialog.getOpenFileNames(
            self, "Choose screenshots", "", "Pictures (*.png *.jpg *.jpeg *.webp)")
        if files:
            self._set_shots((self.shots + files)[:MAX_IMAGES])

    def _set_shots(self, files):
        self.shots = list(files)
        clear_layout(self._thumbs)
        for path in self.shots:
            thumb = QLabel()
            thumb.setObjectName("shotThumb")
            pixmap = QPixmap(path)
            if not pixmap.isNull():
                thumb.setPixmap(pixmap.scaled(84, 150, Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation))
            thumb.setToolTip(Path(path).name)
            self._thumbs.addWidget(thumb)
        self.choose_button.setText("+ Add more" if self.shots else "Choose screenshots…")
        self.choose_button.setEnabled(self._importer.images_available
                                      and len(self.shots) < MAX_IMAGES)
        self._finish()

    def _source(self):
        if self._pages.currentIndex() == 0:
            return {"url": self.url_input.text().strip()}
        return {"text": self.text_input.toPlainText()}

    def _read(self, use_ai):
        if self._pages.currentIndex() == 2:
            self._read_shots()
            return
        source = self._source()
        if not any(str(value).strip() for value in source.values()):
            self._say("Paste a link or the recipe's text first.")
            return
        work = self._importer.read_with_ai if use_ai else self._importer.read
        self.read_button.setEnabled(False)
        self.ai_button.setEnabled(False)
        self.read_button.setText("Reading…")
        self.message.hide()
        self._task = BackgroundTask(lambda: work(**source), self)
        self._task.done.connect(self._read_done)
        self._task.failed.connect(self._failed)
        self._task.start()

    def _read_shots(self):
        files = list(self.shots)
        self.read_button.setEnabled(False)
        self.read_button.setText("Reading… this takes a moment")
        self.message.hide()
        self._task = BackgroundTask(
            lambda: self._importer.read_images([Path(f).read_bytes() for f in files]), self)
        self._task.done.connect(self._read_done)
        self._task.failed.connect(self._failed)
        self._task.start()

    def _finish(self):
        self.ai_button.setEnabled(True)
        if self._pages.currentIndex() == 2:
            count = len(self.shots)
            self.read_button.setText(f"Read {count} screenshots with AI · 1 AI call"
                                     if count > 1 else "Read screenshot with AI · 1 AI call")
            self.read_button.setEnabled(bool(count) and self._importer.images_available)
            self.clear_shots_button.setVisible(bool(count))
        else:
            self.read_button.setEnabled(True)
            self.read_button.setText("Read recipe · no AI")

    def _read_done(self, result):
        self._finish()
        if result.draft is not None:
            self.draft = result.draft
            self.accept()
            return
        self._say(result.message + (" The AI can try to read it (1 AI call)."
                                    if result.can_use_ai else
                                    " Try clearer screenshots." if self._pages.currentIndex() == 2
                                    else " Try pasting just the ingredients and steps."))
        self.ai_button.setVisible(result.can_use_ai)

    def _failed(self, message):
        self._finish()
        self._say(message)

    def _say(self, text):
        self.message.setText(html.escape(text))
        self.message.show()
