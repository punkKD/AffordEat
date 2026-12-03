# Changelog

What has been added to AffordEat, newest first, and what is planned but not built yet. The git history has every individual change.

AffordEat began as a team project at the Singapore Institute of Technology (see [Credits and Origin](README.md#credits-and-origin)). Everything below was added afterwards as a personal project.

## Not Built Yet

Planned, in the order they'll be built. Earlier items cost nothing to run, protect data or build on what's already there.

1. **Scanning an appliance's label** to find the exact model from a photo.

Not possible: reading **TikTok and Instagram links** directly. Paste the caption or use screenshots instead.

## 2026-12-03

### Shared Catalogue (Supabase)

- **Copies of AffordEat can share what they've learnt** through one free Supabase database (optional: set up with `Catalogue/supabase.sql` and two lines in `.env`, see the README).
- **Shared:** recipes the AI wrote, appliance models looked up online, and shared prices that 3+ people agreed on. **Never shared:** names, pantries, plans, diets, allergies, your own or imported recipes, or who paid what. Each copy is a random id, not a person.
- **Less AI:** catalogue recipes join the library, so **Plan from my recipes** has more to choose from; a model someone else looked up is found without the AI; catalogue prices ("Catalogue price") are used after your own and this server's shared prices.
- **Safe to hand out:** the publishable key can only read and add through checked functions, never change or delete.
- Syncs when the server starts and every 6 hours, and when the desktop opens; **Household → Shared catalogue** shows the last sync and has **Sync now**. Without Supabase, everything works as before.

### Shared Prices

- **What people on the same AffordEat paid is combined into one figure** for everyone, across households. No AI.
- **Protected against typos and odd shops:** one vote per person (their latest), from the last 60 days, promotions left out. The middle price is only used when at least 3 people from at least 2 households agree within 15% of it; prices further away are ignored.
- **Your household's own price always comes first**, then the cheapest shop's shared price, then the AI's estimate. Items using one say "Shared price" on the shopping list, and the price sheet shows what others paid at each shop, with how many people and the range, never who.
- **Each person can stop sharing** the prices they enter, in Household.
- When a price changes a shared figure, every household's open plan is updated.

### Receipt Scanning

- **Scan a receipt** on Scan Items, or from "What you paid" on the shopping list. One photo, or up to 3 of a long receipt, read in **1 AI call** (the same image AI as Scan Items). The photos aren't kept.
- **Check each line before anything is saved.** Each line is matched to your shopping list and the shop to a supermarket chain on the device, without more AI. Fix a name, pick the list item, or untick what you don't want used.
- **One receipt does three things:**
  - its prices become your prices (per pack, so "2 × $0.80" saves $0.80), used by every plan from then on;
  - what you bought goes into the pantry, and items on the shopping list are ticked as bought;
  - the total and item prices count towards what you paid for the current plan. A second receipt is added; scanning the same one again can replace what was entered.
- Without a current plan, a receipt still saves prices and fills the pantry.

### Fixes

- Reading recipe screenshots with Gemini no longer asks for its answer in the Scan Items (boxes) format.
- Screenshots joined on the phone are no longer shrunk again on the server, so small print stays readable.

### What You Actually Spent

- **Enter what you paid** for a saved plan: the receipt total, what single items cost, or both. On the desktop it's under the basket on the Shopping List tab; on the phone it's at the top of the Shopping tab. No AI.
- **Compared with the estimate the plan was saved with**, so correcting a price later doesn't move it. A receipt total is compared with the whole plan; item prices only with those items' estimates, e.g. "You paid $41.20 for the whole plan: $1.39 more than estimated (+3%)."
- **Past plans show what each plan cost**, and how far off the estimates have been across every plan with what you paid, e.g. "Across 4 plans with what you paid, you spent 6% more than estimated."
- Change or clear it at any time.

### Barcode Scanning

- **Scan a product's barcode** on Scan Items to add it to the pantry. No AI: it's looked up in Open Food Facts, a free, open database of food products. Only the barcode number is sent.
- **A general name for the pantry** is suggested, e.g. "jasmine rice" for "Songhe Thai Hom Mali Jasmine Rice 5 kg", so plans can use it. Change it if you like.
- **Products it doesn't know** (common for local brands) are named by hand once and remembered for your household. Products looked up before are known straight away, even offline.
- **How the barcode gets in:**
  - Android phones read it live from the camera.
  - Anywhere, you can type the number.
  - The desktop and iPhones read it from a photo. This needs the `zxing-cpp` package, now in `requirements.txt` and `requirements-server.txt` (see the README).

### A Tidier Shopping List

- **Sorted by supermarket section**, in the order you walk the shop: fruit and vegetables, meat and seafood, eggs, tofu and chilled, frozen, bread, rice and dry goods, cans and jars, sauces and spices, drinks. Worked out on the device from each item's name, no AI.
- **Share the list as text**, e.g. to a family chat: the phone opens its share menu, and the desktop copies it. Only what's still to buy is shared, with prices and the total.

### Dishes That Don't Have to Suit Everyone

- In a family-style spread, **tick who skips a dish**, e.g. a pork dish Mum (vegetarian) won't eat. That dish then only has to suit the others' diets, diet-type restrictions and spice level. The rest of the spread still suits everyone.
- **Allergies always count**, for every dish, since everything is cooked in one kitchen and shared at one table.
- Everyone keeps at least one dish, and every dish has someone to eat it. The plan shows who each dish isn't for.
- Each ingredient of a spread now says which dish it's for, so the app's own checks look at each dish separately. Still 1 AI call per plan.

### Nutrition for a Whole Plan

- **Every plan shows its nutrition** at the top of its meals: calories, protein, carbs and fat for an average meal, per person.
- Also shown: what each person eats across the whole plan, and how much of the energy comes from protein, carbs and fat. Meals that couldn't be counted are named.
- A guide for comparison: most adults need about 2,000 kcal a day, so a main meal is often 500–800 kcal. It's only shown, never used to change a plan.
- Worked out on the device from the same food table as each recipe's nutrition. No AI.

### Backups

- **A copy of the whole database every day**, the last 14 kept (`AFFORDEAT_BACKUP_DAYS` changes this), in a `backups` folder next to `affordeat.db`. On the NAS that's `nas-data/backups/`.
- **A copy each time the server starts**, before anything in the database is upgraded, so an update that goes wrong can be undone. The last 5 are kept.
- **Back up now**, and the latest backup, under Household for the first person only, since a copy holds every household's data. The desktop app also takes its daily copy when it opens.
- Each copy is checked before it replaces anything. To restore, stop AffordEat and put a copy back as `affordeat.db`.

### Guests

- **Save the people you cook for who don't use AffordEat**, e.g. Grandma on Sundays: a name, diet, allergies and spice level. No login needed. Saved in Household and shared by the household.
- **Tick them under "Who's eating?"** when they come. Their diet, allergies and spice level then count, and "Cooking for" goes up by one. When they're not ticked, their allergies don't limit your plans.

### Staying Up to Date on the Phone

- The phone app refreshes when you come back to it, and every 30 seconds on the home, plan and pantry screens, so what someone else in the household adds shows up without reloading. It waits while you're typing or have something open.

### Family Meals

- **Who's eating?** Tick the people in your household eating this plan, and add guests with "Cooking for". Recipes and the shopping list are for everyone eating.
- Everyone eating counts: all their diets apply (the strictest main diet, e.g. vegan over vegetarian), the mildest spice wins and the cook's skill is used. A meal anyone eating disliked is avoided. Everyone's allergies in the household always count.
- **Family-style spread.** Rice with shared dishes you choose: meat, fish or seafood, vegetables, soup, tofu or egg (up to 4). Pick none for a meat, a vegetable and a soup. The steps cook everything together, each saying which dish it's for. Still 1 AI call per plan.
- Spreads are kept like any recipe, so a family-style plan can be made from My Recipes without the AI.

### People and Households

- **Everyone has their own login link** (no passwords). The link the server prints is the first person's, and they keep everything saved before.
- **Households** share the pantry, My Kitchen, the recipes they write (with notes), meal plans, the shopping list and price corrections. Diet, allergies, cooking skill, spice, ratings and favourites stay each person's own.
- **Plans are safe for everyone.** A household's plans avoid every member's allergies.
- **Add someone** to get their link, or **join** a household with its invite code and bring a copy of your recipes. **Leaving** returns you to your own space with a copy of the recipes you wrote; the pantry and kitchen stay.
- On the phone, under Household on the home screen. On the desktop, a new Household page, which also chooses who uses this computer.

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
