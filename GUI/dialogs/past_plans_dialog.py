import html
import sqlite3
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QTextBrowser, QVBoxLayout)

from GUI.components.text import title_case
from GUI.styles.apply_theme import apply_theme

STATUS_NAMES = {"active": "Current", "completed": "Finished", "replaced": "Replaced"}


def _long_date(value):
    try:
        saved = datetime.fromisoformat(str(value))
    except ValueError:
        return str(value or "")
    return f"{saved:%a} {saved.day} {saved:%b %Y}"


# Past plans: every saved plan, newest first, with its meals and shopping list.
# "Use this plan again" sets .chosen_id and accepts; the caller then makes a fresh copy
# the current plan (MealPlanService.reuse_plan), so the old plan stays as it was
class PastPlansDialog(QDialog):
    def __init__(self, meal_plan_service, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Past plans")
        self.resize(820, 560)
        self._service = meal_plan_service
        self.chosen_id = None

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        heading = QLabel("Past plans")
        heading.setObjectName("sectionTitle")
        layout.addWidget(heading)
        note = QLabel("Cook a plan you liked again: it comes back with your latest prices "
                      "and nothing bought yet. The old plan stays here as it was.")
        note.setObjectName("questionDescription")
        note.setWordWrap(True)
        layout.addWidget(note)
        # how far off the estimates have been (Meals/spending.py)
        self.track_record = QLabel()
        self.track_record.setObjectName("spendingText")
        self.track_record.setWordWrap(True)
        layout.addWidget(self.track_record)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.plan_list = QListWidget()
        self.plan_list.setObjectName("pastPlanList")
        self.plan_list.setMinimumWidth(300)
        self.plan_list.currentItemChanged.connect(self._show_selected)
        body.addWidget(self.plan_list, 2)
        self.details = QTextBrowser()
        self.details.setObjectName("pastPlanDetails")
        self.details.setOpenLinks(False)
        body.addWidget(self.details, 3)
        layout.addLayout(body, 1)

        buttons = QHBoxLayout()
        buttons.addStretch()
        close = QPushButton("Close")
        close.setObjectName("secondaryButton")
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        self.use_button = QPushButton("Use this plan again")
        self.use_button.setObjectName("greenButton")
        self.use_button.clicked.connect(self._use)
        buttons.addWidget(self.use_button)
        layout.addLayout(buttons)

        self._load()
        apply_theme(self)

    def _load(self):
        try:
            plans = self._service.past_plans()
            record = self._service.spending_track_record() \
               if hasattr(self._service, "spending_track_record") else None
        except (sqlite3.Error, RuntimeError) as error:
            plans, record = [], None
            self.details.setPlainText(f"Could not read your past plans: {error}")
        self.track_record.setVisible(record is not None)
        if record is not None:
            self.track_record.setText(
                f"{record['text']} Paid ${record['actual']:.2f} against "
                f"${record['estimate']:.2f} estimated.")
            self.track_record.setProperty("over", record["percent"] > 0)
        for plan in plans:
            meals = len(plan["meal_names"])
            text = (f"{_long_date(plan['date_created'])}  ·  "
                    f"{STATUS_NAMES.get(plan['status'], plan['status'])}\n"
                    f"{meals} meal{'s' if meals != 1 else ''}, "
                    f"${plan['estimated_total_sgd']:.2f} of ${plan['budget']:.2f}"
                    + (f"\nPaid ${plan['spending']['actual']:.2f}"
                       f" ({plan['spending']['difference']:+.2f})"
                       if plan.get("spending") else ""))
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, plan)
            self.plan_list.addItem(item)
        if plans:
            self.plan_list.setCurrentRow(0)
        else:
            self.use_button.setEnabled(False)
            if not self.details.toPlainText():
                self.details.setPlainText("No saved plans yet. Save a meal plan and it "
                                          "appears here.")

    def _show_selected(self, item, _previous=None):
        if item is None:
            return
        summary = item.data(Qt.ItemDataRole.UserRole)
        try:
            found = self._service.past_plan(summary["id"])
        except (sqlite3.Error, RuntimeError) as error:
            self.details.setPlainText(f"Could not open this plan: {error}")
            self.use_button.setEnabled(False)
            return
        if found is None:
            self.details.setPlainText("This plan is no longer in your history.")
            self.use_button.setEnabled(False)
            return
        plan, bought, _saved_on, status = found
        self.use_button.setEnabled(status != "active")
        self.use_button.setToolTip("This is already your current plan."
                                   if status == "active" else "")
        meals = "".join(
            f"<li><b>{html.escape(title_case(meal.name))}</b><br>"
            f"<span style='color:#6B7280'>"
            f"{html.escape(', '.join(title_case(n) for n in meal.ingredient_names()))}"
            f"</span></li>" for meal in plan.meals)
        shopping = "".join(
            f"<tr><td>{'✓ ' if item.name in bought else ''}"
            f"{html.escape(title_case(item.name))}</td>"
            f"<td align='right'>${item.estimated_price_sgd:.2f}</td></tr>"
            for item in plan.shopping_list)
        spent = summary.get("spending")
        self.details.setHtml(
            f"<p><b>${plan.total_cost():.2f}</b> of ${plan.request.budget:.2f} budget, "
            f"with your latest prices</p>"
            + (f"<p>{html.escape(spent['text'])}</p>" if spent else "")
            + f"<h3>Meals</h3><ul>{meals}</ul>"
            f"<h3>Shopping list</h3><table width='100%' cellpadding='3'>{shopping}</table>")

    def _use(self):
        item = self.plan_list.currentItem()
        if item is None:
            return
        self.chosen_id = item.data(Qt.ItemDataRole.UserRole)["id"]
        self.accept()
