# Changelog

What has been added to AffordEat, newest first, and what is planned but not built yet. The git history has every individual change.

AffordEat began as a team project at the Singapore Institute of Technology (see [Credits and Origin](README.md#credits-and-origin)). Everything below was added afterwards as a personal project.

## Not Built Yet

- **Shared prices and recipes.** Prices and recipes are only stored on your own device or NAS for now. A shared database would let many users' prices be combined into a reliable figure (the middle of several recent reports) and rely less on the AI.
- **Accounts.** There is one profile per server. Everyone who has the access link shares the same pantry, recipes and plans.
- **Nutrition for a whole plan.** Nutrition is shown for each recipe only, not added up for the week.
- **Scanning an appliance's label** to find the exact model from a photo.
- **TikTok and Instagram links.** These can't be read directly. Paste the caption or use screenshots instead.

## 2026-12-03

### Importing Recipes

- Import a recipe from a **recipe website** link. Most recipe sites include the recipe in a standard machine-readable form, which is read without the AI.
- Import from **pasted text**, such as a video's caption. The Ingredients and Method sections, or lines that look like them, are read without the AI.
- Import from **screenshots**: up to 6, read together in 1 AI call.
- Import from a **YouTube video**. This is opt-in: Gemini watches the public video (what's said, shown and written on screen) in 1 AI call.
- **Check before saving.** Every import opens in the recipe editor. Each ingredient shows its original words and is marked "Check" when something was guessed, such as a range or a converted unit.
- **Rough local price estimates** for imported ingredients, each with a range and where it came from:
  - your own price
  - the same ingredient in your recipes
  - similar ingredients
  - what most items cost
- Prices can then be kept and corrected as you shop, or filled in by the AI in 1 AI call.

### My Recipes

- **Ratings.** Give a recipe a thumbs up or down, or rate every meal when you finish a plan. Plans pick liked recipes first and disliked ones last, and the AI is told what you liked.
- **Archive.** Deleting your own recipe moves it to Archived, where it can be restored with its notes and rating, or deleted for good.
- **Notes** on your own recipes. They're optional and never sent to the AI.

### My Kitchen

- **Appliance abilities.** Say what an appliance can also do. For example, an air fryer that bakes counts as an oven when plans are made. This works for exact models too.

### Nutrition

- **Rough nutrition per serving:** calories, protein, carbs and fat, worked out locally from a table of about 130 foods. Shown as a badge and a card on desktop and phone.

### Phone Version and NAS

- **Web server for phones.** It shows the main screens: home, meal planning, shopping list ticks, recipes, pantry, My Kitchen, Diet & Allergies, Scan Items, past plans and the recipe editor.
- **Install it as an app** on the phone's home screen, with an icon, offline screens and a setup guide for first use.
- **Run it on a NAS with Tailscale** for a private HTTPS address that works from anywhere. A ready-made NAS folder and automatic updates from Gitea are included.
- **Reopen past plans** and cook one again with the latest prices.
- New **orange and pastel yellow** colour scheme. Green is kept for "good" (within budget, fresh, bought).

### Recipes and Planning

- **Recipe editor.** Write your own recipe, or save your own version of any recipe; the original stays unchanged.
- **My Recipes** as one list, with Favourites & mine and All tabs, filters (difficulty, time, spice, advance prep, fits my diet and kitchen, uses my pantry) and sorting.
- **Plan from my recipes** without the AI, using the same rules as AI plans.
- **Budget priority.** Choose between "Stay within budget" and "Best value" (up to 10% over for clearly better meals).
- **Appliances and cookware** kept apart, plus your own "other" appliances and equipment.
- The current plan is still there after the app restarts.

## 2026-12-02

### Planning and Shopping

- **Recipes with badges** for time, steps, equipment, difficulty, spice and "agar-agar" (eyeball it) amounts.
- **Servings** that scale a recipe's amounts.
- **Spare meals** to swap into a plan.
- **Shopping basket bar.** Ticked shopping items go into the pantry.
- **Budget ring** on the dashboard.
- **Your own prices.** Correct a price once and it's used in every plan from then on.
- Amounts in pieces and fractions everywhere (½, 1½).
- Reuse the latest plan when you plan in one sentence.

### Profile and Kitchen

- **Diet & Allergies:**
  - searchable allergies, with what each one includes
  - custom restrictions
  - all saved once and applied to every plan
- **My Kitchen:**
  - the appliances and cookware you have, plus how spicy and how hard you like your cooking
  - exact appliance models looked up online once and remembered

### AI and App

- **Choose your AI providers** in a settings file: free-tier providers first, a backup Gemini key, and busy services skipped.
- **Friendlier waiting:** loading messages that change, a frying-pan animation and a first-run welcome page.
- Renamed from Smart-Grocer to **AffordEat**.
- Now a desktop-only app (the terminal version was removed), with a light pastel theme.
