import sqlite3

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QScrollArea, QProgressBar, QMessageBox, QCheckBox, QTabWidget
)

from GUI.components.app_message_box import AppMessageBox
from GUI.components.recipe_badges import RecipeBadgeRow
from GUI.components.recipe_view import RecipeView
from GUI.dialogs.price_dialog import PriceDialog
from Meals.grocery_item import GroceryItem
from Meals.meal import Meal
from Meals.meal_plan import MealPlan
from Meals.meal_plan_notes import get_plan_notes



class MealResultsMixin:
    def _build_results(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(14)
        header = QHBoxLayout()

        heading = QVBoxLayout()
        title = QLabel("Your Meal Plan")
        title.setObjectName("pageTitle")
        heading.addWidget(title)
        self.meals_summary_label = QLabel()
        self.meals_summary_label.setObjectName("subtitle")
        heading.addWidget(self.meals_summary_label)
        header.addLayout(heading)
        header.addStretch()

        self.budget_status_label = QLabel()
        self.budget_status_label.setObjectName("budgetStatus")
        header.addWidget(self.budget_status_label)

        self.new_plan_button = QPushButton("New meal plan")
        self.new_plan_button.setObjectName("secondaryButton")
        self.new_plan_button.setToolTip("Start another plan. Its recipes stay in your "
                                        "recipe library.")
        self.new_plan_button.clicked.connect(self.start_new_plan)
        header.addWidget(self.new_plan_button)

        self.save_plan_button = QPushButton("Save Final Plan")
        self.save_plan_button.setObjectName("greenButton")
        self.save_plan_button.clicked.connect(self.save_current_plan)
        header.addWidget(self.save_plan_button)

        layout.addLayout(header)

        self.save_status_label = QLabel(
            "Swap meals as desired, then save your final plan."
        )
        self.save_status_label.setObjectName("subtitle")
        self.save_status_label.setWordWrap(True)
        layout.addWidget(self.save_status_label)

        summary = QFrame()
        summary.setObjectName("dashboardCard")
        summary_layout = QVBoxLayout(summary)
        summary_layout.setContentsMargins(24, 24, 24, 24)
        summary_layout.setSpacing(12)

        metrics = QHBoxLayout()
        self.total_label = QLabel()
        self.total_label.setObjectName("summaryValue")
        total_card = QFrame()
        total_card.setObjectName("budgetMetricCard")
        total_card_layout = QVBoxLayout(total_card)
        total_card_layout.addWidget(QLabel("Estimated cost"))
        total_card_layout.addWidget(self.total_label)
        metrics.addWidget(total_card)

        self.remaining_label = QLabel()
        self.remaining_label.setObjectName("budgetRemainingValue")
        remaining_card = QFrame()
        remaining_card.setObjectName("budgetMetricCard")
        remaining_card_layout = QVBoxLayout(remaining_card)
        remaining_card_layout.addWidget(QLabel("Remaining budget"))
        remaining_card_layout.addWidget(self.remaining_label)
        metrics.addWidget(remaining_card)
        summary_layout.addLayout(metrics)

        usage_header = QHBoxLayout()
        usage_title = QLabel("Budget used")
        usage_title.setObjectName("budgetMetricCaption")
        usage_header.addWidget(usage_title)
        usage_header.addStretch()
        self.budget_percentage_label = QLabel()
        self.budget_percentage_label.setObjectName("summaryValue")
        usage_header.addWidget(self.budget_percentage_label)
        summary_layout.addLayout(usage_header)

        self.budget_progress = QProgressBar()
        self.budget_progress.setRange(0, 100)
        self.budget_progress.setTextVisible(False)
        summary_layout.addWidget(self.budget_progress)
        layout.addWidget(summary)

        self.results_tabs = QTabWidget()
        self.results_tabs.setObjectName("mealResultsTabs")

        planned_page = QWidget()
        planned_page_layout = QVBoxLayout(planned_page)
        planned_page_layout.setContentsMargins(8, 8, 8, 8)
        planned_scroll = QScrollArea()
        planned_scroll.setWidgetResizable(True)
        planned_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.results_container = QWidget()
        self.results_layout = QVBoxLayout(self.results_container)
        self.results_layout.setContentsMargins(4, 4, 4, 8)
        self.results_layout.setSpacing(12)
        planned_scroll.setWidget(self.results_container)
        planned_page_layout.addWidget(planned_scroll)
        self.results_tabs.addTab(planned_page, "Planned Meals")

        shopping_page = QWidget()
        shopping_layout = QVBoxLayout(shopping_page)
        shopping_layout.setContentsMargins(8, 8, 8, 8)
        shopping_header = QHBoxLayout()
        self.shopping_total_label = QLabel()
        self.shopping_total_label.setObjectName("summaryValue")
        shopping_header.addWidget(self.shopping_total_label)
        shopping_header.addStretch()
        self.shopping_progress_label = QLabel()
        self.shopping_progress_label.setObjectName("subtitle")
        shopping_header.addWidget(self.shopping_progress_label)
        shopping_layout.addLayout(shopping_header)

        # fills up as items are ticked: what's in the basket, and the budget left
        self.basket_card = QFrame()
        self.basket_card.setObjectName("basketCard")
        basket_layout = QVBoxLayout(self.basket_card)
        basket_layout.setContentsMargins(16, 12, 16, 12)
        basket_layout.setSpacing(8)
        basket_text = QHBoxLayout()
        self.basket_label = QLabel()
        self.basket_label.setObjectName("basketValue")
        basket_text.addWidget(self.basket_label)
        basket_text.addStretch()
        self.basket_budget_label = QLabel()
        self.basket_budget_label.setObjectName("basketBudget")
        basket_text.addWidget(self.basket_budget_label)
        basket_layout.addLayout(basket_text)
        self.basket_progress = QProgressBar()
        self.basket_progress.setObjectName("basketProgress")
        self.basket_progress.setRange(0, 100)
        self.basket_progress.setTextVisible(False)
        basket_layout.addWidget(self.basket_progress)
        shopping_layout.addWidget(self.basket_card)

        shopping_scroll = QScrollArea()
        shopping_scroll.setWidgetResizable(True)
        shopping_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.shopping_list_container = QWidget()
        self.shopping_list_layout = QVBoxLayout(self.shopping_list_container)
        self.shopping_list_layout.setContentsMargins(4, 4, 4, 8)
        self.shopping_list_layout.setSpacing(10)
        shopping_scroll.setWidget(self.shopping_list_container)
        shopping_layout.addWidget(shopping_scroll)
        self.results_tabs.addTab(shopping_page, "Shopping List")
        layout.addWidget(self.results_tabs, 1)

        self._stack.addWidget(page)

        # the full recipe opens inside the planner (RECIPE_PAGE), with Back to the plan
        self.recipe_view = RecipeView(self._recipe_store)
        self.recipe_view.back_requested.connect(
            lambda: self._stack.setCurrentIndex(self.RESULTS_PAGE))
        self.recipe_view.saved_changed.connect(lambda *_: self.sync_saved_recipes())
        self._stack.addWidget(self.recipe_view)


    def _show_plan(self, meal_plan):
        self._current_meal_plan = meal_plan
        self._bought = {}       # a new plan starts with nothing bought
        self._plan_saved = False
        self.save_plan_button.setText("Save Final Plan")
        self.save_plan_button.setEnabled(True)
        self.save_status_label.setText(
            "Swap meals as desired, then save your final plan."
        )
        self._render_current_plan()
        self.status_label.clear()
        self._stack.setCurrentIndex(self.RESULTS_PAGE)


    def _render_current_plan(self):
        meal_plan = self._current_meal_plan
        if meal_plan is None:
            return

        total = meal_plan.total_cost()
        remaining = meal_plan.budget_remaining()
        plan_request = getattr(meal_plan, "request", None)
        budget = self._request_budget or getattr(plan_request, "budget", 0)
        percentage = int(round(total / budget * 100)) if budget > 0 else 0
        over_budget = budget > 0 and total > budget
        within_budget = budget > 0 and not over_budget

        self.meals_summary_label.setText(
            f"{len(meal_plan.meals)} meals planned for this week"
        )
        self.total_label.setText(f"${total:.2f}")
        self.remaining_label.setText(f"${remaining:.2f}")
        self.budget_percentage_label.setText(f"{percentage}%")
        self.budget_progress.setValue(max(0, min(100, percentage)))
        self.budget_status_label.setText(
            "Within budget" if within_budget
            else "Over budget" if over_budget
            else "Budget unavailable"
        )
        self.budget_status_label.setProperty("overBudget", over_budget)
        style = self.budget_status_label.style()
        style.unpolish(self.budget_status_label)
        style.polish(self.budget_status_label)

        self._clear_layout(self.results_layout)
        self._clear_layout(self.shopping_list_layout)
        self._save_buttons = []

        for index, meal in enumerate(meal_plan.meals, start=1):
            self.results_layout.addWidget(
                self._create_meal_card(index, meal, meal_plan)
            )

        if not meal_plan.spare_meals:
            empty_swaps = QLabel("No alternative meals are available to swap in.")
            empty_swaps.setObjectName("emptyState")
            self.results_layout.addWidget(empty_swaps)

        notes = get_plan_notes(meal_plan)
        if notes:
            notes_card = QFrame()
            notes_card.setObjectName("planNotesCard")
            notes_layout = QVBoxLayout(notes_card)
            notes_title = QLabel("Plan notes")
            notes_title.setObjectName("sectionTitle")
            notes_layout.addWidget(notes_title)
            for note in notes:
                note_label = QLabel(note)
                note_label.setWordWrap(True)
                notes_layout.addWidget(note_label)
            self.results_layout.addWidget(notes_card)
        self.results_layout.addStretch()
        self._render_shopping_list(meal_plan.shopping_list, total)


    def _create_meal_card(self, index, meal, meal_plan):
        card = QFrame()
        card.setObjectName("dashboardCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 16, 20, 16)
        card_layout.setSpacing(12)

        number = QLabel(f"MEAL {index}")
        number.setObjectName("mealNumber")
        card_layout.addWidget(number)

        meal_title = QLabel(meal.name.title())
        meal_title.setObjectName("mealTitle")
        meal_title.setWordWrap(True)
        card_layout.addWidget(meal_title)
        card_layout.addWidget(RecipeBadgeRow(meal))

        ingredients = list(getattr(meal, "ingredients", []))
        ingredient_names = [
            self._ingredient_name(ingredient)
            for ingredient in ingredients
            if self._ingredient_name(ingredient)
        ]
        preview = QLabel(
            ", ".join(name.title() for name in ingredient_names)
            if ingredient_names
            else "Ingredient details unavailable"
        )
        preview.setObjectName("mealIngredientPreview")
        preview.setWordWrap(True)
        card_layout.addWidget(preview)

        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setObjectName("mealCardSeparator")
        card_layout.addWidget(separator)

        details = QWidget()
        details_layout = QVBoxLayout(details)
        details_layout.setContentsMargins(0, 0, 0, 0)
        details_layout.setSpacing(8)
        if ingredients:
            for ingredient in ingredients:
                details_layout.addWidget(self._create_ingredient_row(ingredient))
        else:
            details_layout.addWidget(
                QLabel("Ingredient details are not available for this meal.")
            )
        details.hide()

        actions = QHBoxLayout()
        view_button = QPushButton("View ingredients")
        view_button.setObjectName("linkButton")
        view_button.setCheckable(True)
        view_button.toggled.connect(
            lambda expanded, panel=details, button=view_button:
                self._toggle_ingredient_details(expanded, panel, button)
        )
        actions.addWidget(view_button)
        actions.addStretch()

        if getattr(meal, "has_recipe", False):
            recipe_button = QPushButton("View recipe")
            recipe_button.setObjectName("secondaryButton")
            recipe_button.clicked.connect(
                lambda _checked=False, chosen=meal: self._open_recipe(chosen))
            actions.addWidget(recipe_button)
        if self._recipe_store is not None and getattr(meal, "has_recipe", False):
            saved = self._is_recipe_saved(meal)
            save_button = QPushButton("♥  Saved" if saved else "♡  Save")
            save_button.setObjectName("saveRecipeButton")
            save_button.setCheckable(True)
            save_button.setChecked(saved)
            save_button.setToolTip("Keep this recipe in My Recipes")
            save_button.clicked.connect(
                lambda _checked=False, chosen=meal: self._toggle_recipe_saved(chosen))
            actions.addWidget(save_button)
            self._save_buttons.append((meal, save_button))

        swap_button = QPushButton("Swap meal")
        swap_button.setObjectName("secondaryButton")
        can_swap = (
            bool(meal_plan.spare_meals)
            and self._meal_swapper is not None
            and not self._plan_saved
            and not getattr(self, "_mock_mode_active", False)
        )
        swap_button.setEnabled(can_swap)
        if not meal_plan.spare_meals:
            swap_button.setToolTip("No alternative meals are available.")
        elif self._meal_swapper is None:
            swap_button.setToolTip("Meal swapping is unavailable.")
        elif self._plan_saved:
            swap_button.setToolTip("The final plan has already been saved.")
        swap_button.clicked.connect(
            lambda _checked=False, meal_index=index - 1:
                self._swap_meal(meal_index)
        )
        actions.addWidget(swap_button)
        card_layout.addLayout(actions)
        card_layout.addWidget(details)
        return card


    # ---------- recipes ----------

    def _open_recipe(self, meal):
        self.recipe_view.show_meal(meal)
        self._stack.setCurrentIndex(self.RECIPE_PAGE)


    def _is_recipe_saved(self, meal):
        try:
            return self._recipe_store.is_saved(meal.name)
        except sqlite3.Error:
            return False


    def _toggle_recipe_saved(self, meal):
        try:
            if self._recipe_store.is_saved(meal.name):
                self._recipe_store.delete(meal.name)
            else:
                self._recipe_store.save(meal)
        except sqlite3.Error as error:
            QMessageBox.warning(self, "Recipe not saved", str(error))
        self.sync_saved_recipes()


    # updates the ♡ buttons in place (re-rendering would untick the shopping list),
    # e.g. after a recipe is saved from the recipe view or removed in My Recipes
    def sync_saved_recipes(self):
        for meal, button in getattr(self, "_save_buttons", []):
            saved = self._is_recipe_saved(meal)
            button.setChecked(saved)
            button.setText("♥  Saved" if saved else "♡  Save")


    def _create_ingredient_row(self, ingredient):
        row = QFrame()
        row.setObjectName("ingredientDetailRow")
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(10, 8, 10, 8)

        name = self._ingredient_name(ingredient)
        product = self._ingredient_value(ingredient, "product")
        price = self._ingredient_value(ingredient, "estimated_price_sgd")

        labels = QVBoxLayout()
        amount = ingredient.amount_text() if hasattr(ingredient, "amount_text") else ""
        name_label = QLabel((name.title() if name else "Ingredient")
                            + (f"  ·  {amount}" if amount else ""))
        name_label.setObjectName("ingredientName")
        labels.addWidget(name_label)
        if product:
            product_label = QLabel(product)
            product_label.setObjectName("ingredientProduct")
            product_label.setWordWrap(True)
            labels.addWidget(product_label)
        row_layout.addLayout(labels, 1)

        if isinstance(price, (int, float)):
            price_label = QLabel(f"${price:.2f}")
            price_label.setObjectName("ingredientPrice")
            row_layout.addWidget(price_label)
        return row


    @staticmethod
    def _ingredient_value(ingredient, field):
        if isinstance(ingredient, dict):
            return ingredient.get(field)
        return getattr(ingredient, field, None)


    def _ingredient_name(self, ingredient):
        name = self._ingredient_value(ingredient, "name")
        return name if isinstance(name, str) else ""


    @staticmethod
    def _toggle_ingredient_details(expanded, panel, button):
        panel.setVisible(expanded)
        button.setText("Hide ingredients" if expanded else "View ingredients")


    def _render_shopping_list(self, shopping_items, total):
        self.shopping_total_label.setText(
            f"Estimated total: ${total:.2f}"
        )
        self.shopping_checkboxes = []
        self._shopping_prices = []      # one per checkbox
        self._shopping_cards = []
        self._pantry_tags = []
        self.basket_card.setVisible(bool(shopping_items))

        if not shopping_items:
            empty_state = QLabel(
                "Nothing to buy. Your ingredients are covered by your pantry."
            )
            empty_state.setObjectName("emptyState")
            self.shopping_list_layout.addWidget(empty_state)
            self.shopping_progress_label.setText("0 items to buy")
            self.shopping_list_layout.addStretch()
            return

        for item in shopping_items:
            card = QFrame()
            card.setObjectName("shoppingItemCard")
            row_layout = QHBoxLayout(card)
            row_layout.setContentsMargins(16, 12, 16, 12)

            checkbox = QCheckBox(item.name.title())
            checkbox.setObjectName("shoppingItemCheck")
            checkbox.setAccessibleDescription(item.product)
            checkbox.setToolTip("Tick it when it's in your basket: it goes straight "
                                "into your pantry")
            # still ticked after a swap or save re-draws the list (not added twice)
            checkbox.setChecked(item.name in self._bought)
            checkbox.toggled.connect(
                lambda bought, box=checkbox, chosen=item: self._mark_bought(chosen, box, bought))
            checkbox.toggled.connect(self._update_shopping_progress)
            self.shopping_checkboxes.append(checkbox)
            self._shopping_prices.append(item.estimated_price_sgd or 0)
            self._shopping_cards.append(card)
            row_layout.addWidget(checkbox, 1)

            product = QLabel(item.product)
            product.setObjectName("shoppingProduct")
            product.setWordWrap(True)
            row_layout.addWidget(product, 2)

            mine = self._my_price(item.name)
            if mine is not None:
                tag = QLabel("Your price")
                tag.setObjectName("myPriceTag")
                tag.setToolTip(f"You set this price: {mine.where}"
                               + (", on promotion" if mine.on_promotion else ""))
                row_layout.addWidget(tag)

            pantry_tag = QLabel("✓ In pantry")
            pantry_tag.setObjectName("atHomeTag")
            pantry_tag.setVisible(checkbox.isChecked())
            self._pantry_tags.append(pantry_tag)
            row_layout.addWidget(pantry_tag)

            price = QLabel(f"${item.estimated_price_sgd:.2f}")
            price.setObjectName("ingredientPrice")
            row_layout.addWidget(price)
            if self._price_store is not None and not getattr(self, "_mock_mode_active", False):
                edit = QPushButton("✎")
                edit.setObjectName("editPriceButton")
                edit.setToolTip("Wrong price? Correct it: your price is used in every plan")
                edit.clicked.connect(lambda _checked=False, chosen=item: self._edit_price(chosen))
                row_layout.addWidget(edit)
            self.shopping_list_layout.addWidget(card)

        self.shopping_list_layout.addStretch()
        self._update_shopping_progress()


    # ---------- prices the user corrected ----------

    def _my_price(self, name):
        if self._price_store is None:
            return None
        try:
            return self._price_store.my_price(name)
        except sqlite3.Error:
            return None


    def _edit_price(self, item):
        dialog = PriceDialog(self._price_store, item.name, item.product,
                             item.estimated_price_sgd, self)
        if not dialog.exec():
            return
        if dialog.saved is not None:
            self._reprice_current_plan()
            self.save_status_label.setText(
                f"Saved: {item.name.title()} at ${dialog.saved.price:.2f} "
                f"({dialog.saved.where}). Every plan uses your price from now on.")
        elif dialog.reset:
            self.save_status_label.setText(
                f"{item.name.title()} goes back to the AI's estimate from your next plan.")
            self._render_current_plan()


    # the open plan, with the user's prices put in, so totals and the budget update now
    def _reprice_current_plan(self):
        plan = self._current_meal_plan
        if plan is None or self._price_store is None:
            return

        def repriced(meals):
            dicts = [meal.to_dict() for meal in meals]
            self._price_store.apply_to_meals(dicts)
            return [Meal.from_dict(meal) for meal in dicts]

        shopping = [{"ingredients": [item.to_dict() for item in plan.shopping_list]}]
        self._price_store.apply_to_meals(shopping)
        self._current_meal_plan = MealPlan(
            repriced(plan.meals),
            [GroceryItem(entry["name"], entry["product"], entry["estimated_price_sgd"])
             for entry in shopping[0]["ingredients"]],
            plan.request, repriced(plan.spare_meals))
        self._render_current_plan()


    # ticked: one pack goes into the pantry now; unticked (a mis-tap): it comes out again
    def _mark_bought(self, item, checkbox, bought):
        pantry = self._pantry_manager
        if getattr(self, "_mock_mode_active", False):
            pantry = None                  # demo plans never touch the real pantry
        try:
            if bought:
                self._bought[item.name] = pantry.add_bought(item.name) if pantry else None
            elif item.name in self._bought:
                if pantry:
                    pantry.remove_bought(item.name, self._bought[item.name])
                del self._bought[item.name]
        except (sqlite3.Error, OSError, ValueError, TypeError) as error:
            with QSignalBlocker(checkbox):
                checkbox.setChecked(not bought)
            QMessageBox.warning(self, "Pantry not updated",
                                f"Could not update {item.name.title()} in your pantry: {error}")
        for box, tag in zip(self.shopping_checkboxes, self._pantry_tags):
            tag.setVisible(box.isChecked())


    def _update_shopping_progress(self):
        total = len(self.shopping_checkboxes)
        checked = sum(item.isChecked() for item in self.shopping_checkboxes)
        self.shopping_progress_label.setText(
            f"{checked} of {total} items checked"
        )
        list_total = sum(getattr(self, "_shopping_prices", []))
        spent = sum(price for box, price in zip(self.shopping_checkboxes, self._shopping_prices)
                    if box.isChecked())
        to_buy = max(list_total - spent, 0)
        self.basket_label.setText(
            f"In your basket: ${spent:.2f}"
            + (f"  ·  ${to_buy:.2f} still to buy" if checked < total else "  ·  All bought!"))
        self.basket_progress.setValue(int(round(spent / list_total * 100)) if list_total else 0)

        plan = self._current_meal_plan
        budget = self._request_budget or getattr(getattr(plan, "request", None), "budget", 0)
        left = (budget or 0) - spent
        self.basket_budget_label.setText(
            "" if not budget
            else f"${left:.2f} of your ${budget:.2f} budget left" if left >= 0
            else f"${-left:.2f} over your ${budget:.2f} budget")
        self.basket_budget_label.setProperty("overBudget", left < 0)
        self._restyle(self.basket_budget_label)
        for box, card in zip(self.shopping_checkboxes, self._shopping_cards):
            card.setProperty("done", box.isChecked())    # ticked items fade out
            self._restyle(card)


    @staticmethod
    def _restyle(widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)


    @staticmethod
    def _clear_layout(layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()          # gone now, even before Qt deletes it
                widget.deleteLater()


    def _swap_meal(self, meal_index):
        if (
            self._current_meal_plan is None
            or self._meal_swapper is None
            or self._plan_saved
        ):
            return

        updated_plan = self._meal_swapper.swap(
            self._current_meal_plan,
            meal_index,
        )
        if updated_plan is None:
            QMessageBox.information(
                self,
                "No suitable replacement",
                "No other meal fits your budget and dietary requirements.",
            )
            return

        self._current_meal_plan = updated_plan
        self._render_current_plan()


    # replaces the current plan with a new one, after asking. The old plan's recipes
    # (planned and spare) are already in the recipe library, so nothing is lost
    def start_new_plan(self):
        if self.is_busy:
            return False
        if self._current_meal_plan is not None:
            keep_note = ("Its recipes, including the spare ones for swapping, stay in "
                         "My Recipes under All recipes.")
            if self._plan_saved:
                answer = AppMessageBox.question(
                    self, "Start a new meal plan?",
                    "Your current plan is saved in your history and will be closed. "
                    + keep_note,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                    labels={QMessageBox.StandardButton.Yes: "Start new plan", QMessageBox.StandardButton.No: "Keep this plan"})
                if answer != QMessageBox.StandardButton.Yes:
                    return False
            else:
                answer = AppMessageBox.question(
                    self, "Start a new meal plan?",
                    "Your current plan hasn't been saved. Save it to your history "
                    "before starting a new one? " + keep_note,
                    QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                    | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Save,
                    labels={QMessageBox.StandardButton.Save: "Save, then start new",
                            QMessageBox.StandardButton.Discard: "Start new without saving"})
                if answer == QMessageBox.StandardButton.Cancel:
                    return False
                if answer == QMessageBox.StandardButton.Save and not self.save_current_plan():
                    return False
        self._current_meal_plan = None
        self._plan_saved = False
        self._use_saved_recipes = False
        self._stack.setCurrentIndex(self.MODE_PAGE)
        return True


    def save_current_plan(self):
        if self._current_meal_plan is None:
            return False
        if self._plan_saved:
            return True
        if getattr(self, "_mock_mode_active", False):
            QMessageBox.information(self, "Demo mode", "Saving is disabled for mock plans.")
            return False
        if self._meal_plan_service is None:
            QMessageBox.critical(
                self,
                "Could not save meal plan",
                "Meal plan saving is unavailable.",
            )
            return False

        try:
            self._meal_plan_service.save_plan(self._current_meal_plan)
        except (OSError, RuntimeError, ValueError, sqlite3.Error) as error:
            QMessageBox.critical(
                self,
                "Could not save meal plan",
                str(error),
            )
            return False

        self._plan_saved = True
        self.save_plan_button.setText("Plan Saved")
        self.save_plan_button.setEnabled(False)
        self.save_status_label.setText("Your final meal plan was saved to history.")
        self._render_current_plan()
        return True


