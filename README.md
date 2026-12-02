# AffordEat (Smart-Grocer)

`Singapore Institute of Technology` · `Programming Fundamentals with DevOps` · `Year 1, Trimester 1` · `P11 Group 1`

## Credits and Origin

AffordEat began as the P11 Group 1 team project for **Programming Fundamentals with DevOps** (Year 1, Trimester 1) at the **Singapore Institute of Technology**, built by:

- Ng Shao Wei Jerry
- Tan Xing Hui Trexi
- Gan Yong Yi
- Lee Xie Loong
- Pung Kah Ding
- Lim Wee Liang Kelven

After the module ended, Pung Kah Ding ([@punkKD](https://github.com/punkKD)) continued it as a personal project, adding recipes and badges, My Recipes, cooking preferences and My Kitchen. Names in code comments mark each member's original work; the git history has the full record.

# Project Scope

## 1. Problem Statement and Target Users

Managing grocery expenses can be challenging, especially for young adults with a limited budget. Without proper meal planning, they may overspend, buy unnecessary groceries, or struggle to make use of ingredients that they already have, which can lead to food waste.

Our application is intended for students and young working adults who want a simpler way to plan their meals, reduce food waste, and manage their grocery spending within their budget.

## 2. User Inputs

Users will provide their weekly grocery budget, number of meals to plan for the week, ingredients they already have at home, and dietary restrictions or preferences. Users enter their preferences through terminal prompts or the GUI meal-planning form. The application validates the inputs before processing them, and asks again whenever an input is invalid.

**Meal planning inputs**

| Variable Name | Data Type | Example | Validation |
|---|---|---|---|
| `weekly_grocery_budget` | float | 40.00 | At least $5. A range such as "$30 to $50" is also accepted |
| `number_of_meals` | int | 5 | A whole number from 1 to 21 |
| `ingredients_at_home` | list | ["rice", "eggs", "garlic"] | Entered as pantry items separated by commas, or `none`. Unrecognised ingredients are kept only if the user confirms. Typed items are saved to the pantry |
| `dietary_requirements` | list | ["vegetarian"] | Asked once on first use and saved in the diet and allergy profile (see below), then applied to every plan. Never asked while planning (step by step, one message or from saved recipes) unless no profile is saved yet. Menu numbers separated by commas, such as `1, 6`. One main diet from vegetarian, vegan or pescatarian, combined with halal, kosher, gluten-free, dairy-free or egg-free. `0` for none |
| **<span style="color:green">plan_message</span>** | **<span style="color:green">str</span>** | **<span style="color:green">"I have $40 for 5 dinners and I already have eggs and rice"</span>** | **<span style="color:green">Menu option 2: the whole plan in one message. Missing fields are asked separately. The diet and allergies always come from the saved profile, so a diet in the message is ignored</span>** |
| **<span style="color:green">meal_to_swap</span>** | **<span style="color:green">int</span>** | **<span style="color:green">2</span>** | **<span style="color:green">A meal number in the plan, or `0` to keep the plan</span>** |
| **<span style="color:green">reuse_previous_inputs</span>** | **<span style="color:green">str</span>** | **<span style="color:green">"y"</span>** | **<span style="color:green">`y` or `n`</span>** |
| **<span style="color:green">remove_from_pantry</span>** | **<span style="color:green">str</span>** | **<span style="color:green">"y"</span>** | **<span style="color:green">`y` or `n`, asked when pantry items are left out of the typed list</span>** |

**<span style="color:green">Pantry item inputs</span>**

Asked for each item added through **Update my pantry items**, and for new pantry items typed while planning meals.

| Variable Name | Data Type | Example | Validation |
|---|---|---|---|
| **<span style="color:green">name</span>** | **<span style="color:green">str</span>** | **<span style="color:green">"eggs"</span>** | **<span style="color:green">Cannot be empty</span>** |
| **<span style="color:green">quantity</span>** | **<span style="color:green">float</span>** | **<span style="color:green">12</span>** | **<span style="color:green">More than 0; a whole number for pieces or a blank unit</span>** |
| **<span style="color:green">unit</span>** | **<span style="color:green">str</span>** | **<span style="color:green">"pcs"</span>** | **<span style="color:green">Optional; a recognised unit such as pcs, g, kg or L</span>** |
| **<span style="color:green">purchase_date</span>** | **<span style="color:green">date</span>** | **<span style="color:green">2026-11-17</span>** | **<span style="color:green">YYYY-MM-DD, DD/MM/YYYY or `today`; Enter for today</span>** |
| **<span style="color:green">expiry_date</span>** | **<span style="color:green">date</span>** | **<span style="color:green">2026-12-08</span>** | **<span style="color:green">Enter accepts the estimate from the shelf life table, or type the packaging date. Cannot be before the purchase date</span>** |
| **<span style="color:green">bought_more</span>** | **<span style="color:green">list</span>** | **<span style="color:green">["eggs"]</span>** | **<span style="color:green">Typed items already in the pantry that the user bought more of; Enter to skip</span>** |
| **<span style="color:green">remove_expired_item</span>** | **<span style="color:green">str</span>** | **<span style="color:green">"y"</span>** | **<span style="color:green">`y` or `n`, asked once for each pantry item that has expired</span>** |

**Diet, allergy and cooking profile inputs**

Asked the first time the app starts (terminal and GUI), saved in the `user_profile` table, and applied to every meal plan. Changed with main menu option **6. My diet, allergies & kitchen** or the GUI's **Diet & Allergies** page, which saves each change straight away. In the GUI, allergies are found by typing an allergy or a food (for example, `prawn` finds crustaceans); each one shows what it is, the foods to avoid, hidden sources such as sauces, and any matching pantry items. Known allergies come from `Profile/allergen_catalog.py`.

| Variable Name | Data Type | Example | Validation |
|---|---|---|---|
| `dietary_requirements` | list | ["vegetarian", "halal"] | Same rules as the meal planning input above |
| `allergies` | list | ["peanuts", "crustaceans"] | Separated by commas, or `none`. Letters, spaces, hyphens and apostrophes only; at most 20. A known allergy is saved under its catalogue name, so `prawns` is saved as `crustaceans` |
| `custom_restrictions` | list | [{"name": "No beef", "kind": "diet", "avoid": ["beef", "oxtail"]}] | GUI only. For allergies or diets the app doesn't list. A name (up to 40 characters, unique), allergy or dietary restriction, at least one food to avoid, and an optional note of up to 200 characters |
| `appliances` | list | ["stovetop", "rice_cooker"] | Menu numbers separated by commas, or `0` to skip. Stovetop, oven, microwave, rice cooker, air fryer, blender, steamer, slow/pressure cooker. None selected means recipes may use any appliance |
| `spice_tolerance` | int | 2 | `0` no chilli, `1` mild, `2` medium, `3` hot |
| `max_difficulty` | int | 1 | Cooking skill: `1` beginner, `2` home cook, `3` confident |

**My Kitchen inputs** (GUI page "My Kitchen", terminal menu option 9)

| Variable Name | Data Type | Example | Validation |
|---|---|---|---|
| `appliance_kind` | str | "microwave" | One of the eight appliance kinds above; `other` for equipment the app doesn't list |
| `brand`, `model` | str | "Panasonic", "NN-CD87" | Up to 40 characters each. A model is looked up online once (one AI call) and saved in the appliance catalogue, so adding the same model again needs no AI call |
| `best_for`, `can_do` | list | ["microwave", "bake"], ["grill"] | Feature keys only (boil, stir_fry, bake, steam, cook_rice, ...). `best_for` is what the appliance is designed for, `can_do` what it can also do. The user can tick or untick features before adding; their edits are kept for them and the catalogue keeps what was found online |
| `other_equipment` | str | "Bread maker" | Up to 40 characters, added with "+ Add other equipment" |

**Recipe inputs**

| Variable Name | Data Type | Example | Validation |
|---|---|---|---|
| `view_or_save_recipe` | str | "2" or "s2" | After a plan: a meal number to view its recipe, `s` and a number to save it to My Recipes, or `0` to continue |
| `view_or_remove_saved` | str | "1" or "d1" | Menu option 7: a number to view a saved recipe, `d` and a number to remove it, or `0` to go back |
| `plan_from_saved_recipes` | budget, int | 30, 5 | Menu option 8: the weekly budget and number of meals, then the rules pick from the saved recipes without the AI |

**<span style="color:green">Photo scanning inputs</span>**

| Variable Name | Data Type | Example | Validation |
|---|---|---|---|
| **<span style="color:green">scan_photo</span>** | **<span style="color:green">str</span>** | **<span style="color:green">"1" or "scans/fridge.jpg"</span>** | **<span style="color:green">A photo number from the `scans/` folder, or a path to an image</span>** |
| **<span style="color:green">wrong_items</span>** | **<span style="color:green">list</span>** | **<span style="color:green">[2, 4]</span>** | **<span style="color:green">Numbers of wrongly detected items to remove; Enter to add all</span>** |

The application saves each completed meal plan, grocery list, total ingredient cost, creation date, and corresponding user inputs in the `meal_plans` table in `smart_grocer.db`. On the next run, it displays the most recent saved plan and inputs, then offers to reuse those inputs or enter a fresh set.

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

<br><br>


# Setup and Evaluation Guide

Open **Windows PowerShell** in the Smart-Grocer project folder and start Docker Desktop in Linux containers mode. Docker includes Python and the application dependencies. The first build downloads dependencies, and live AI features require internet access and valid API credentials.

| Version | Entry point | Docker configuration | Instructions |
|---|---|---|---|
| Terminal | `main.py` | `Dockerfile`, `compose.yaml` | [Run the terminal in Docker](#run-the-terminal-in-docker) |
| GUI | `main_gui.py` | `Dockerfile.gui`, `compose.gui.yaml` | [Run the GUI in Docker](#run-the-gui-in-docker) |

Both versions can also run [directly with Python](#run-directly-with-python-without-docker). To check the same images on another computer, follow the [export and test steps](#test-exported-images-on-another-computer).

### Configure API Access

The terminal Compose file requires a local `.env` file. For a terminal menu or pantry test, an empty file is sufficient. The GUI can open its dashboard and pantry with or without that file. Configure an API key to test live AI features in either version.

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
| `[[vision]]` | Finding ingredients in a photo | Gemini, OpenRouter (Qwen-VL) |
| `[[appliance_lookup]]` | Looking up an exact appliance model (My Kitchen), once per model | Groq (with web search), Gemini |

Any service with an OpenAI-compatible API (OpenRouter, Groq, Together, Cerebras, DeepSeek, Mistral, OpenAI, or a local Ollama or LM Studio server) is added with `type = "openai"` and its `base_url`; Gemini uses `type = "gemini"`. To change a model without editing the file, set the variable named by its `model_env`, such as `OPENROUTER_MODEL`, `GROQ_MODEL`, `GEMINI_MODEL`, `OPENROUTER_VISION_MODEL` or `GEMINI_VISION_MODEL`. Model IDs must be available to the corresponding API account. The file also contains disabled entries for free local models through Ollama; set `enabled = true` to use them. To use a config file elsewhere, set `SMART_GROCER_AI_CONFIG` to its path.

Vision models write bounding boxes in different layouts, so each `[[vision]]` entry states its `box_format`: `yxyx_1000` for Gemini, `xyxy_1000` for Qwen3-VL or `xyxy_pixels` for Qwen2.5-VL.

Gemini photo scans get `GEMINI_VISION_ATTEMPTS` tries (2 if unset) of up to `GEMINI_VISION_TIMEOUT_SECONDS` each (5 if unset; the example file uses 1 try of 60 seconds). If every vision service fails, the app asks the user to type the items in instead. To scan a photo, copy it into the project's `scans/` folder first; the app lists the photos there, and saves a copy with each detected item boxed in `scans/detected/`.

### Run the Terminal in Docker

1. For the first run, [set up a local `.env` file](#configure-api-access) and build the terminal image:

   ```powershell
   docker compose build
   ```

2. Start the application:

   ```powershell
   docker compose run --rm smart-grocer
   ```

3. On the first run, enter your dietary requirements (for example `1` for vegetarian) and allergies (for example `peanuts`, or `none`). They are saved and used for every plan; change them later with option `6`.
4. Choose `1` (**Plan meals (step by step)**) to test live meal planning. A suggested first test is:

   | Prompt | Response |
   |---|---|
   | Weekly budget in SGD | `50` |
   | Number of meals | `5` |
   | Ingredients at home | `rice` |

5. After successful generation, the application displays the meal plan, grocery list, estimated cost and remaining budget, and saves the result.
6. From the main menu, choose `0` to exit.

The minimum budget is SGD 5, and the meal count must be between 1 and 21. AI outputs may vary between runs. For subsequent runs, repeat the `docker compose run` command above. Rebuild after changing the code, prompt or dependencies.

### Saved Data and Photos

Both Docker versions store meal history, pantry items, the diet and allergy profile, recipes and My Kitchen appliances in `/data/smart_grocer.db` on the named volume `smart-grocer-data`. The two versions share that volume on the same computer. A new computer creates its own volume on first run. Docker image archives contain the application and its dependencies, while each computer keeps its own saved data and credentials.

The terminal container is removed automatically when it exits. Stopping the GUI with `docker compose -f compose.gui.yaml down` removes its container and keeps the data volume. Use `down` without the `--volumes` flag to retain saved data.

Both versions also mount the project's `scans/` folder. Copy photos there before scanning. In the GUI file picker, open `/app/scans` to select one. The app saves annotated copies in `scans/detected/`.

When the terminal offers a saved meal plan:

1. Enter `y` to reuse its inputs, or `n` to enter new inputs.
2. When reusing inputs, select the fields to change.
3. Enter `0` to continue.

### Setup Troubleshooting

| Issue | Action |
|---|---|
| Docker command is not recognised, or the Docker engine cannot be reached | Install/start Docker Desktop, enable Linux containers and reopen PowerShell if necessary. |
| Compose configuration or `.env` cannot be found | Run the commands from the folder containing `compose.yaml` and complete [Configure API Access](#configure-api-access). |
| The build cannot download dependencies | Check the internet connection and retry `docker compose build` for the terminal or `docker compose -f compose.gui.yaml build` for the GUI. |
| The browser cannot connect to the GUI | Check `docker compose -f compose.gui.yaml ps` and `docker compose -f compose.gui.yaml logs --tail 30`. Open the browser link on the computer running the container. |
| Missing key, authentication, quota or model error | Check the API key, model access and account quota. Contact the maintainer if evaluation credentials need assistance. |
| One AI service fails and the next one is tried | Allow the fallback request to complete. If every service fails, the error lists each one's reason; check those keys, model IDs and the internet connection. |
| `AI provider config not found` or `is not valid TOML` | Restore `ai_providers.toml` from the repository, or check the line named in the error. |
| A saved meal plan cannot be read | Retain the database and contact the maintainer before editing or resetting it. |

For further assistance, contact P11 Group 1 through the course communication channel with the command used and the error message. Do not include API keys in screenshots or error reports.

### Alternative Run Command

After building the image, the following command runs the same application using the same saved-history volume:

```powershell
docker run --rm -it --env-file .env -e SMART_GROCER_DATA_DIR=/data --mount type=volume,source=smart-grocer-data,target=/data smart-grocer:latest
```

For this alternative, `.env` values should have no surrounding quotes or spaces around `=`. Include the volume mount each time; Docker Compose supplies it automatically when using the command in [Run the Terminal in Docker](#run-the-terminal-in-docker).

### Run Directly with Python (Without Docker)

Install Python 3.12 (the version used by the Docker image; 3.11 or newer is required), and open PowerShell in the project folder containing `main.py`. Configure `.env` as described in [Configure API Access](#configure-api-access). Docker Desktop is not needed for this method, but internet access and a valid API key are still required.

Create a virtual environment and install the required packages:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If `python` is not recognised but the Python launcher is available, use `py -3.12 -m venv .venv` for the first command. If neither command works, check that Python is installed and reopen PowerShell.

Start the application:

```powershell
.\.venv\Scripts\python.exe main.py
```

For subsequent runs, repeat only the start command. These commands use the virtual environment directly, so no activation command is needed. Rerun the package installation command if `requirements.txt` changes.

To run it in VS Code:

1. Select `.venv\Scripts\python.exe` using **Python: Select Interpreter**.
2. Open `main.py`.
3. Choose **Run Python File in Terminal**.

This runs the same application and allows input through the terminal.

By default, local runs save `smart_grocer.db` beside `main.py` and reload it on the next run. This database is separate from the Docker volume. If `SMART_GROCER_DATA_DIR` is set in the environment or `.env`, the application uses that folder instead.

### Test Exported Images on Another Computer

Build and export the version you want to test. Run these commands in the project folder on the computer building the images:

```powershell
# Terminal
docker compose build
docker image save -o smart-grocer-terminal.tar smart-grocer:latest

# GUI
docker compose -f compose.gui.yaml build
docker image save -o smart-grocer-gui.tar smart-grocer-gui:latest
```

On the second computer:

1. Start Docker Desktop in Linux containers mode.
2. Copy the TAR file and its matching Compose file into the same folder.
3. Open PowerShell in that folder.

For a simple test of the exported images, use another computer with the same CPU architecture.

#### Terminal

Copy `smart-grocer-terminal.tar` and `compose.yaml`. The following commands create an empty `.env` if needed, load the image, and open the terminal menu:

```powershell
if (-not (Test-Path .env)) {
    New-Item -ItemType File -Path .env | Out-Null
}
docker image load -i smart-grocer-terminal.tar
docker compose run --rm --pull never smart-grocer
```

1. Enter `0` and `none` for the first-run diet and allergy questions.
2. Choose `3` (**Update my pantry items**).
3. Choose `1` (**Add items**) and add a sample item such as rice.
4. Type `done` to finish adding items.
5. Enter `0` to return to the main menu.
6. Enter `0` again to exit.
7. Repeat the `docker compose run` command. The diet and allergy questions are not asked again.
8. Choose `5` (**View my pantry**) to confirm that the item is still there.

#### GUI

Copy `smart-grocer-gui.tar` and `compose.gui.yaml`. Load the image and start it from the local image store:

```powershell
docker image load -i smart-grocer-gui.tar
docker compose -f compose.gui.yaml up -d --no-build --pull never
```

1. [Open Smart-Grocer on the second computer](http://127.0.0.1:6080/vnc.html?autoconnect=1&resize=scale) and select **All set, continue** on the first-run **Diet & Allergies** page.
2. In **My Pantry**, enter a sample ingredient and select **Add to Pantry**.
3. Fill in the item details and save it.
4. Run the following commands:

   ```powershell
   docker compose -f compose.gui.yaml down
   docker compose -f compose.gui.yaml up -d --no-build --pull never
   ```

5. Reopen **My Pantry** and confirm the item is still listed.

If you test both versions on that computer, they can read the same pantry. For a live meal-planning or photo scan test, add valid credentials to a local `.env` using the [API setup](#configure-api-access).

## Run the Tests

The test suite uses predefined data and does not make AI requests. Open PowerShell in the project folder and run:

```powershell
python -m unittest discover -s tests -v
```

If using the virtual environment from [Run Directly with Python](#run-directly-with-python-without-docker), run:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

After building the corresponding image, run the existing tests inside it. The suite uses simulated AI responses and temporary data and runs without API keys or an existing database.

```powershell
# Terminal image
docker run --rm smart-grocer:latest python -m unittest discover -s tests -v

# GUI image
docker run --rm smart-grocer-gui:latest python -m unittest discover -s tests -v
```

Use the [GUI browser test](#gui) to check the rendered application and saved pantry data.

To check that the image starts the app with an empty database, run the following in PowerShell. The command selects the exit option after the menu opens. The temporary database is discarded when the container exits.

```powershell
"0" | docker run --rm -i --tmpfs /data smart-grocer:latest
```

## Desktop GUI

### Run the GUI in Docker

1. From the project folder, with Docker Desktop running in Linux containers mode, run:

   ```powershell
   docker compose -f compose.gui.yaml up --build
   ```

2. The container starts `main_gui.py`. [Open Smart-Grocer in your browser](http://127.0.0.1:6080/vnc.html?autoconnect=1&resize=scale) on the same computer.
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
