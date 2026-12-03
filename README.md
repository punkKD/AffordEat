# AffordEat

*Can I afford it? AffordEat plans good meals that fit your budget.*

`Singapore Institute of Technology` · `Programming Fundamentals with DevOps` · `Year 1, Trimester 1` · `P11 Group 1`

## Credits and Origin

AffordEat (first named Smart-Grocer) began as the P11 Group 1 team project for **Programming Fundamentals with DevOps** (Year 1, Trimester 1) at **Singapore Institute of Technology** in 2026, built by:

- Ng Shao Wei Jerry
- Tan Xing Hui Trexi
- Gan Yong Yi
- Lee Xie Loong
- Pung Kah Ding
- Lim Wee Liang Kelven

After the module ended, Pung Kah Ding ([@punkKD](https://github.com/punkKD)) continued it as a personal project: see [CHANGELOG.md](CHANGELOG.md) for everything added since, and what is planned. Names in code comments mark each member's original work; the git history has the full record.

# Project Scope

## 1. Problem Statement and Target Users

Managing grocery expenses can be challenging, especially for young adults with a limited budget. Without proper meal planning, they may overspend, buy unnecessary groceries, or struggle to make use of ingredients that they already have, which can lead to food waste.

Our application is intended for students and young working adults who want a simpler way to plan their meals, reduce food waste, and manage their grocery spending within their budget.

## 2. User Inputs

Users will provide their weekly grocery budget, number of meals to plan for the week, ingredients they already have at home, and dietary restrictions or preferences. Users enter them in the desktop app's meal-planning form. The application validates the inputs before processing them and explains any that are invalid.

**Meal planning inputs**

| Variable Name | Data Type | Example | Validation |
|---|---|---|---|
| `weekly_grocery_budget` | float | 40.00 | At least $5. A range such as "$30 to $50" is also accepted |
| `number_of_meals` | int | 5 | A whole number from 1 to 21 |
| `ingredients_at_home` | list | ["rice", "eggs", "garlic"] | Ticked from the pantry, or typed and separated by commas. Expired pantry items are left out |
| `dietary_requirements` | list | ["vegetarian"] | Asked once on first use and saved in the diet and allergy profile (see below), then applied to every plan. Never asked while planning (step by step, one message or from saved recipes) unless no profile is saved yet. One main diet from vegetarian, vegan or pescatarian, combined with halal, kosher, gluten-free, dairy-free or egg-free, or none |
| **<span style="color:green">plan_message</span>** | **<span style="color:green">str</span>** | **<span style="color:green">"I have $40 for 5 dinners and I already have eggs and rice"</span>** | **<span style="color:green">Plan Meals, one-sentence mode: the whole plan in one message. Missing fields are asked separately. The diet and allergies always come from the saved profile, so a diet in the message is ignored</span>** |
| **<span style="color:green">meal_to_swap</span>** | **<span style="color:green">int</span>** | **<span style="color:green">2</span>** | **<span style="color:green">Swap meal on a meal card replaces it with one of the 3 spare meals</span>** |
| **<span style="color:green">reuse_previous_inputs</span>** | **<span style="color:green">bool</span>** | **<span style="color:green">Yes</span>** | **<span style="color:green">Asked when a saved plan exists: reuse its inputs, or start fresh</span>** |

**<span style="color:green">Pantry item inputs</span>**

Entered on the **My Pantry** page, or reviewed after a photo scan.

| Variable Name | Data Type | Example | Validation |
|---|---|---|---|
| **<span style="color:green">name</span>** | **<span style="color:green">str</span>** | **<span style="color:green">"eggs"</span>** | **<span style="color:green">Cannot be empty</span>** |
| **<span style="color:green">quantity</span>** | **<span style="color:green">float</span>** | **<span style="color:green">12</span>** | **<span style="color:green">More than 0; a whole number for pieces or a blank unit</span>** |
| **<span style="color:green">unit</span>** | **<span style="color:green">str</span>** | **<span style="color:green">"pcs"</span>** | **<span style="color:green">Optional; a recognised unit such as pcs, g, kg or L</span>** |
| **<span style="color:green">purchase_date</span>** | **<span style="color:green">date</span>** | **<span style="color:green">2026-11-17</span>** | **<span style="color:green">A date, today by default</span>** |
| **<span style="color:green">expiry_date</span>** | **<span style="color:green">date</span>** | **<span style="color:green">2026-12-08</span>** | **<span style="color:green">Starts at the estimate from the shelf life table; change it to the packaging date. Cannot be before the purchase date</span>** |
| **<span style="color:green">remove_expired_item</span>** | **<span style="color:green">str</span>** | **<span style="color:green">"y"</span>** | **<span style="color:green">Remove it, Keep it (never asked again) or Ask me later; asked once for each item that has expired, when the app opens</span>** |

**Diet, allergy and cooking profile inputs**

Set on the **Diet & Allergies** page, which opens on first launch, and saved in the `user_profile` table for every meal plan. Each change is saved straight away. Allergies are found by typing an allergy or a food (for example, `prawn` finds crustaceans); each one shows what it is, the foods to avoid, hidden sources such as sauces, and any matching pantry items. Known allergies come from `Profile/allergen_catalog.py`.

| Variable Name | Data Type | Example | Validation |
|---|---|---|---|
| `dietary_requirements` | list | ["vegetarian", "halal"] | Same rules as the meal planning input above |
| `allergies` | list | ["peanuts", "crustaceans"] | Searched by allergy or food. Letters, spaces, hyphens and apostrophes only; at most 20. A known allergy is saved under its catalogue name, so `prawns` is saved as `crustaceans` |
| `custom_restrictions` | list | [{"name": "No beef", "kind": "diet", "avoid": ["beef", "oxtail"]}] | For allergies or diets the app doesn't list. A name (up to 40 characters, unique), allergy or dietary restriction, at least one food to avoid, and an optional note of up to 200 characters |
| `appliances` | list | ["stovetop", "rice_cooker"] | Chips on the **My Kitchen** page. Stovetop, oven, microwave, rice cooker, air fryer, blender, steamer, slow/pressure cooker. None selected means recipes may use any appliance |
| `spice_tolerance` | int | 2 | On Diet & Allergies: `0` no chilli, `1` mild, `2` medium, `3` hot |
| `max_difficulty` | int | 1 | Cooking skill on My Kitchen: `1` beginner, `2` home cook, `3` confident |

**My Kitchen inputs**

| Variable Name | Data Type | Example | Validation |
|---|---|---|---|
| `appliance_kind` | str | "microwave" | One of the eight appliance kinds above; `other` for equipment the app doesn't list |
| `brand`, `model` | str | "Panasonic", "NN-CD87" | Up to 40 characters each. A model is looked up online once (one AI call) and saved in the appliance catalogue, so adding the same model again needs no AI call |
| `best_for`, `can_do` | list | ["microwave", "bake"], ["grill"] | Feature keys only (boil, stir_fry, bake, steam, cook_rice, ...). `best_for` is what the appliance is designed for, `can_do` what it can also do. The user can tick or untick features before adding; their edits are kept for them and the catalogue keeps what was found online |
| `other_equipment` | str | "Bread maker" | Up to 40 characters, added with "+ Add other equipment" |

**Recipe inputs**

| Variable Name | Data Type | Example | Validation |
|---|---|---|---|
| `view_or_save_recipe` | button | View recipe, ♡ Save | On each meal card after a plan |
| `view_or_remove_saved` | button | View, Remove | On **My Recipes**, with Saved and All tabs and a search box |
| `receipt_total`, `paid` | float, dict | 41.20, {"ginger": 1.50} | **What you paid** for a saved plan, under the basket on the shopping list. Either or both; blanks are skipped; each amount from $0.01 to $10,000. Compared without the AI with the estimate the plan was saved with: a receipt total against the whole plan, item prices against those items. Past plans show how far off the estimates have been |
| `plan_from_saved_recipes` | budget, int | 30, 5 | **Plan from my recipes**: the weekly budget and number of meals, then the rules pick from the saved recipes without the AI |

**<span style="color:green">Photo scanning inputs</span>**

| Variable Name | Data Type | Example | Validation |
|---|---|---|---|
| **<span style="color:green">scan_photo</span>** | **<span style="color:green">file</span>** | **<span style="color:green">scans/fridge.jpg</span>** | **<span style="color:green">A JPG, PNG or WebP photo chosen on the **Scan Items** page</span>** |
| **<span style="color:green">wrong_items</span>** | **<span style="color:green">list</span>** | **<span style="color:green">milk, tofu</span>** | **<span style="color:green">Untick wrongly detected items before adding the rest</span>** |
| `barcode` | str | 8888196173409 | 8 to 14 digits with a correct check digit (EAN or UPC). Looked up in [Open Food Facts](https://world.openfoodfacts.org) without the AI; products it doesn't know are named by hand and remembered for the household |
| `receipt_photos` | file | 1 to 3 photos of one receipt | **Scan a receipt** on Scan Items or from **What you paid**: 1 vision AI call reads each line and the total. Every line is checked before use; ticked lines become your prices (per pack), go into the pantry (shopping-list items are ticked as bought) and count towards what you paid for the current plan. Photos aren't kept |

**Scanning barcodes.** On Android phones (Chrome), **Scan a barcode** reads it live from the camera. On the desktop and on iPhones, choose or take a photo of the barcode: this needs the `zxing-cpp` package (see [Run Directly with Python](#run-directly-with-python-without-docker); the Docker images install it). Anywhere, you can also type the number under the stripes.

The application saves each completed meal plan, grocery list, total ingredient cost, creation date, and corresponding user inputs in the `meal_plans` table in `affordeat.db`. When planning again, it offers to reuse the latest plan's inputs or start fresh.

## 3. Use of AI

With the user's data input above, the AI will generate multiple possible meal options. For each meal suggestion, the AI will provide the ingredients and estimate the quantities required. The AI will also retrieve online products and prices for required ingredients from relevant supermarkets, such as FairPrice.

The AI will return the meal options, required ingredients, estimated quantities, and price information in a structured format for the logic manager to evaluate. The table below shows an example of AI output for one possible meal. If the user requests 5 meals, the AI will generate 5 or more possible meal options for the logic manager to evaluate and select from.

**AI Output Example**

| Field | Value |
|---|---|
| Possible meal | Chicken Fried Rice |
| Ingredients required | Rice, eggs, chicken breast, garlic |
| Estimated quantities | Rice – 150g, Eggs – 2, Chicken breast – 200g, Garlic – 10g |
| Supermarket online product & price | Chicken breast 500g – $6.50 |
| Recipe | Servings, total minutes, advance prep (e.g. marinate overnight), steps, equipment, techniques, difficulty (1-3), spice level (0-3) and which ingredient amounts can be eyeballed (agar-agar) |

Each recipe shows icon badges (`GUI/assets/icons`, made by `tools/make_recipe_icons.py`), each with 3 levels:

| Badge | Level 1 | Level 2 | Level 3 |
|---|---|---|---|
| Time (clock) | 30 min or less | 31-60 min | over 1 hour |
| Steps (staircase) | 5 or fewer | 6-10 | 11 or more |
| Equipment (pots and pans) | 1 item | 2 items | 3 or more |
| Spice (chillies) | mild | medium | hot (no badge if not spicy) |
| Difficulty (chef hat) | easy | medium | hard |

A separate moon badge shows when a recipe needs 3 hours or more of advance prep, such as marinating overnight. An **Agar-agar** badge (Singlish for estimating by eye) shows when some amounts, such as garlic, soy sauce or chilli, don't need measuring; those ingredients are tagged "agar-agar" in the recipe. Difficulty is how hard the recipe is for a **beginner**, decided by its hardest technique or ingredient rather than by how many there are (`Meals/cooking_difficulty.py`): for example deep-frying, rempah from scratch, whole fish or squid are hard; searing, braising or shell-on prawns are medium; boiling, steaming and stir-frying are easy. The AI's own rating is used when nothing in the recipe is in the tables, and the higher of the two is kept.

## 4. Business Rules

The logic manager will apply the following rules to the AI-generated outputs to determine the final meal plan and grocery list:

1. **Check dietary requirements** — Remove any meal options that do not meet the user's dietary requirements.
2. **Check ingredients the user already has** — Compare the ingredients required for each meal with the ingredients the user already has. Ingredients already available will not be added to the grocery list.
3. **Check for duplicated ingredients** — Check the generated grocery list by AI for repeated ingredients and remove duplicates.
4. **Ensure meal variety** — The selected meals must be different and match the number of meals requested by the user.
5. **Calculate and check grocery cost** — Calculate the total grocery cost using the supermarket online prices from the AI output and ensure the final grocery list does not exceed the user's weekly budget by a lot.
6. **Ranking of meals by budget (AI output)** — Calculate the user's budget, and set a ranking from most affordable to most expensive meal the user can make (limit is <$5).
7. **Check budget feasibility** — Calculate average cost per meal, reject if it falls below a realistic minimum.
<br>
8. **<span style="color:green">Use expiring pantry items first (new)</span>** — Rank meals that use pantry items expiring within the next 7 days to the front, earliest expiry date first, so those ingredients are used before they spoil. When two meals share the same earliest expiry date, the one using more expiring items comes first.
9. **<span style="color:green">Check swapped meals (new)</span>** — When the user swaps a meal, the replacement is taken from the AI's spare meals. It must not already be in the plan, must pass the meal rules (such as dietary requirements), and must keep the plan within the weekly budget.
10. **<span style="color:green">Use only pantry items that have not expired (new)</span>** — Expired pantry items are not counted as ingredients at home, so their ingredients are added to the grocery list again.
11. **<span style="color:green">Stack matching pantry items (new)</span>** — A pantry item with the same ingredient (for example "egg" and "eggs"), a compatible unit and the same expiry date is added to the existing quantity. Otherwise it is saved as a separate batch.
12. **<span style="color:green">Validate pantry item details (new)</span>** — The item name cannot be empty, the quantity must be greater than 0 and a whole number for pieces, and the expiry date cannot be before the purchase date.
13. **<span style="color:green">Remind the user about expired items once (new)</span>** — The user is asked about an expired pantry item the first time it expires. Updating its expiry date resets the reminder.
14. **Remove meals containing the user's allergens or custom restrictions** — The saved allergies (with the foods that contain them) and custom restrictions are sent to the AI, and any meal whose ingredient name or product contains one of those foods (including hidden sources, such as satay sauce for peanuts or belacan for crustaceans) is removed. This is a best-effort word match, so users should still check product labels.
15. **<span style="color:green">Use only the user's appliances (new)</span>** — If the user picked their appliances, remove recipes whose equipment needs one they don't have (for example an oven bake for someone with a stove and a rice cooker). A steamer or slow cooker can be replaced by the stovetop. Exact models in My Kitchen add what their features cover, so a convection microwave that bakes also counts as an oven. Adding a model never narrows a kitchen where no appliances are picked.
16. **<span style="color:green">Respect spice tolerance (new)</span>** — Remove recipes spicier than the user's spice tolerance.
17. **<span style="color:green">Respect cooking skill (new)</span>** — Remove recipes whose beginner difficulty (hardest technique or ingredient) is above the user's cooking skill.
18. **<span style="color:green">Use shared prices only when people agree (new)</span>** — Prices entered by everyone on the same AffordEat server are combined (`Prices/shared_prices.py`): each person's latest price for an item at a shop (in store or online) from the last 60 days, promotions left out. The middle (median) is published only when at least 3 people from at least 2 households agree within 15% of it; prices further away are ignored. A household's own price always comes first, the cheapest shop's shared price next, then the AI's estimate. Anyone can stop sharing the prices they enter (Household).

<br><br>


# Setup and Evaluation Guide

Open **Windows PowerShell** in the AffordEat project folder and start Docker Desktop in Linux containers mode. Docker includes Python and the application dependencies. The first build downloads dependencies, and live AI features require internet access and valid API credentials.

| Version | Entry point | Docker configuration | Instructions |
|---|---|---|---|
| GUI | `main_gui.py` | `Dockerfile.gui`, `compose.gui.yaml` | [Run the GUI in Docker](#run-the-gui-in-docker) |

It can also run [directly with Python](#run-directly-with-python-without-docker). To check the same image on another computer, follow the [export and test steps](#test-exported-images-on-another-computer).

### Configure API Access

The app opens its dashboard and pantry with or without a `.env` file. Configure an API key to test live AI features.

Create `.env` from the supplied example if it does not already exist:

```powershell
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
}
```

Open `.env` in a text editor and add a key for at least one AI service. A service is used only when its key is set, so you can switch services just by adding or removing keys:

```dotenv
OPENROUTER_API_KEY=your_openrouter_key
GROQ_API_KEY=your_groq_key
GEMINI_API_KEY=your_gemini_key
```

Write values without quotes or spaces around `=`. Save the file as `.env`, not `.env.txt`, and keep credentials private. Please contact the maintainer if evaluation credentials are needed; the example file contains placeholders only.

#### Choosing and switching AI providers

`ai_providers.toml` lists the AI services in the order they are tried. If one fails or returns an unusable answer, the next one is used. Free tiers (Gemini, Groq) are tried first and the paid OpenRouter last, to keep costs near zero. There are four lists:

| List | Used for | Default order |
|---|---|---|
| `[[meal_planner]]` | Writing the meal plan | Gemini, Groq (with web search for prices), OpenRouter |
| `[[message_reader]]` | Reading a typed one-sentence request | Gemini, Groq, OpenRouter |
| `[[vision]]` | Finding ingredients in a photo, reading recipe screenshots and shop receipts | Gemini, OpenRouter (Qwen-VL) |
| `[[appliance_lookup]]` | Looking up an exact appliance model (My Kitchen), once per model | Groq (with web search), Gemini |

Any service with an OpenAI-compatible API (OpenRouter, Groq, Together, Cerebras, DeepSeek, Mistral, OpenAI, or a local Ollama or LM Studio server) is added with `type = "openai"` and its `base_url`; Gemini uses `type = "gemini"`. To change a model without editing the file, set the variable named by its `model_env`, such as `OPENROUTER_MODEL`, `GROQ_MODEL`, `GEMINI_MODEL`, `OPENROUTER_VISION_MODEL` or `GEMINI_VISION_MODEL`. Model IDs must be available to the corresponding API account. The file also contains disabled entries for free local models through Ollama; set `enabled = true` to use them. To use a config file elsewhere, set `AFFORDEAT_AI_CONFIG` to its path.

Vision models write bounding boxes in different layouts, so each `[[vision]]` entry states its `box_format`: `yxyx_1000` for Gemini, `xyxy_1000` for Qwen3-VL or `xyxy_pixels` for Qwen2.5-VL.

Gemini photo scans get `GEMINI_VISION_ATTEMPTS` tries (2 if unset) of up to `GEMINI_VISION_TIMEOUT_SECONDS` each (5 if unset; the example file uses 1 try of 60 seconds). If every vision service fails, the app asks the user to type the items in instead. To scan a photo, copy it into the project's `scans/` folder first; the app lists the photos there, and saves a copy with each detected item boxed in `scans/detected/`.

### Saved Data and Photos

The Docker version stores meal history, pantry items, the diet and allergy profile, recipes and My Kitchen appliances in `/data/affordeat.db` on the named volume `affordeat-data`. A new computer creates its own volume on first run. Docker image archives contain the application and its dependencies, while each computer keeps its own saved data and credentials.

Stopping the GUI with `docker compose -f compose.gui.yaml down` removes its container and keeps the data volume. Use `down` without the `--volumes` flag to retain saved data.

It also mounts the project's `scans/` folder. Copy photos there before scanning. In the GUI file picker, open `/app/scans` to select one. The app saves annotated copies in `scans/detected/`.

### Setup Troubleshooting

| Issue | Action |
|---|---|
| Docker command is not recognised, or the Docker engine cannot be reached | Install/start Docker Desktop, enable Linux containers and reopen PowerShell if necessary. |
| Compose configuration or `.env` cannot be found | Run the commands from the folder containing `compose.gui.yaml` and complete [Configure API Access](#configure-api-access). |
| The build cannot download dependencies | Check the internet connection and retry `docker compose -f compose.gui.yaml build`. |
| The browser cannot connect to the GUI | Check `docker compose -f compose.gui.yaml ps` and `docker compose -f compose.gui.yaml logs --tail 30`. Open the browser link on the computer running the container. |
| Missing key, authentication, quota or model error | Check the API key, model access and account quota. Contact the maintainer if evaluation credentials need assistance. |
| One AI service fails and the next one is tried | Allow the fallback request to complete. If every service fails, the error lists each one's reason; check those keys, model IDs and the internet connection. |
| `AI provider config not found` or `is not valid TOML` | Restore `ai_providers.toml` from the repository, or check the line named in the error. |
| A saved meal plan cannot be read | Retain the database and contact the maintainer before editing or resetting it. |

For further assistance, contact P11 Group 1 through the course communication channel with the command used and the error message. Do not include API keys in screenshots or error reports.

### Run Directly with Python (Without Docker)

Install Python 3.12 (the version used by the Docker image; 3.11 or newer is required), and open PowerShell in the project folder containing `main_gui.py`. Configure `.env` as described in [Configure API Access](#configure-api-access). Docker Desktop is not needed for this method, but internet access and a valid API key are still required.

Create a virtual environment and install the required packages:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If `python` is not recognised but the Python launcher is available, use `py -3.12 -m venv .venv` for the first command. If neither command works, check that Python is installed and reopen PowerShell.

Start the application:

```powershell
.\.venv\Scripts\python.exe main_gui.py
```

For subsequent runs, repeat only the start command. These commands use the virtual environment directly, so no activation command is needed. Rerun the package installation command if `requirements.txt` changes.

**Barcode photos need `zxing-cpp`.** Reading a barcode from a photo (on the desktop, and on iPhones, which can't scan barcodes live) uses the `zxing-cpp` package. It's in `requirements.txt` and `requirements-server.txt`, so the commands above install it. If you set up AffordEat before barcode scanning was added, install it once:

```powershell
.\.venv\Scripts\python.exe -m pip install zxing-cpp
```

Without it, everything else works: barcodes can still be typed, and Android phones scan them live with the camera.

To run it in VS Code:

1. Select `.venv\Scripts\python.exe` using **Python: Select Interpreter**.
2. Open `main_gui.py`.
3. Choose **Run Python File**.

By default, local runs save `affordeat.db` in the project folder and reload it on the next run. This database is separate from the Docker volume. If `AFFORDEAT_DATA_DIR` is set in the environment or `.env`, the application uses that folder instead.

### Test Exported Images on Another Computer

Build and export the image. Run these commands in the project folder on the computer building the images:

```powershell
docker compose -f compose.gui.yaml build
docker image save -o affordeat-gui.tar affordeat-gui:latest
```

On the second computer:

1. Start Docker Desktop in Linux containers mode.
2. Copy `affordeat-gui.tar` and `compose.gui.yaml` into the same folder.
3. Open PowerShell in that folder.

For a simple test of the exported image, use another computer with the same CPU architecture.

#### Check the GUI

Load the image and start it from the local image store:

```powershell
docker image load -i affordeat-gui.tar
docker compose -f compose.gui.yaml up -d --no-build --pull never
```

1. [Open AffordEat on the second computer](http://127.0.0.1:6080/vnc.html?autoconnect=1&resize=scale) and select **All set, continue** on the first-run **Diet & Allergies** page.
2. In **My Pantry**, enter a sample ingredient and select **Add to Pantry**.
3. Fill in the item details and save it.
4. Run the following commands:

   ```powershell
   docker compose -f compose.gui.yaml down
   docker compose -f compose.gui.yaml up -d --no-build --pull never
   ```

5. Reopen **My Pantry** and confirm the item is still listed.

For a live meal-planning or photo scan test, add valid credentials to a local `.env` using the [API setup](#configure-api-access).

## Run the Tests

The test suite uses predefined data and does not make AI requests. Open PowerShell in the project folder and run:

```powershell
python -m unittest discover -s tests -v
```

If using the virtual environment from [Run Directly with Python](#run-directly-with-python-without-docker), run:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

After building the image, run the tests inside it. The suite uses simulated AI responses and temporary data and runs without API keys or an existing database.

```powershell
docker run --rm affordeat-gui:latest python -m unittest discover -s tests -v
```

Use the [GUI browser test](#check-the-gui) to check the rendered application and saved pantry data.

## Desktop GUI

### Run the GUI in Docker

1. From the project folder, with Docker Desktop running in Linux containers mode, run:

   ```powershell
   docker compose -f compose.gui.yaml up --build
   ```

2. The container starts `main_gui.py`. [Open AffordEat in your browser](http://127.0.0.1:6080/vnc.html?autoconnect=1&resize=scale) on the same computer.
3. If a connection screen appears, select **Connect**.
4. Press **Ctrl+C** to stop the GUI.

The dashboard and pantry work without a key. Follow the [API setup](#configure-api-access) for live meal generation and photo scans.

To reopen the GUI after the image has been built, run:

```powershell
docker compose -f compose.gui.yaml up --no-build --pull never
```

Use `up --build` again after changing the code, prompt or dependencies. The GUI uses the [shared Docker volume and photo folder](#saved-data-and-photos).

### Run the GUI Directly

After setting up the virtual environment and installing the dependencies in [Run Directly with Python](#run-directly-with-python-without-docker), run:

```powershell
.\.venv\Scripts\python.exe main_gui.py
```

## Phone Version

AffordEat also runs as a web app that a phone opens in its browser: plans, the shopping list (with price corrections), recipes, pantry, My Kitchen and Diet & Allergies. The server (`server/`) uses the same services as the desktop app, and the phone screens are in `web/`.

### Where to Run It

The phone version needs one machine running the server. Your phone, tablet or another computer then opens it in a browser. Choose by how often that machine is on:

| Run the server on | Works when | Reach it from | How |
|---|---|---|---|
| **Your PC or laptop** | the PC is on and awake | the same Wi-Fi; anywhere with Tailscale | [On the Same Wi-Fi](#on-the-same-wi-fi) |
| **A NAS** (e.g. UGREEN, Synology) | always | anywhere with Tailscale | [On a NAS](#run-the-phone-version-on-a-nas-anywhere-with-tailscale) |
| **Any always-on computer with Docker**: a mini PC, an old laptop, a Raspberry Pi 4 or 5 (64-bit) | always | anywhere with Tailscale | the NAS steps; `compose.server.yaml` works on any Docker machine |

- **Any device can be the client.** Any phone, tablet or computer with a browser can use AffordEat: log it in to the same Tailscale account (or join the same Wi-Fi for the PC option) and open the link. Install it as an app on phones ([Install It as an App](#install-it-as-an-app)).
- **One server per household.** Each server has its own database. Two servers (e.g. your PC and the NAS) don't share their data; [`tools/make_nas_bundle.py`](tools/make_nas_bundle.py) copies the PC's database across once.
- **Everyone on the same server, each with their own login.** One server can hold several people and households. See [People and Households](#people-and-households).
- **Keeping the PC option running.** The server stops when the PC sleeps or the window closes. To start it with Windows, add a Task Scheduler task "At log on" that runs `.venv\Scripts\python.exe -m server` in the project folder, and set the PC not to sleep while it's plugged in.
- **Cloud servers** (a rented VM) also work with `compose.server.yaml`. Your AI keys and data would then live on someone else's computer, so a device at home is preferred.

### People and Households

Each person has their own login link. There are no passwords: opening the link on a phone signs that person in. The link the server prints when it starts is the first person's. That person owns everything saved before accounts existed.

Add people in **Household**, on the phone's home screen or in the desktop sidebar. Each new person gets a link to send them privately, and they join your household straight away. Someone who already uses this server can join instead with the household's **invite code**.

| Shared by the household | Each person's own |
|---|---|
| Pantry, My Kitchen (appliances, cookware, abilities), recipes you write (with notes), meal plans and the shopping list, price corrections | Diet and allergies, cooking skill and spice, ratings, favourites |

- **Allergies are safe for everyone.** A household's meal plans avoid every member's allergies, including allergy-type custom restrictions.
- **Who's eating** is chosen with each plan. The diets of everyone eating apply, and the mildest spice level wins. Plans can also be a **family-style spread**: rice with shared dishes you choose (a meat, a vegetable and a soup if you choose none). A dish can be **skipped by someone**, so it only has to suit the others' diets; allergies always count for every dish.
- **Guests** are people you cook for who don't use AffordEat, such as a grandparent who visits. Save their diet, allergies and spice level once in Household, then tick them under "Who's eating?" when they come. Their allergies only count in plans they're eating.
- **Leaving** sends you back to your own space, as you left it, with a copy of the recipes you wrote. The pantry and kitchen stay with the household. Joining can bring a copy of your recipes in.
- **Shared prices** go further than the household: what at least 3 people from 2 or more households on this server paid is combined into one figure (see business rule 18), shown as "Shared price" on the shopping list. No one sees who paid what, and each person can switch it off in Household. With the [shared catalogue](#shared-catalogue-optional-with-supabase), figures from other copies of AffordEat are used too ("Catalogue price").
- **A lost or shared link** can be replaced with **Get a new link**; the old one stops working. **New code** does the same for the invite code.
- **On the desktop**, "This computer is used by" picks the person. The desktop app shows everyone saved in its own `affordeat.db`.
- **Staying up to date.** What one person adds shows up for the others: the phone app refreshes when it's reopened and every 30 seconds on the home, plan and pantry screens, and desktop pages refresh when they're opened. A desktop app only sees the server's data when it runs on the same computer; the NAS keeps its own `affordeat.db`.

### On the Same Wi-Fi

```powershell
.\.venv\Scripts\python.exe -m server
```

Open the link it prints on your phone. The link carries the first person's access token (kept in `server_token.txt`), so only people with a link can use the app and its AI credits. Other people get their own links from Household. The desktop app and the server share the same `affordeat.db`.

If Tailscale is installed and logged in on the same computer, the server also prints its Tailscale link, which works from anywhere. Run `tailscale serve --bg 8000` once to get an HTTPS link.

Away from home, other people need Tailscale too. Either invite them to your tailnet, or share just this computer with their own Tailscale account from the Tailscale admin console. At home on the same Wi-Fi they need nothing extra.

### Run the Phone Version on a NAS (Anywhere, with Tailscale)

**Quickest way (e.g. a UGREEN NAS's Docker app):** run `python tools/make_nas_bundle.py`. It makes `dist/affordeat-nas`, a folder with only what the server needs, `docker-compose.yml`, a copy of your database, a `.env` with your AI keys and the NAS's address, and `NAS-SETUP.txt` with the steps. Add your Tailscale auth key to its `.env`, copy the folder to the NAS, and create a Docker project from it. The steps below are the same thing by hand.

`compose.server.yaml` runs the server on a NAS, or any always-on machine with Docker, next to a Tailscale container. AffordEat gets its own private address, `https://affordeat.<your-tailnet>.ts.net`, that only your own devices logged in to Tailscale can reach. Nothing is opened on the router.

1. Create a free Tailscale account and install Tailscale on your phone.
2. In the [Tailscale admin console](https://login.tailscale.com/admin/dns), turn on **MagicDNS** and **HTTPS certificates**.
3. Under **Settings > Keys**, generate a **reusable** auth key.
4. Copy the project folder to the NAS. In its `.env` (start from `.env.example`), set `TS_AUTHKEY` to the key and your AI keys. Set `AFFORDEAT_PUBLIC_URL` to `https://affordeat.<your-tailnet>.ts.net`; the tailnet name is shown on the DNS page of the admin console.
5. To keep your data, copy `affordeat.db` into a `nas-data` folder next to `compose.server.yaml`.
6. Start it, then read the link from the logs:

```bash
docker compose -f compose.server.yaml up -d --build
docker compose -f compose.server.yaml logs affordeat
```

The NAS keeps its own copy of the database in `nas-data/`. From then on, use the phone, or the same link in a browser on your PC; the desktop app keeps its separate copy. The `tailscale-state` folder holds the NAS's Tailscale login and stays out of git.

### Backups

AffordEat keeps copies of its database in a `backups` folder next to `affordeat.db` (on the NAS: `nas-data/backups/`):

- **Daily**, the last 14 (set `AFFORDEAT_BACKUP_DAYS` in `.env` to keep more or fewer). The phone server checks every hour; the desktop app takes one when it opens.
- **On every server start**, the last 5. An automatic update restarts the server, so a copy is always taken before an update changes the database.
- **Back up now** in Household. Only the first person (who runs the server) sees backups, because a copy holds every household's data.

To restore: stop AffordEat, rename `affordeat.db` (e.g. to `affordeat-broken.db`), copy a backup next to it as `affordeat.db`, and start it again. Now and then, copy the `backups` folder to another drive: a backup on the same disk doesn't survive that disk failing.

### Shared Catalogue (Optional, with Supabase)

Copies of AffordEat (for example your PC and your NAS, or friends who run their own) can swap what they've learnt through one free [Supabase](https://supabase.com) database, so each needs the AI less:

| Sent and received | Never sent |
|---|---|
| Recipes the AI wrote (without who skips which dish or what's in your pantry), appliance models looked up online, and shared prices (only figures that 3+ people agreed on) | Names, logins, pantries, plans, diets, allergies, your own recipes and notes, imported recipes, and who paid what |

Recipes from the catalogue join the recipe library, so **Plan from my recipes** has more to choose from without an AI call. A model someone else looked up is found without the AI. Catalogue prices are used after your household's own price and this server's shared price.

To set it up:

1. Create a free account at supabase.com and a new project (choose the Singapore region).
2. In the project, open **SQL Editor**, paste all of `Catalogue/supabase.sql` and press **Run**. Running it again is safe.
3. In **Project Settings → API**, copy the **Project URL** and the **publishable** key (it starts with `sb_publishable_`; an older project shows it as the `anon` key). Never use the secret or `service_role` key.
4. Add them to `.env` (and to the NAS's `.env`):

   ```
   SUPABASE_URL=https://your-project.supabase.co
   SUPABASE_KEY=sb_publishable_...
   ```

5. Restart AffordEat. The server syncs when it starts and every 6 hours; the desktop syncs once when it opens. **Household → Shared catalogue** (for the person who runs it) shows the last sync and has **Sync now**.

Free projects pause after about a week with little use. A NAS that syncs every 6 hours normally keeps it awake; if it pauses, restore it from the Supabase dashboard. When Supabase can't be reached, AffordEat carries on without it.

**Testing with friends.** The simplest way is to let them use your NAS: add each of them in Household (or let them start their own household and join with the invite code), and share the NAS with them in Tailscale. They only need the Tailscale app and the login link you send. Their plans use your AI keys, so set a spending limit with your AI providers. Only friends who run **their own copy** of AffordEat need the Supabase URL and publishable key, with their own AI keys; never send them your `.env`.

### Keep the NAS Up to Date (with Gitea)

If the NAS runs Gitea, push the project there and keep a clone on the NAS. The NAS then runs AffordEat from the clone, and one command updates it:

```bash
# on the PC
git push gitea main
# on the NAS (SSH), inside the clone
sudo sh tools/nas_update.sh
```

`tools/nas_update.sh` pulls the latest code (with the NAS's git, or a small git container if it has none), rebuilds the image and restarts AffordEat as the Docker project `affordeat`. `.env`, `nas-data/` and `tailscale-state/` are not in git, so updates never touch your keys, data or Tailscale login.

To have the NAS update itself, run `sudo sh tools/nas_update.sh auto-on` once. It starts the `affordeat-updater` container (`compose.updater.yaml`), which checks Gitea every 5 minutes and runs the update when there's a new commit. It survives reboots and firmware updates; `sudo docker logs affordeat-updater` shows what it did, and `auto-off` stops it. It uses the Docker socket to rebuild AffordEat, so anything pushed to the Gitea repository runs on the NAS: keep the repository private.

### Install It as an App

On the phone, open the **https://** link (the Tailscale one; a plain Wi-Fi `http://` link only works as a website, because phones only install apps from secure pages). Then:

- **Android (Chrome):** tap **Install** on the AffordEat home screen card, or **⋮ > Install app**.
- **iPhone (Safari):** tap **Share**, then **Add to Home Screen**. The installed app keeps its own login, so the first time it asks for the link: paste the `/login?token=` link into it.

The app opens full screen with its own icon. Its screens are kept on the phone (`web/sw.js`), so it opens even when the server is off and says it can't reach it; plans, prices and the pantry always come from the server.
