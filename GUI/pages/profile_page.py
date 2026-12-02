import html
import sqlite3

from PySide6.QtCore import QSize, QStringListModel, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QButtonGroup, QCompleter, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from GUI.components.flow_layout import FlowLayout
from GUI.components.recipe_badges import icon_pixmap
from GUI.styles.apply_theme import apply_theme
from Logic.allergy_rule import AllergyRule
from Meals.meal_plan_validator import MealPlanValidator
from Profile import allergen_catalog, cooking_preferences
from Profile.cooking_preferences import CookingPreferences
from Profile.custom_restriction import CustomRestriction
from Profile.user_profile import UserProfile


# the Diet & Allergies page: dietary requirements, allergies (search as you type, with an
# explanation of what to avoid), the user's own custom restrictions and their cooking
# preferences (appliances, spice tolerance and skill).
# Every change is saved straight away and used for every meal plan
class ProfilePage(QWidget):
    navigate = Signal(str)          # e.g. "dashboard" after first-run setup
    DIET_GROUPS = [
        ("Main diet · choose up to one", ["vegetarian", "vegan", "pescatarian"]),
        ("Religious requirements", ["halal", "kosher"]),
        ("Food restrictions", ["gluten_free", "dairy_free", "egg_free"]),
    ]
    ADD_CUSTOM_PREFIX = "+ Add "

    def __init__(self, profile_store, pantry_manager=None):
        super().__init__()
        self.setObjectName("profilePage")
        self._store = profile_store
        self._pantry = pantry_manager
        self._profile = UserProfile()
        self._suggestions = {}          # text shown in the suggestion list -> catalogue key
        self.diet_buttons = {}
        self.appliance_buttons = {}
        self.spice_buttons = {}
        self.skill_buttons = {}

        scroll = QScrollArea()
        scroll.setObjectName("profileScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(scroll, 1)

        # a footer that stays visible, so "Saved" shows without scrolling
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

        title = QLabel("Diet & Allergies")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        subtitle = QLabel("Your diet, allergies and cooking preferences. Saved automatically "
                          "and applied to every meal plan.")
        subtitle.setObjectName("subtitle")
        layout.addWidget(subtitle)

        layout.addWidget(self._build_welcome_banner())
        layout.addWidget(self._build_diet_card())
        layout.addWidget(self._build_allergy_card())
        layout.addWidget(self._build_custom_card())
        layout.addWidget(self._build_cooking_card())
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

    def _build_welcome_banner(self):
        self.welcome_banner = QFrame()
        self.welcome_banner.setObjectName("welcomeBanner")
        layout = QHBoxLayout(self.welcome_banner)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(16)
        text = QVBoxLayout()
        heading = QLabel("Welcome to Smart-Grocer!")
        heading.setObjectName("welcomeTitle")
        body = QLabel("Tell us what you can't eat. You only need to do this once; "
                      "every meal plan will respect it, and you can change it here any time.")
        body.setObjectName("welcomeText")
        body.setWordWrap(True)
        text.addWidget(heading)
        text.addWidget(body)
        layout.addLayout(text, 1)
        done = QPushButton("All set, continue")
        done.setObjectName("greenButton")
        done.clicked.connect(self._finish_first_run)
        layout.addWidget(done, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.welcome_banner.hide()
        return self.welcome_banner

    def _build_diet_card(self):
        card, layout = self._card(
            "Dietary requirements",
            "Select all that apply. Leave everything unselected if you eat everything.")
        for title, codes in self.DIET_GROUPS:
            group_label = QLabel(title)
            group_label.setObjectName("groupLabel")
            layout.addWidget(group_label)
            row = FlowLayout(spacing=10)
            for code in codes:
                button = QPushButton(MealPlanValidator.DIETARY_OPTIONS[code])
                button.setObjectName("choiceChip")
                button.setCheckable(True)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda checked, selected=code: self._diet_clicked(selected))
                self.diet_buttons[code] = button
                row.addWidget(button)
            layout.addLayout(row)
        return card

    def _build_cooking_card(self):
        card, layout = self._card(
            "Cooking preferences",
            "So every recipe suits your kitchen, your taste and how confident you feel.")

        label = QLabel("Appliances you have · leave all unselected to allow any")
        label.setObjectName("groupLabel")
        layout.addWidget(label)
        row = FlowLayout(spacing=10)
        for key, (name, _words) in cooking_preferences.APPLIANCES.items():
            button = self._chip(name)
            button.clicked.connect(lambda _checked: self._cooking_changed("Appliances saved."))
            self.appliance_buttons[key] = button
            row.addWidget(button)
        layout.addLayout(row)

        label = QLabel("Spice tolerance")
        label.setObjectName("groupLabel")
        layout.addWidget(label)
        row = FlowLayout(spacing=10)
        for level, name in ((0, "No chilli"), (1, "Mild"), (2, "Medium"), (3, "Hot")):
            button = self._chip(name, f"spice_{level}" if level else None)
            button.setToolTip(cooking_preferences.SPICE_DESCRIPTIONS[level])
            button.clicked.connect(
                lambda _checked, chosen=level: self._pick(self.spice_buttons, chosen,
                                                          "Spice tolerance saved."))
            self.spice_buttons[level] = button
            row.addWidget(button)
        layout.addLayout(row)

        label = QLabel("Cooking skill · recipes harder than this are left out")
        label.setObjectName("groupLabel")
        layout.addWidget(label)
        row = FlowLayout(spacing=10)
        for level, name in ((1, "Beginner"), (2, "Home cook"), (3, "Confident")):
            button = self._chip(name, f"difficulty_{level}")
            button.setToolTip(cooking_preferences.SKILL_DESCRIPTIONS[level])
            button.clicked.connect(
                lambda _checked, chosen=level: self._pick(self.skill_buttons, chosen,
                                                          "Cooking skill saved."))
            self.skill_buttons[level] = button
            row.addWidget(button)
        layout.addLayout(row)
        self.skill_description = QLabel()
        self.skill_description.setObjectName("itemSummary")
        self.skill_description.setWordWrap(True)
        layout.addWidget(self.skill_description)
        return card

    @staticmethod
    def _chip(text, icon_name=None):
        button = QPushButton(text)
        button.setObjectName("choiceChip")
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        if icon_name:
            button.setIcon(QIcon(icon_pixmap(icon_name, 20)))
            button.setIconSize(QSize(20, 20))
        return button

    def _build_allergy_card(self):
        card, layout = self._card(
            "Allergies",
            "Search by allergy or by food, e.g. 'prawn' finds crustaceans. Meals containing "
            "these foods, including hidden sources like sauces, are removed from your plans.")

        self.allergy_input = QLineEdit()
        self.allergy_input.setObjectName("allergySearch")
        self.allergy_input.setPlaceholderText(
            "Start typing, e.g. peanuts, prawns, milk, eggs, gluten, sesame...")
        self.allergy_input.setClearButtonEnabled(True)
        self.allergy_input.textEdited.connect(self._update_suggestions)
        self.allergy_input.returnPressed.connect(self._add_typed_allergy)
        layout.addWidget(self.allergy_input)

        self._suggestion_model = QStringListModel(self)
        self._completer = QCompleter(self._suggestion_model, self)
        self._completer.setWidget(self.allergy_input)
        self._completer.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self._completer.setMaxVisibleItems(8)
        self._completer.activated.connect(self._suggestion_chosen)
        self._completer.popup().setObjectName("suggestionPopup")
        self._completer.popup().setStyleSheet(
            "QListView { background: white; border: 1px solid #D1D5DB; border-radius: 8px; "
            "padding: 4px; font-size: 14px; }"
            "QListView::item { padding: 8px 10px; border-radius: 6px; }"
            "QListView::item:selected { background: #DCFCE7; color: #14532D; }")

        common_label = QLabel("Common allergies · click to add")
        common_label.setObjectName("groupLabel")
        layout.addWidget(common_label)
        self.common_grid = FlowLayout(spacing=8)
        layout.addLayout(self.common_grid)

        self.allergy_list = QVBoxLayout()
        self.allergy_list.setSpacing(10)
        layout.addLayout(self.allergy_list)

        missing = QPushButton("Can't find your allergy? Add your own")
        missing.setObjectName("linkButton")
        missing.setCursor(Qt.CursorShape.PointingHandCursor)
        missing.clicked.connect(lambda: self.open_custom_form("allergy"))
        layout.addWidget(missing, alignment=Qt.AlignmentFlag.AlignLeft)
        return card

    def _build_custom_card(self):
        card, layout = self._card(
            "Your own restrictions",
            "For allergies or diets we don't list, e.g. a kiwi allergy or 'no beef'. "
            "These are saved for you only and treated like an allergy.")

        self.custom_list = QVBoxLayout()
        self.custom_list.setSpacing(10)
        layout.addLayout(self.custom_list)

        self.add_custom_button = QPushButton("+ Add a restriction")
        self.add_custom_button.setObjectName("secondaryButton")
        self.add_custom_button.clicked.connect(lambda: self.open_custom_form("diet"))
        layout.addWidget(self.add_custom_button, alignment=Qt.AlignmentFlag.AlignLeft)

        layout.addWidget(self._build_custom_form())
        return card

    def _build_custom_form(self):
        self.custom_form = QFrame()
        self.custom_form.setObjectName("customForm")
        form = QVBoxLayout(self.custom_form)
        form.setContentsMargins(18, 16, 18, 16)
        form.setSpacing(10)

        heading = QLabel("New restriction")
        heading.setObjectName("groupLabel")
        form.addWidget(heading)

        kind_row = QHBoxLayout()
        kind_row.setSpacing(10)
        self.kind_buttons = {}
        self._kind_group = QButtonGroup(self)
        self._kind_group.setExclusive(True)
        for kind, label in CustomRestriction.KINDS.items():
            button = QPushButton(label)
            button.setObjectName("choiceChip")
            button.setCheckable(True)
            self._kind_group.addButton(button)
            self.kind_buttons[kind] = button
            kind_row.addWidget(button)
        kind_row.addStretch()
        form.addLayout(kind_row)

        self.custom_name_input = QLineEdit()
        self.custom_name_input.setPlaceholderText("Name, e.g. Kiwi allergy, No beef, Low FODMAP")
        form.addWidget(self.custom_name_input)
        self.custom_foods_input = QLineEdit()
        self.custom_foods_input.setPlaceholderText(
            "Foods to avoid, separated by commas, e.g. kiwi, kiwifruit")
        form.addWidget(self.custom_foods_input)
        self.custom_note_input = QLineEdit()
        self.custom_note_input.setPlaceholderText(
            "Note for the meal planner (optional), e.g. cooked is fine, raw is not")
        form.addWidget(self.custom_note_input)

        self.custom_error = QLabel()
        self.custom_error.setObjectName("formError")
        self.custom_error.setWordWrap(True)
        self.custom_error.hide()
        form.addWidget(self.custom_error)

        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.close_custom_form)
        save = QPushButton("Save restriction")
        save.setObjectName("greenButton")
        save.clicked.connect(self._save_custom_restriction)
        self.custom_foods_input.returnPressed.connect(self._save_custom_restriction)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        form.addLayout(buttons)

        self.custom_form.hide()
        return self.custom_form

    # ---------- showing the saved profile ----------

    # reloads the profile and pantry; called whenever the page is opened
    def refresh(self):
        try:
            self._profile = self._store.load() or UserProfile()
        except sqlite3.Error as error:
            self._show_error(f"Could not read your saved diet and allergies: {error}")
            self._profile = UserProfile()
        for code, button in self.diet_buttons.items():
            button.setChecked(code in self._profile.dietary_requirements)
        self._render_common_chips()
        self._render_allergies()
        self._render_custom_restrictions()
        cooking = self._profile.cooking
        for key, button in self.appliance_buttons.items():
            button.setChecked(key in cooking.appliances)
        for level, button in self.spice_buttons.items():
            button.setChecked(level == cooking.spice_tolerance)
        for level, button in self.skill_buttons.items():
            button.setChecked(level == cooking.max_difficulty)
        self.skill_description.setText(cooking.describe_skill() + ".")

    def set_first_run(self, first_run):
        self.welcome_banner.setVisible(first_run)

    def _pantry_names(self):
        if self._pantry is None:
            return []
        try:
            return self._pantry.get_ingredient_names()
        except (sqlite3.Error, OSError):
            return []

    @staticmethod
    def _clear(layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # detach now, so the old card can't flash on screen before it is deleted
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
            elif item.layout() is not None:
                ProfilePage._clear(item.layout())

    def _render_common_chips(self):
        self._clear(self.common_grid)
        saved = set(self._profile.allergies)
        keys = [key for key in allergen_catalog.COMMON_KEYS if key not in saved]
        for key in keys:
            chip = QPushButton(f"+ {allergen_catalog.get(key).name}")
            chip.setObjectName("addChip")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda checked=False, selected=key: self.add_allergy(selected))
            self.common_grid.addWidget(chip)

    def _render_allergies(self):
        self._clear(self.allergy_list)
        if not self._profile.allergies:
            empty = QLabel("No allergies added.")
            empty.setObjectName("emptyState")
            self.allergy_list.addWidget(empty)
            return
        pantry = self._pantry_names()
        for allergy in self._profile.allergies:
            self.allergy_list.addWidget(self._allergy_card(allergy, pantry))

    def _allergy_card(self, allergy, pantry):
        entries = allergen_catalog.resolve(allergy)
        title = UserProfile.allergy_label(allergy)
        card, layout = self._item_card("allergyCard", title,
                                       lambda: self.remove_allergy(allergy))
        if entries:
            for entry in entries:
                if len(entries) > 1:
                    layout.addWidget(self._label(f"<b>{html.escape(entry.name)}</b>"))
                layout.addWidget(self._label(html.escape(entry.summary), "itemSummary"))
                layout.addWidget(self._label(
                    f"<b>Avoid:</b> {html.escape(', '.join(entry.examples))}"))
                layout.addWidget(self._label(
                    f"<b>Also found in:</b> {html.escape(', '.join(entry.hidden_sources))}"))
        else:
            layout.addWidget(self._label(
                f"Not in our list, so meals containing '{html.escape(allergy)}' are removed. "
                "To avoid related foods too, add it under Your own restrictions.",
                "itemSummary"))
        self._add_pantry_warning(layout, AllergyRule.matching_foods(allergy, pantry))
        return card

    def _render_custom_restrictions(self):
        self._clear(self.custom_list)
        if not self._profile.custom_restrictions:
            empty = QLabel("You haven't added any.")
            empty.setObjectName("emptyState")
            self.custom_list.addWidget(empty)
            return
        pantry = self._pantry_names()
        for restriction in self._profile.custom_restrictions:
            card, layout = self._item_card(
                "customCard", restriction.name,
                lambda checked=False, name=restriction.name: self.remove_custom_restriction(name),
                tag=restriction.kind_label)
            layout.addWidget(self._label(
                f"<b>Avoid:</b> {html.escape(', '.join(restriction.avoid))}"))
            if restriction.note:
                layout.addWidget(self._label(html.escape(restriction.note), "itemSummary"))
            self._add_pantry_warning(
                layout, AllergyRule.matching_foods(None, pantry, [restriction]))
            self.custom_list.addWidget(card)

    def _item_card(self, object_name, title, on_remove, tag=None):
        card = QFrame()
        card.setObjectName(object_name)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)
        header = QHBoxLayout()
        name = QLabel(title)
        name.setObjectName("itemName")
        header.addWidget(name)
        if tag:
            tag_label = QLabel(tag)
            tag_label.setObjectName("kindTag")
            header.addWidget(tag_label)
        header.addStretch()
        remove = QPushButton("Remove")
        remove.setObjectName("removeButton")
        remove.setCursor(Qt.CursorShape.PointingHandCursor)
        remove.clicked.connect(lambda checked=False: on_remove())
        header.addWidget(remove)
        layout.addLayout(header)
        return card, layout

    @staticmethod
    def _label(text, object_name="itemDetail"):
        label = QLabel(text)
        label.setObjectName(object_name)
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.RichText)
        return label

    def _add_pantry_warning(self, layout, foods):
        if foods:
            layout.addWidget(self._label(
                f"⚠ In your pantry: {html.escape(', '.join(foods))}", "pantryWarning"))

    # ---------- search as you type ----------

    def _update_suggestions(self, text):
        self._suggestions = {}
        rows = []
        for entry in allergen_catalog.search(text):
            label = f"{entry.name}  ·  {', '.join(entry.examples[:4])}"
            if entry.key in self._profile.allergies:
                label += "  (added)"
            self._suggestions[label] = entry.key
            rows.append(label)
        typed = " ".join(text.split())
        if typed and not any(allergen_catalog.normalise(typed) in entry.search_terms
                             for entry in allergen_catalog.search(text)):
            rows.append(f"{self.ADD_CUSTOM_PREFIX}“{typed}” as your own allergy")
        self._suggestion_model.setStringList(rows)
        if rows:
            self._completer.complete()
        else:
            self._completer.popup().hide()

    def _suggestion_chosen(self, value):
        self._completer.popup().hide()
        text = value if isinstance(value, str) else value.data()
        if text in self._suggestions:
            self.add_allergy(self._suggestions[text])
        elif text and text.startswith(self.ADD_CUSTOM_PREFIX):
            self.open_custom_form("allergy", self.allergy_input.text().strip())
        # clear after the completer has finished with the line edit
        QTimer.singleShot(0, self.allergy_input.clear)

    # Enter without picking a suggestion: add the best match, or offer a custom allergy
    def _add_typed_allergy(self):
        popup = self._completer.popup()
        if popup.isVisible() and popup.currentIndex().isValid():
            return   # a suggestion is highlighted: the completer adds it (activated signal)
        popup.hide()
        text = self.allergy_input.text().strip()
        if not text:
            return
        matches = allergen_catalog.search(text)
        if matches:
            self.add_allergy(matches[0].key)
        else:
            self.open_custom_form("allergy", text)
        self.allergy_input.clear()

    # ---------- changing the profile (saved straight away) ----------

    def _diet_clicked(self, code):
        if self.diet_buttons[code].isChecked() and code in MealPlanValidator.MAIN_DIETS:
            for other in MealPlanValidator.MAIN_DIETS:
                if other != code:
                    self.diet_buttons[other].setChecked(False)
        selected = [c for c, button in self.diet_buttons.items() if button.isChecked()]
        self._save(lambda profile: profile.with_dietary_requirements(selected),
                   "Dietary requirements saved.")

    # one choice from a row of chips, e.g. spice tolerance
    def _pick(self, buttons, chosen, message):
        for value, button in buttons.items():
            button.setChecked(value == chosen)
        self._cooking_changed(message)

    def _cooking_changed(self, message):
        appliances = [k for k, button in self.appliance_buttons.items() if button.isChecked()]
        spice = next(v for v, button in self.spice_buttons.items() if button.isChecked())
        skill = next(v for v, button in self.skill_buttons.items() if button.isChecked())
        self._save(lambda profile: profile.with_cooking(
            CookingPreferences(appliances, spice, skill)), message)

    def add_allergy(self, key):
        if key in self._profile.allergies:
            self._show_status(f"{UserProfile.allergy_label(key)} is already in your list.")
            return
        label = UserProfile.allergy_label(key)
        self._save(lambda profile: profile.with_allergies(profile.allergies + [key]),
                   f"Added {label}.")

    def remove_allergy(self, allergy):
        label = UserProfile.allergy_label(allergy)
        self._save(lambda profile: profile.with_allergies(
            [a for a in profile.allergies if a != allergy]), f"Removed {label}.")

    def remove_custom_restriction(self, name):
        self._save(lambda profile: profile.with_custom_restrictions(
            [r for r in profile.custom_restrictions if r.name != name]), f"Removed {name}.")

    def open_custom_form(self, kind="allergy", name=""):
        self.kind_buttons[kind].setChecked(True)
        self.custom_name_input.setText(name.capitalize() + (" allergy" if name and kind == "allergy"
                                                            else ""))
        self.custom_foods_input.setText(name.lower())
        self.custom_note_input.clear()
        self.custom_error.hide()
        self.custom_form.show()
        self.add_custom_button.hide()
        (self.custom_foods_input if name else self.custom_name_input).setFocus()
        QTimer.singleShot(0, lambda: self._scroll_to(self.custom_form))

    def close_custom_form(self):
        self.custom_form.hide()
        self.add_custom_button.show()

    def _save_custom_restriction(self):
        kind = next((k for k, button in self.kind_buttons.items() if button.isChecked()),
                    "allergy")
        try:
            restriction = CustomRestriction(self.custom_name_input.text(),
                                            self.custom_foods_input.text(), kind,
                                            self.custom_note_input.text())
        except ValueError as error:
            self.custom_error.setText(str(error))
            self.custom_error.show()
            return
        if self._save(lambda profile: profile.with_custom_restrictions(
                profile.custom_restrictions + [restriction]), f"Added {restriction.name}.",
                error_label=self.custom_error):
            self.close_custom_form()

    # builds the new profile with `change`, saves it and redraws the page.
    # Returns True if it was saved
    def _save(self, change, message, error_label=None):
        try:
            profile = change(self._profile)
            self._store.save(profile)
        except ValueError as error:
            if error_label is not None:
                error_label.setText(str(error))
                error_label.show()
            else:
                self._show_error(str(error))
            self.refresh()
            return False
        except sqlite3.Error as error:
            self._show_error(f"Could not save: {error}")
            self.refresh()
            return False
        self.refresh()
        self._show_status(f"✓ {message} Used for every meal plan.")
        return True

    def _show_status(self, message):
        self.status_label.setText(message)
        self.status_label.setStyleSheet("")

    def _show_error(self, message):
        self.status_label.setText(message)
        self.status_label.setStyleSheet("color: #B42318; font-weight: 600;")

    def _scroll_to(self, widget):
        scroll = self.findChild(QScrollArea, "profileScroll")
        if scroll is not None:
            scroll.ensureWidgetVisible(widget, 0, 40)

    def _finish_first_run(self):
        if self._store.load() is None:
            self._save(lambda profile: profile, "Saved.")
        self.set_first_run(False)
        self.navigate.emit("dashboard")
