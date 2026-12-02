import html
import sqlite3

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QVBoxLayout,
    QWidget,
)

from GUI.components.flow_layout import FlowLayout
from GUI.components.recipe_badges import icon_pixmap
from GUI.components.recipe_view import clear_layout
from GUI.styles.apply_theme import apply_theme
from GUI.components.loading_panel import APPLIANCE_MESSAGES, LoadingPanel
from GUI.workers.task_worker import TaskWorker
from Kitchen import features as feature_list
from Kitchen.appliance import Appliance
from Kitchen.appliance_lookup import ApplianceNotFoundError
from Profile import cooking_preferences
from Profile.cooking_preferences import CookingPreferences
from Profile.user_profile import UserProfile

SOURCE_TAGS = {
    "web": ("✓ Checked online", "verifiedTag"),
    "ai": ("Not verified online", "unverifiedTag"),
    "default": ("Typical features", "kindTag"),
    "manual": ("Added by you", "kindTag"),
}


# My Kitchen: what the user can cook with. Quick appliance picks, other equipment they
# add themselves, exact models (looked up online once, then saved) with their ranked
# features, and their cooking skill. Every meal plan uses all of it
class KitchenPage(QWidget):
    navigate = Signal(str)

    def __init__(self, profile_store, appliance_store, appliance_lookup=None):
        super().__init__()
        self.setObjectName("kitchenPage")
        self._profiles = profile_store
        self._store = appliance_store
        self._lookup = appliance_lookup
        self._profile = UserProfile()
        self._worker = None
        self._found = None                  # the appliance being reviewed before adding
        self.quick_buttons = {}
        self.skill_buttons = {}
        self.kind_buttons = {}
        self.feature_buttons = {}           # feature -> (button, tier)

        scroll = QScrollArea()
        scroll.setObjectName("profileScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(scroll, 1)
        footer = QFrame()
        footer.setObjectName("statusBar")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(32, 10, 32, 10)
        self.status_label = QLabel("Changes are saved automatically.")
        self.status_label.setObjectName("savedStatus")
        footer_layout.addWidget(self.status_label)
        outer.addWidget(footer)

        content = QWidget()
        content.setObjectName("profileContent")
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)
        title = QLabel("My Kitchen")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        subtitle = QLabel("What you cook with and how confident you feel. Every meal plan "
                          "only suggests recipes your kitchen can make.")
        subtitle.setObjectName("subtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        layout.addWidget(self._build_quick_card())
        layout.addWidget(self._build_model_card())
        layout.addWidget(self._build_list_card())
        layout.addWidget(self._build_skill_card())
        layout.addStretch()
        apply_theme(self)
        self.refresh()

    # ---------- building the page ----------

    @staticmethod
    def _card(title, description):
        card = QFrame()
        card.setObjectName("dashboardCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)
        heading = QLabel(title)
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        text = QLabel(description)
        text.setObjectName("questionDescription")
        text.setWordWrap(True)
        layout.addWidget(text)
        return card, layout

    @staticmethod
    def _chip(text, icon_name=None, object_name="choiceChip"):
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setCheckable(object_name == "choiceChip")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        if icon_name:
            button.setIcon(QIcon(icon_pixmap(icon_name, 20)))
            button.setIconSize(QSize(20, 20))
        return button

    @staticmethod
    def _combo(placeholder):
        combo = QComboBox()
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        combo.lineEdit().setPlaceholderText(placeholder)
        combo.lineEdit().setMaxLength(40)
        combo.setMinimumWidth(160)
        return combo

    @staticmethod
    def _set_items(combo, items):
        text = combo.currentText()
        with QSignalBlocker(combo):
            combo.clear()
            combo.addItems(items)
            combo.setCurrentIndex(-1)
            combo.setEditText(text)

    @staticmethod
    def _set_invalid(widget, invalid):
        if bool(widget.property("invalid")) == invalid:
            return
        widget.setProperty("invalid", invalid)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        if isinstance(widget, QComboBox):
            widget.lineEdit().style().unpolish(widget.lineEdit())
            widget.lineEdit().style().polish(widget.lineEdit())

    def _brand_text(self):
        return " ".join(self.brand_input.currentText().split())

    def _model_text(self):
        return " ".join(self.model_input.currentText().split())

    def _brand_changed(self, _text):
        try:
            models = self._store.models(self._brand_text()) if self._brand_text() else []
        except sqlite3.Error:
            models = []
        self._set_items(self.model_input, models)

    def _refresh_suggestions(self):
        try:
            self._set_items(self.brand_input, self._store.brands())
        except sqlite3.Error:
            pass
        self._brand_changed(None)

    @staticmethod
    def _group_label(text):
        label = QLabel(text)
        label.setObjectName("groupLabel")
        return label

    def _build_quick_card(self):
        card, layout = self._card(
            "Appliances you have",
            "Tap the ones in your kitchen. Leave all unselected to allow any appliance.")
        row = FlowLayout(spacing=10)
        for key, (name, _words) in cooking_preferences.APPLIANCES.items():
            button = self._chip(name)
            button.clicked.connect(lambda _checked: self._save_cooking("Appliances saved."))
            self.quick_buttons[key] = button
            row.addWidget(button)
        self.add_other_button = self._chip("+ Add other equipment", object_name="addChip")
        self.add_other_button.setToolTip("e.g. bread maker, mortar and pestle, sous-vide stick")
        self.add_other_button.clicked.connect(self._open_other_form)
        row.addWidget(self.add_other_button)
        layout.addLayout(row)

        self.other_form = QFrame()
        self.other_form.setObjectName("customForm")
        form = QHBoxLayout(self.other_form)
        form.setContentsMargins(14, 12, 14, 12)
        self.other_input = QLineEdit()
        self.other_input.setPlaceholderText("e.g. bread maker, mortar and pestle, sous-vide stick")
        self.other_input.setMaxLength(40)
        self.other_input.returnPressed.connect(self._add_other)
        form.addWidget(self.other_input, 1)
        add = QPushButton("Add")
        add.setObjectName("greenButton")
        add.clicked.connect(self._add_other)
        form.addWidget(add)
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(lambda: self.other_form.hide())
        form.addWidget(cancel)
        self.other_form.hide()
        layout.addWidget(self.other_form)
        return card

    def _build_model_card(self):
        card, layout = self._card(
            "Add an exact model (optional)",
            "Type the brand and model so recipes use what it can really do, e.g. a "
            "convection microwave that also bakes. Each model is looked up online once "
            "(one AI call) and saved, so it's free from then on.")
        layout.addWidget(self._group_label("Type of appliance *"))
        # the chips sit in a frame so a missing choice can be outlined in red
        self.kind_picker = QFrame()
        self.kind_picker.setObjectName("kindPicker")
        row = FlowLayout(self.kind_picker, spacing=8)
        row.setContentsMargins(6, 6, 6, 6)
        for kind, name in feature_list.KINDS.items():
            if kind == "other":
                continue
            button = self._chip(name)
            button.clicked.connect(lambda _checked, k=kind: self._pick_kind(k))
            self.kind_buttons[kind] = button
            row.addWidget(button)
        layout.addWidget(self.kind_picker)

        fields = QHBoxLayout()
        fields.setSpacing(10)
        # editable drop-downs: type anything, or pick a brand/model looked up before
        # (picking a saved model costs no AI call)
        self.brand_input = self._combo("Brand, e.g. Panasonic")
        self.brand_input.currentTextChanged.connect(self._brand_changed)
        self.model_input = self._combo("Model *, e.g. NN-CD87")
        self.model_input.currentTextChanged.connect(self._model_changed)
        self.model_input.lineEdit().returnPressed.connect(self.look_up)
        fields.addWidget(self.brand_input, 1)
        fields.addWidget(self.model_input, 1)
        self.look_up_button = QPushButton("Look up features")
        self.look_up_button.setObjectName("greenButton")
        self.look_up_button.clicked.connect(self.look_up)
        fields.addWidget(self.look_up_button)
        layout.addLayout(fields)
        hint = QLabel("* Required. The model number is usually on a sticker at the back or "
                      "bottom. Models in the drop-down were looked up before, so they're free.")
        hint.setObjectName("questionDescription")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.field_error = QLabel()
        self.field_error.setObjectName("fieldError")
        self.field_error.setWordWrap(True)
        self.field_error.hide()
        layout.addWidget(self.field_error)
        self.lookup_status = QLabel()
        self.lookup_status.setObjectName("itemSummary")
        self.lookup_status.setWordWrap(True)
        self.lookup_status.hide()
        layout.addWidget(self.lookup_status)
        self.lookup_loading = LoadingPanel()
        layout.addWidget(self.lookup_loading)
        self.manual_button = QPushButton("Add it anyway and choose its features myself")
        self.manual_button.setObjectName("linkButton")
        self.manual_button.clicked.connect(self._add_manually)
        self.manual_button.hide()
        layout.addWidget(self.manual_button, alignment=Qt.AlignmentFlag.AlignLeft)

        # several appliances matched: the user picks theirs
        self.choices = QFrame()
        self.choices.setObjectName("customForm")
        self.choices_layout = QVBoxLayout(self.choices)
        self.choices_layout.setContentsMargins(16, 14, 16, 14)
        self.choices_layout.setSpacing(8)
        self.choices.hide()
        layout.addWidget(self.choices)

        # the result, to check (and change) before adding it
        self.review = QFrame()
        self.review.setObjectName("customForm")
        self.review_layout = QVBoxLayout(self.review)
        self.review_layout.setContentsMargins(16, 14, 16, 14)
        self.review_layout.setSpacing(8)
        self.review.hide()
        layout.addWidget(self.review)
        return card

    def _build_list_card(self):
        card, layout = self._card(
            "Your appliances and equipment",
            "Exact models and other equipment you added. Recipes prefer what each one is "
            "best for.")
        self.appliance_list = QVBoxLayout()
        self.appliance_list.setSpacing(10)
        layout.addLayout(self.appliance_list)
        return card

    def _build_skill_card(self):
        card, layout = self._card(
            "Cooking skill",
            "Recipes harder than this for a beginner are left out, judged by their hardest "
            "technique or ingredient.")
        row = FlowLayout(spacing=10)
        for level, name in ((1, "Beginner"), (2, "Home cook"), (3, "Confident")):
            button = self._chip(name, f"difficulty_{level}")
            button.setToolTip(cooking_preferences.SKILL_DESCRIPTIONS[level])
            button.clicked.connect(lambda _checked, chosen=level: self._pick_skill(chosen))
            self.skill_buttons[level] = button
            row.addWidget(button)
        layout.addLayout(row)
        self.skill_description = QLabel()
        self.skill_description.setObjectName("itemSummary")
        self.skill_description.setWordWrap(True)
        layout.addWidget(self.skill_description)
        return card

    # ---------- showing what is saved ----------

    def refresh(self):
        try:
            self._profile = self._profiles.load() or UserProfile()
        except sqlite3.Error:
            self._profile = UserProfile()
        cooking = self._profile.cooking
        for key, button in self.quick_buttons.items():
            button.setChecked(key in cooking.appliances)
        for level, button in self.skill_buttons.items():
            button.setChecked(level == cooking.max_difficulty)
        self.skill_description.setText(cooking.describe_skill() + ".")
        self._render_appliances()
        self._refresh_suggestions()

    def _render_appliances(self):
        clear_layout(self.appliance_list)
        try:
            appliances = self._store.list()
        except sqlite3.Error:
            appliances = []
        if not appliances:
            empty = QLabel("Nothing added yet. Add an exact model above, or other "
                           "equipment with + Add other equipment.")
            empty.setObjectName("emptyState")
            empty.setWordWrap(True)
            self.appliance_list.addWidget(empty)
        for appliance in appliances:
            self.appliance_list.addWidget(self._appliance_card(appliance))

    def _appliance_card(self, appliance):
        card = QFrame()
        card.setObjectName("customCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(6)
        header = QHBoxLayout()
        name = QLabel(html.escape(appliance.display_name))
        name.setObjectName("itemName")
        header.addWidget(name)
        kind = QLabel(feature_list.KINDS[appliance.kind])
        kind.setObjectName("kindTag")
        header.addWidget(kind)
        text, object_name = SOURCE_TAGS.get(appliance.source, SOURCE_TAGS["manual"])
        source = QLabel(text)
        source.setObjectName(object_name)
        if appliance.source_urls:
            source.setToolTip("Found on:\n" + "\n".join(appliance.source_urls))
        header.addWidget(source)
        header.addStretch()
        remove = QPushButton("Remove")
        remove.setObjectName("removeButton")
        remove.clicked.connect(lambda _checked=False, a=appliance: self._remove(a))
        header.addWidget(remove)
        layout.addLayout(header)
        for detail in self._details(appliance):
            label = QLabel(detail)
            label.setObjectName("itemSummary")
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.RichText)
            layout.addWidget(label)
        return card

    @staticmethod
    def _details(appliance):
        lines = []
        specs = [f"{appliance.capacity_litres:g} L" if appliance.capacity_litres else "",
                 f"{appliance.power_watts} W" if appliance.power_watts else ""]
        if any(specs):
            lines.append(" · ".join(s for s in specs if s))
        if appliance.best_for:
            lines.append("<b>Best for:</b> " + html.escape(", ".join(
                feature_list.label(f) for f in appliance.best_for)))
        if appliance.can_do:
            lines.append("<b>Can also:</b> " + html.escape(", ".join(
                feature_list.label(f) for f in appliance.can_do)))
        return lines

    # ---------- quick picks and skill (saved in the profile) ----------

    def _pick_skill(self, level):
        for value, button in self.skill_buttons.items():
            button.setChecked(value == level)
        self._save_cooking("Cooking skill saved.")

    def _save_cooking(self, message):
        appliances = [key for key, button in self.quick_buttons.items() if button.isChecked()]
        skill = next((v for v, b in self.skill_buttons.items() if b.isChecked()), 3)
        try:
            profile = self._profiles.load() or UserProfile()
            self._profiles.save(profile.with_cooking(CookingPreferences(
                appliances, profile.cooking.spice_tolerance, skill)))
        except (ValueError, sqlite3.Error) as error:
            self._show_error(f"Could not save: {error}")
            return
        self.refresh()
        self._show_status(f"✓ {message} Used for every meal plan.")

    # ---------- other equipment ----------

    def _open_other_form(self):
        self.other_form.show()
        self.other_input.setFocus()

    def _add_other(self):
        name = " ".join(self.other_input.text().split())
        if not name:
            return
        try:
            self._store.add(Appliance("other", name=name[:1].upper() + name[1:],
                                      source="manual"))
        except sqlite3.Error as error:
            self._show_error(f"Could not save: {error}")
            return
        self.other_input.clear()
        self.other_form.hide()
        self._render_appliances()
        self._show_status(f"✓ Added {name}. Recipes may now use it.")

    # ---------- exact models ----------

    def _pick_kind(self, kind):
        for value, button in self.kind_buttons.items():
            button.setChecked(value == kind)
        self._set_invalid(self.kind_picker, False)
        self._hide_field_error_when_fixed()

    def _model_changed(self, text):
        if text.strip():
            self._set_invalid(self.model_input, False)
            self._hide_field_error_when_fixed()

    def _hide_field_error_when_fixed(self):
        if not self.kind_picker.property("invalid") and not self.model_input.property("invalid"):
            self.field_error.hide()

    def _chosen_kind(self):
        return next((k for k, b in self.kind_buttons.items() if b.isChecked()), None)

    # checks the required fields, outlining any that are missing in red
    def _check_required(self):
        kind, model = self._chosen_kind(), self._model_text()
        self._set_invalid(self.kind_picker, kind is None)
        self._set_invalid(self.model_input, not model)
        missing = [name for name, gone in (("the type of appliance", kind is None),
                                           ("the model number", not model)) if gone]
        if missing:
            self.field_error.setText("Please choose " + " and ".join(missing) + ".")
            self.field_error.show()
            return False
        self.field_error.hide()
        return True

    def look_up(self, online=False):
        if self._worker is not None:
            return
        self.manual_button.hide()
        if not self._check_required():
            return
        kind, brand, model = self._chosen_kind(), self._brand_text(), self._model_text()
        if self._lookup is None:
            return self._lookup_failed("Looking up models isn't available.")
        self._close_choices()
        self._close_review()
        self.look_up_button.setEnabled(False)
        if online or not self._store.find_models(brand, model):
            self.lookup_status.hide()
            self.lookup_loading.start(
                [f"Searching for {brand} {model} online…".replace("  ", " ")]
                + APPLIANCE_MESSAGES[1:])
        self._worker = TaskWorker(lambda: self._lookup.lookup(kind, brand, model, online=online))
        self._worker.done.connect(self._lookup_done)
        self._worker.failed.connect(self._lookup_failed)
        self._worker.finished.connect(self._lookup_finished)
        self._worker.start()

    def _lookup_done(self, result):
        appliances, used_ai = result
        self._from_cache = not used_ai
        if len(appliances) == 1:
            self._lookup_message("Found online. Check the features below, then add it."
                                 if used_ai else
                                 "Already looked up before, so no AI call was needed.")
            self._show_review(appliances[0])
        else:
            self._lookup_message(
                f"Found {len(appliances)} matching appliances"
                + (" online. " if used_ai else " looked up before (no AI call). ")
                + "Which one is yours?")
            self._show_choices(appliances)

    # one card per matching appliance; all of them are already saved in the catalogue,
    # only the one the user picks joins their kitchen
    def _show_choices(self, appliances):
        clear_layout(self.choices_layout)
        for appliance in appliances:
            card = QFrame()
            card.setObjectName("customCard")
            row = QHBoxLayout(card)
            row.setContentsMargins(14, 10, 14, 10)
            text = QVBoxLayout()
            name = QLabel(html.escape(appliance.display_name))
            name.setObjectName("itemName")
            text.addWidget(name)
            for detail in self._details(appliance)[:2]:
                label = QLabel(detail)
                label.setObjectName("itemSummary")
                label.setTextFormat(Qt.TextFormat.RichText)
                label.setWordWrap(True)
                text.addWidget(label)
            row.addLayout(text, 1)
            tag_text, tag_name = SOURCE_TAGS.get(appliance.source, SOURCE_TAGS["manual"])
            tag = QLabel(tag_text)
            tag.setObjectName(tag_name)
            row.addWidget(tag, alignment=Qt.AlignmentFlag.AlignTop)
            pick = QPushButton("This is mine")
            pick.setObjectName("secondaryButton")
            pick.clicked.connect(lambda _checked=False, a=appliance: self._pick_choice(a))
            row.addWidget(pick, alignment=Qt.AlignmentFlag.AlignVCenter)
            self.choices_layout.addWidget(card)
        self._add_search_online(self.choices_layout, "Not in this list?")
        self.choices.show()

    # after showing saved models for free, offer one paid search for the rest
    def _add_search_online(self, layout, question):
        if not getattr(self, "_from_cache", False) or self._lookup is None \
                or not self._lookup.available:
            return
        button = QPushButton(f"{question} Search online (1 AI call)")
        button.setObjectName("linkButton")
        button.clicked.connect(lambda: self.look_up(online=True))
        layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignLeft)

    def _pick_choice(self, appliance):
        self._close_choices()
        self._show_review(appliance)

    def _close_choices(self):
        self.choices.hide()
        clear_layout(self.choices_layout)

    def _lookup_failed(self, message):
        self._lookup_message(message)
        self.manual_button.show()

    def _lookup_finished(self):
        self.lookup_loading.stop()
        self.look_up_button.setEnabled(True)
        self._worker = None

    def _lookup_message(self, text):
        self.lookup_status.setText(text)
        self.lookup_status.show()

    def _add_manually(self):
        kind = self._chosen_kind() or "other"
        generic = Appliance.generic(kind)
        self._from_cache = False
        self._close_choices()
        self._show_review(Appliance(kind, self._brand_text(), self._model_text(),
                                    best_for=generic.best_for, can_do=generic.can_do,
                                    source="manual"))
        self.manual_button.hide()

    # the found features as chips: untick what's wrong, tick what's missing
    def _show_review(self, appliance):
        self._found = appliance
        self.feature_buttons = {}
        clear_layout(self.review_layout)
        name = QLabel(html.escape(appliance.display_name))
        name.setObjectName("itemName")
        self.review_layout.addWidget(name)
        text, object_name = SOURCE_TAGS.get(appliance.source, SOURCE_TAGS["manual"])
        tag = QLabel(text if appliance.source != "ai" else
                     "Not verified online: the AI answered from memory, so please check")
        tag.setObjectName(object_name)
        tag.setWordWrap(True)
        self.review_layout.addWidget(tag, alignment=Qt.AlignmentFlag.AlignLeft)
        for line in self._details(appliance)[:1] if (appliance.capacity_litres
                                                     or appliance.power_watts) else []:
            self.review_layout.addWidget(QLabel(line))
        rest = [f for f in feature_list.FEATURES
                if f not in appliance.best_for and f not in appliance.can_do]
        for title, tier, chosen in (("Best for (what it's designed for)", "best", appliance.best_for),
                                    ("Can also", "can", appliance.can_do),
                                    ("Other features · tap any it can also do", "can", rest)):
            if not chosen:
                continue
            self.review_layout.addWidget(self._group_label(title))
            row = FlowLayout(spacing=8)
            for feature in chosen:
                button = self._chip(feature_list.label(feature))
                button.setChecked(chosen is not rest)
                self.feature_buttons[feature] = (button, tier)
                row.addWidget(button)
            self.review_layout.addLayout(row)
        self._add_search_online(self.review_layout, "Not this one?")
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self._close_review)
        actions.addWidget(cancel)
        add = QPushButton("Add to my kitchen")
        add.setObjectName("greenButton")
        add.clicked.connect(self._add_found)
        actions.addWidget(add)
        self.review_layout.addLayout(actions)
        self.review.show()

    def _close_review(self):
        self._found = None
        self.review.hide()
        clear_layout(self.review_layout)

    def _add_found(self):
        if self._found is None:
            return
        chosen = {f: tier for f, (button, tier) in self.feature_buttons.items()
                  if button.isChecked()}
        appliance = self._found.with_features(
            [f for f, tier in chosen.items() if tier == "best"],
            [f for f, tier in chosen.items() if tier == "can"])
        try:
            self._store.add(appliance)
        except (ValueError, sqlite3.Error) as error:
            self._show_error(f"Could not save: {error}")
            return
        self._close_review()
        self.brand_input.setEditText("")
        self.model_input.setEditText("")
        self.lookup_status.hide()
        self._render_appliances()
        self._refresh_suggestions()
        self._show_status(f"✓ Added {appliance.display_name}. Used for every meal plan.")

    def _remove(self, appliance):
        try:
            self._store.remove(appliance.id)
        except sqlite3.Error as error:
            self._show_error(f"Could not remove: {error}")
            return
        self._render_appliances()
        self._show_status(f"Removed {appliance.display_name}.")

    @property
    def is_busy(self):
        return self._worker is not None and self._worker.isRunning()

    def _show_status(self, message):
        self.status_label.setText(message)
        self.status_label.setStyleSheet("")

    def _show_error(self, message):
        self.status_label.setText(message)
        self.status_label.setStyleSheet("color: #B42318; font-weight: 600;")


__all__ = ["KitchenPage", "ApplianceNotFoundError"]
