import html
import sqlite3

from PySide6.QtCore import QSignalBlocker, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from Accounts import households, session
from Accounts.account_store import FIRST_USER, MAX_NAME
from Data.backups import MANUAL
from GUI.workers.task_worker import TaskWorker
from GUI.dialogs.guest_dialog import GuestDialog
from GUI.components.recipe_view import clear_layout
from GUI.styles.apply_theme import apply_theme
from Profile.user_profile import UserProfile


# the address a login link starts with: the phone server on this computer
# (python -m server), or AFFORDEAT_PUBLIC_URL. Looked up only when a link is copied
def server_address(port=8000) -> str:
    from server import links
    found = links.addresses("0.0.0.0", port)
    return next((address for _where, address in found if address.startswith("https://")),
                found[0][1])


# "Household": who uses this computer, who they share with, joining and leaving.
# The household shares the pantry, My Kitchen, recipes and meal plans; diet, allergies,
# cooking skill, spice, ratings and favourites are each person's own.
# person_changed: the app must reload for another person or household (MainWindow).
# can_change(): "" when it's fine to switch, else why not (e.g. a plan isn't saved yet)
class HouseholdPage(QWidget):
    person_changed = Signal()

    def __init__(self, account_store, recipe_store, profile_store, address=server_address,
                 can_change=None, backups=None, price_store=None, catalogue=None):
        super().__init__()
        self.setObjectName("householdPage")
        self._accounts = account_store
        self._recipes = recipe_store
        self._profiles = profile_store
        self._address = address
        self._can_change = can_change or (lambda: "")
        self._backups = backups           # Data/backups.py Backups, for the first person
        self._prices = price_store        # whether this person shares their prices
        self._catalogue = catalogue       # the shared catalogue (Supabase), or None
        self._sync_worker = None
        self.last_message = ""            # for tests: what was last copied or shown

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        content = QWidget()
        content.setObjectName("profileContent")
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)

        title = QLabel("Household")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        subtitle = QLabel("Share a pantry, kitchen, recipes and meal plans with the people "
                          "you cook for. Diet, allergies, skill, spice, ratings and favourites "
                          "stay each person's own.")
        subtitle.setObjectName("subtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        layout.addWidget(self._build_you_card())
        layout.addWidget(self._build_household_card())
        layout.addWidget(self._build_guests_card())
        self.leave_card = self._build_leave_card()
        layout.addWidget(self.leave_card)
        layout.addWidget(self._build_join_card())
        self.prices_card = self._build_prices_card()
        layout.addWidget(self.prices_card)
        self.backups_card = self._build_backups_card()
        layout.addWidget(self.backups_card)
        self.catalogue_card = self._build_catalogue_card()
        layout.addWidget(self.catalogue_card)
        layout.addStretch()

        apply_theme(self)
        self.refresh()

    # ---------- building ----------

    @staticmethod
    def _card(title, description=""):
        card = QFrame()
        card.setObjectName("dashboardCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(10)
        heading = QLabel(title)
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        text = None
        if description:
            text = QLabel(description)
            text.setObjectName("questionDescription")
            text.setWordWrap(True)
            layout.addWidget(text)
        return card, layout, heading

    @staticmethod
    def _input(placeholder=""):
        box = QLineEdit()
        box.setMaxLength(MAX_NAME)
        box.setPlaceholderText(placeholder)
        return box

    def _button(self, text, action, name="secondaryButton"):
        button = QPushButton(text)
        button.setObjectName(name)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(action)
        return button

    def _build_you_card(self):
        card, layout, _ = self._card("You")
        row = QHBoxLayout()
        self.name_input = self._input("Your name")
        row.addWidget(self.name_input, 1)
        row.addWidget(self._button("Save", self._rename_me))
        layout.addLayout(row)

        user_row = QHBoxLayout()
        user_label = QLabel("This computer is used by")
        user_label.setObjectName("questionDescription")
        user_row.addWidget(user_label)
        self.person_picker = QComboBox()
        self.person_picker.activated.connect(self._switch_person)
        user_row.addWidget(self.person_picker, 1)
        layout.addLayout(user_row)

        hint = QLabel("Your login link signs you in on a phone, with the phone server running "
                      "on this computer. Keep it private.")
        hint.setObjectName("questionDescription")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        links = QHBoxLayout()
        links.addWidget(self._button("Copy my login link",
                                     lambda: self._copy_link(session.user_id())))
        links.addWidget(self._button("Get a new link", self._new_link, "linkButton"))
        links.addStretch()
        layout.addLayout(links)
        return card

    def _build_household_card(self):
        card, layout, self.household_title = self._card("Household")
        self.members_box = QVBoxLayout()
        self.members_box.setSpacing(6)
        layout.addLayout(self.members_box)
        self.allergy_note = QLabel("Meal plans avoid <b>everyone's</b> allergies here. Diets "
                                   "(e.g. vegetarian), cooking skill and spice are each "
                                   "person's own.")
        self.allergy_note.setObjectName("questionDescription")
        self.allergy_note.setWordWrap(True)
        layout.addWidget(self.allergy_note)

        add_title = QLabel("Add someone")
        add_title.setObjectName("groupLabel")
        layout.addWidget(add_title)
        row = QHBoxLayout()
        self.new_name_input = self._input("Their name, e.g. Mum")
        self.new_name_input.returnPressed.connect(self._add_person)
        row.addWidget(self.new_name_input, 1)
        row.addWidget(self._button("Add", self._add_person, "greenButton"))
        layout.addLayout(row)

        code_title = QLabel("Invite code")
        code_title.setObjectName("groupLabel")
        layout.addWidget(code_title)
        code_row = QHBoxLayout()
        self.code_label = QLabel()
        self.code_label.setObjectName("sectionTitle")
        self.code_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        code_row.addWidget(self.code_label)
        code_row.addStretch()
        code_row.addWidget(self._button("Copy", self._copy_code, "linkButton"))
        code_row.addWidget(self._button("New code", self._new_code, "linkButton"))
        layout.addLayout(code_row)
        code_hint = QLabel("Someone who already uses AffordEat here can join with this code.")
        code_hint.setObjectName("questionDescription")
        layout.addWidget(code_hint)

        rename_row = QHBoxLayout()
        self.household_input = self._input("Household name")
        rename_row.addWidget(self.household_input, 1)
        rename_row.addWidget(self._button("Rename", self._rename_household))
        layout.addLayout(rename_row)
        return card

    def _build_guests_card(self):
        card, layout, _ = self._card(
            "Guests",
            "People you cook for who don't use AffordEat, e.g. Grandma on Sundays. Their "
            "diet, allergies and spice level count when you tick them under \"Who's eating?\" "
            "in Plan Meals.")
        self.guests_box = QVBoxLayout()
        self.guests_box.setSpacing(4)
        layout.addLayout(self.guests_box)
        row = QHBoxLayout()
        row.addWidget(self._button("+ Add a guest", lambda: self._edit_guest(None)))
        row.addStretch()
        layout.addLayout(row)
        return card

    def _build_leave_card(self):
        card, layout, self.leave_title = self._card(
            "Leave household",
            "You go back to your own space, as you left it, with a copy of the recipes you "
            "wrote here. The pantry and kitchen stay with the household.")
        row = QHBoxLayout()
        row.addWidget(self._button("Leave household", self._leave))
        row.addStretch()
        layout.addLayout(row)
        return card

    def _build_join_card(self):
        card, layout, _ = self._card(
            "Join another household",
            "Enter their invite code. Your own space is kept for if you leave.")
        row = QHBoxLayout()
        self.code_input = QLineEdit()
        self.code_input.setMaxLength(20)
        self.code_input.setPlaceholderText("e.g. K7MQ2P")
        row.addWidget(self.code_input, 1)
        row.addWidget(self._button("Join", self._join))
        layout.addLayout(row)
        self.bring_recipes = QCheckBox("Bring my recipes (a copy)")
        self.bring_recipes.setChecked(True)
        layout.addWidget(self.bring_recipes)
        return card

    # shared prices (Prices/shared_prices.py): each person chooses for themselves
    def _build_prices_card(self):
        card, layout, _ = self._card(
            "Shared prices",
            "Prices people enter here are combined into one figure for everyone using this "
            "AffordEat: the middle of what at least 3 people from 2 or more households paid "
            "in the last 60 days, ignoring odd ones out and promotions. No one sees who paid "
            "what. Your household's own prices always come first.")
        self.share_prices = QCheckBox("Share the prices I enter")
        self.share_prices.toggled.connect(self._sharing_toggled)
        layout.addWidget(self.share_prices)
        card.setVisible(self._prices is not None)
        return card

    def _sharing_toggled(self, on):
        try:
            self._prices.set_sharing(on)
        except sqlite3.Error as error:
            QMessageBox.warning(self, "Shared prices", f"Couldn't save that: {error}")

    # the shared catalogue (Catalogue/cloud_catalogue.py), for the person who runs it
    def _build_catalogue_card(self):
        card, layout, _ = self._card(
            "Shared catalogue",
            "Recipes the AI wrote, appliance models and shared prices are swapped with the "
            "shared catalogue, so other copies of AffordEat need the AI less. Nothing "
            "personal is sent: no names, pantry, plans, diets or who paid what.")
        self.catalogue_status = QLabel()
        self.catalogue_status.setObjectName("questionDescription")
        self.catalogue_status.setWordWrap(True)
        layout.addWidget(self.catalogue_status)
        self.catalogue_button = self._button("Sync now", self._sync_catalogue)
        row = QHBoxLayout()
        row.addWidget(self.catalogue_button)
        row.addStretch()
        layout.addLayout(row)
        return card

    def _show_catalogue(self, owner, message=None):
        self.catalogue_card.setVisible(bool(owner))
        if self._catalogue is None:
            self.catalogue_status.setText(
                "Not set up. Add SUPABASE_URL and SUPABASE_KEY to .env (see the README).")
            self.catalogue_button.hide()
            return
        status = self._catalogue.status()
        when = status["last_sync"]
        text = message or (status["last_error"]
                           or (f"Last synced {when[:16].replace('T', ' ')}. {status['summary']}"
                               if when else "Not synced yet."))
        self.catalogue_status.setText(text)

    def _sync_catalogue(self):
        if self._catalogue is None or self._sync_worker is not None:
            return
        self.catalogue_button.setEnabled(False)
        self.catalogue_status.setText("Syncing…")
        self._sync_worker = TaskWorker(self._catalogue.sync)
        self._sync_worker.done.connect(lambda done: self._show_catalogue(True, done["summary"]))
        self._sync_worker.failed.connect(lambda message: self._show_catalogue(True, message))
        self._sync_worker.finished.connect(self._sync_finished)
        self._sync_worker.start()

    def _sync_finished(self):
        self._sync_worker = None
        self.catalogue_button.setEnabled(True)

    def _build_backups_card(self):
        card, layout, _ = self._card(
            "Backups",
            "A copy of the whole database is kept each day (the last 14) and each time "
            "the app server starts, in the backups folder next to affordeat.db.")
        self.backup_status = QLabel()
        self.backup_status.setObjectName("questionDescription")
        layout.addWidget(self.backup_status)
        row = QHBoxLayout()
        row.addWidget(self._button("Back up now", self._back_up))
        row.addWidget(self._button("Open the folder", self._open_backups, "linkButton"))
        row.addStretch()
        layout.addLayout(row)
        return card

    # ---------- showing ----------

    def refresh(self):
        try:
            me = self._accounts.person(session.user_id())
            household = self._accounts.household(me.household)
            members = self._accounts.members(household.id)
            people = self._accounts.people()
        except (sqlite3.Error, LookupError) as error:
            self.household_title.setText(f"Couldn't load the household: {error}")
            return
        self.name_input.setText(me.name)
        self.household_title.setText(household.name)
        self.household_input.setText(household.name)
        self.code_label.setText(household.invite_code)
        self.leave_title.setText(f"Leave {household.name}")
        self.leave_card.setVisible(household.id != me.personal_household)
        self.allergy_note.setVisible(len(members) > 1)

        self.person_picker.clear()
        for person in people:
            self.person_picker.addItem(person.name, person.id)
        self.person_picker.setCurrentIndex(self.person_picker.findData(me.id))

        clear_layout(self.members_box)
        for member in members:
            self.members_box.addWidget(self._member_row(member, me, household))
        self._show_guests()
        if self._prices is not None:
            try:
                sharing = self._prices.sharing()
            except sqlite3.Error:
                sharing = True
            with QSignalBlocker(self.share_prices):
                self.share_prices.setChecked(sharing)
        self._show_backups(me.id == FIRST_USER)
        self._show_catalogue(me.id == FIRST_USER)

    def _show_guests(self):
        clear_layout(self.guests_box)
        try:
            guests = self._profiles.guests.list()
        except sqlite3.Error:
            guests = []
        for guest in guests:
            about = guest.to_json()
            details = " · ".join(text for text in (
                about["diet_text"],
                f"Allergies: {about['allergy_text']}" if guest.allergies else "",
                about["spice_text"]) if text)
            row = QFrame()
            row.setObjectName("memberRow")
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 4, 0, 4)
            text = QLabel(f"<b>{html.escape(guest.name)}</b><br>"
                          f"<span style='color:#6B7280'>{html.escape(details)}</span>")
            text.setTextFormat(Qt.TextFormat.RichText)
            text.setWordWrap(True)
            line.addWidget(text, 1)
            line.addWidget(self._button("Edit", lambda _=False, g=guest: self._edit_guest(g),
                                        "linkButton"))
            self.guests_box.addWidget(row)

    def _show_backups(self, owner):
        self.backups_card.setVisible(bool(owner and self._backups))
        if not self.backups_card.isVisibleTo(self):
            return
        latest = self._backups.latest()
        self.backup_status.setText(
            f"Latest: {latest.taken:%d %b %Y, %H:%M} ({len(self._backups.list())} kept)"
            if latest else "No backups yet.")

    def _member_row(self, member, me, household):
        row = QFrame()
        row.setObjectName("memberRow")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 4, 0, 4)
        profile = self._profiles.load(member.id, household.id)
        allergies = [] if profile is None else (
            [UserProfile.allergy_label(a) for a in profile.allergies]
            + [r.name for r in profile.custom_restrictions if r.kind == "allergy"])
        text = QLabel(f"<b>{html.escape(member.name)}</b>"
                      f"{' (you)' if member.id == me.id else ''}<br>"
                      f"<span style='color:#6B7280'>"
                      f"{html.escape('Allergies: ' + ', '.join(allergies)) if allergies else 'No allergies saved'}"
                      f"</span>")
        text.setTextFormat(Qt.TextFormat.RichText)
        text.setWordWrap(True)
        layout.addWidget(text, 1)
        if member.id != me.id:
            layout.addWidget(self._button("Copy login link",
                                          lambda _=False, m=member.id: self._copy_link(m),
                                          "linkButton"))
            if member.personal_household != household.id:
                layout.addWidget(self._button(
                    "Remove", lambda _=False, m=member: self._remove(m), "linkButton"))
        return row

    # ---------- actions ----------

    def _say(self, message, error=False):
        self.last_message = message
        if error:
            QMessageBox.warning(self, "Household", message)
        else:
            QMessageBox.information(self, "Household", message)

    def _run(self, work):
        try:
            return work()
        except (ValueError, LookupError, sqlite3.Error) as error:
            self._say(str(error), error=True)
            return None

    def _copy_link(self, user_id):
        person = self._run(lambda: self._accounts.person(user_id))
        if person is None:
            return
        link = f"{self._address()}/login?token={person.token}"
        QApplication.clipboard().setText(link)
        self._say(f"{person.name}'s login link is copied. Send it privately: opening it on a "
                  f"phone signs in as {person.name}.\n\n{link}")

    def _edit_guest(self, guest):
        dialog = GuestDialog(self._profiles.guests, guest, self)
        if dialog.exec():
            self.last_message = ("Guest removed" if dialog.removed
                                 else f"{dialog.saved.name} saved")
            self._show_guests()

    def _back_up(self):
        if self._run(lambda: self._backups.take(MANUAL)) is not None:
            self.refresh()
            self.last_message = "Backed up"

    def _open_backups(self):
        self._backups.folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._backups.folder)))

    def _rename_me(self):
        if self._run(lambda: self._accounts.rename_person(session.user_id(),
                                                         self.name_input.text())):
            self.refresh()

    def _new_link(self):
        answer = QMessageBox.question(self, "Get a new link",
                                      "Make a new login link? Your old link stops working "
                                      "on other phones.")
        if answer == QMessageBox.StandardButton.Yes and self._run(
                lambda: self._accounts.new_login(session.user_id())):
            self._copy_link(session.user_id())

    def _add_person(self):
        def add():
            person = self._accounts.add_person(self.new_name_input.text())
            self._accounts.join(person.id, self._accounts.household(
                session.household_id()).invite_code)
            return person
        person = self._run(add)
        if person is not None:
            self.new_name_input.clear()
            self.refresh()
            self._copy_link(person.id)

    def _copy_code(self):
        QApplication.clipboard().setText(self.code_label.text())
        self.last_message = "Code copied"

    def _new_code(self):
        if self._run(lambda: self._accounts.new_invite_code(session.household_id())):
            self.refresh()

    def _rename_household(self):
        if self._run(lambda: self._accounts.rename_household(session.household_id(),
                                                            self.household_input.text())):
            self.refresh()

    def _remove(self, member):
        answer = QMessageBox.question(
            self, "Remove", f"Remove {member.name}? They go back to their own space with a "
                            "copy of the recipes they wrote.")
        if answer == QMessageBox.StandardButton.Yes and self._run(
                lambda: households.remove(self._accounts, self._recipes,
                                          session.user_id(), member.id)) is not None:
            self.refresh()

    # switching person or household reloads every page, so nothing may be half done
    def _blocked(self):
        reason = self._can_change()
        if reason:
            self._say(reason, error=True)
        return bool(reason)

    def _leave(self):
        if self._blocked():
            return
        answer = QMessageBox.question(self, "Leave household",
                                      "Leave this household? Its pantry and kitchen stay there.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        copied = self._run(lambda: households.leave(self._accounts, self._recipes,
                                                    session.user_id()))
        if copied is not None:
            self._moved(households.recipes_message(copied, "you wrote came with you"))

    def _join(self):
        if self._blocked():
            return
        code = self.code_input.text()
        copied = self._run(lambda: households.join(
            self._accounts, self._recipes, session.user_id(), code,
            bring_recipes=self.bring_recipes.isChecked()))
        if copied is not None:
            self.code_input.clear()
            self._moved(households.recipes_message(copied))

    def _switch_person(self, index):
        user_id = self.person_picker.itemData(index)
        if user_id is None or user_id == session.user_id():
            return
        if self._blocked():
            self.person_picker.setCurrentIndex(self.person_picker.findData(session.user_id()))
            return
        def switch():
            self._accounts.set_desktop_user(user_id)
            return True
        if self._run(switch):
            self._moved("")

    # the person or household changed: everything is shown for the new one
    def _moved(self, message):
        session.set_default(self._accounts.who(self._accounts.desktop_user()))
        if message:
            self.last_message = message
        self.person_changed.emit()
