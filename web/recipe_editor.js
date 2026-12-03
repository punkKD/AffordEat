"use strict";
// The recipe editor on the phone: #/recipe-edit (a new recipe) or #/recipe-edit/<name>.
// Editing your own recipe changes it; editing any other recipe saves your own copy and
// leaves the original alone. Same rules as the desktop editor (Recipes/recipe_edit.py).

const editLink = (name) => (name ? `#/recipe-edit/${encodeURIComponent(name)}` : "#/recipe-edit");

async function showRecipeEditor(name) {
  const data = await api("/recipe-editor" + (name ? `?name=${encodeURIComponent(name)}` : ""));
  const { options } = data;
  const recipe = data.recipe;
  const ed = {
    ...recipe,
    ingredients: recipe.ingredients.length ? recipe.ingredients
      : [blankIngredient(), blankIngredient(), blankIngredient()],
    steps: recipe.steps.length ? recipe.steps : ["", ""],
    ticked: new Set(data.equipment.ticked),
    others: [...data.equipment.others],
    words: data.equipment.words,
    dirty: false,
  };
  const pillName = Object.fromEntries([...options.appliances, ...options.cookware].map((p) => [p.id, p.name]));
  const heading = data.mode === "new" ? "New recipe"
    : data.mode === "own" ? `Edit ${titleCase(data.original)}` : `Your version of ${titleCase(data.original)}`;
  const note = data.mode === "new"
    ? "Write down a recipe you cook. It goes into your favourites, and plans from My Recipes can pick it."
    : data.mode === "own" ? "This is your own recipe, so your changes replace it."
      : "Your changes are saved as your own copy. The original recipe stays as it was.";

  // copies what's typed into ed, so redrawing keeps it
  const sync = () => {
    const root = $("#view");
    ed.name = $("#rName", root).value;
    ed.total_minutes = Number($("#rMinutes", root).value) || 0;
    ed.difficulty = Number($("#rDifficulty", root).value) || 0;
    root.querySelectorAll("[data-ing]").forEach((row) => {
      const item = ed.ingredients[Number(row.dataset.ing)];
      row.querySelectorAll("[data-key]").forEach((box) => { item[box.dataset.key] = box.value; });
    });
    root.querySelectorAll("[data-step]").forEach((box) => { ed.steps[Number(box.dataset.step)] = box.value; });
    ed.notes = $("#rNotes", root).value;
  };

  const pills = (list) => list.map((p) =>
    `<button class="chip" data-action="pill" data-id="${p.id}" aria-pressed="${ed.ticked.has(p.id)}">${esc(p.name)}</button>`).join("");

  const draw = (focus) => {
    const scroll = window.scrollY;
    const root = view(`
      <button class="button quiet back" data-action="cancel">‹ Cancel</button>
      <h1>${esc(heading)}</h1>
      <p class="muted">${esc(note)}</p>

      <section class="card editor">
        <h2>Basics</h2>
        <label class="field"><span>Name *</span>
          <input id="rName" type="text" maxlength="80" placeholder="e.g. Mum's Egg Fried Rice" value="${esc(ed.name)}"></label>
        <div class="field"><div class="row between">
          <span style="font-weight:600">Serves</span>
          <div class="stepper small-stepper"><button data-action="serv" data-d="-1" aria-label="Fewer servings">−</button>
          <output>${ed.servings}</output><button data-action="serv" data-d="1" aria-label="More servings">+</button></div>
        </div></div>
        <label class="field"><span>Total time (minutes)</span>
          <input id="rMinutes" type="number" inputmode="numeric" min="0" max="600" step="5" value="${ed.total_minutes || ""}" placeholder="e.g. 30"></label>
        <div class="field"><span style="font-weight:600;display:block;margin-bottom:6px">Spice</span>
          <div class="chips">${options.spice.map((label, level) =>
            `<button class="chip" data-action="spice" data-level="${level}" aria-pressed="${ed.spice_level === level}">${esc(label)}</button>`).join("")}</div></div>
        <label class="field" style="margin:0"><span>Difficulty</span>
          <select id="rDifficulty">${options.difficulty.map((label, level) =>
            `<option value="${level}" ${ed.difficulty === level ? "selected" : ""}>${esc(label)}</option>`).join("")}</select></label>
      </section>

      <section class="card editor">
        <h2>Equipment</h2>
        <p class="muted small">Tap what this recipe needs. Plans skip it if My Kitchen doesn't have it (a frying pan can stand in for a wok).</p>
        <p class="group-label">Appliances</p><div class="chips">${pills(options.appliances)}</div>
        <p class="group-label">Cookware</p><div class="chips">${pills(options.cookware)}</div>
        <p class="group-label">Other</p>
        <div class="chips">${ed.others.map((other, i) =>
          `<button class="chip" aria-pressed="true" data-action="other" data-i="${i}" aria-label="Remove ${esc(other)}">${esc(other)} ✕</button>`).join("")}
          <button class="chip add" data-action="addOther">+ Add other equipment</button></div>
      </section>

      <section class="card editor">
        <h2>Ingredients</h2>
        <p class="muted small">Amount takes 2, 0.5, ½ or 1 1/2. Price is the pack price, for your budget.</p>
        <datalist id="units">${options.units.map((u) => `<option value="${esc(u)}">`).join("")}</datalist>
        ${ed.ingredients.map((item, i) => `
          <div class="edit-row" data-ing="${i}">
            <div class="row">
              <input type="text" data-key="name" maxlength="60" placeholder="Ingredient, e.g. rice" value="${esc(item.name)}">
              <button class="icon-button" data-action="dropIng" data-i="${i}" aria-label="Remove this ingredient">✕</button>
            </div>
            <div class="row">
              <input type="text" data-key="amount" inputmode="decimal" maxlength="20" placeholder="Amount" value="${esc(item.amount)}">
              <input type="text" data-key="unit" list="units" maxlength="20" placeholder="Unit" value="${esc(item.unit)}">
              <div class="money-input"><input type="text" data-key="price" inputmode="decimal" maxlength="12" placeholder="Price" value="${esc(item.price)}"></div>
            </div>
            <input type="text" data-key="product" maxlength="100" placeholder="What to buy (optional)" value="${esc(item.product)}">
          </div>`).join("")}
        <button class="chip add" data-action="addIng">+ Add ingredient</button>
      </section>

      <section class="card editor">
        <h2>Method</h2>
        ${ed.steps.map((step, i) => `
          <div class="edit-row step-edit">
            <span class="step-number">${i + 1}</span>
            <textarea data-step="${i}" rows="3" maxlength="600" placeholder="What to do, e.g. Rinse the rice and cook it in the rice cooker.">${esc(step)}</textarea>
            <div class="step-buttons">
              <button class="icon-button" data-action="moveStep" data-i="${i}" data-d="-1" aria-label="Move step up" ${i === 0 ? "disabled" : ""}>↑</button>
              <button class="icon-button" data-action="moveStep" data-i="${i}" data-d="1" aria-label="Move step down" ${i === ed.steps.length - 1 ? "disabled" : ""}>↓</button>
              <button class="icon-button" data-action="dropStep" data-i="${i}" aria-label="Remove this step">✕</button>
            </div>
          </div>`).join("")}
        <button class="chip add" data-action="addStep">+ Add step</button>
      </section>

      <section class="card editor">
        <h2>Notes <span class="muted small">(optional)</span></h2>
        <textarea id="rNotes" rows="3" maxlength="1000" placeholder="Anything to remember, e.g. less salt next time, Mum adds a dash of sesame oil">${esc(ed.notes || "")}</textarea>
      </section>

      <p class="error-text" id="editError" hidden></p>
      <div class="actions sticky-actions">
        <button class="button secondary" data-action="cancel">Cancel</button>
        <button class="button" data-action="save">Save recipe</button>
      </div>
    `);
    window.scrollTo(0, scroll);
    root.oninput = () => { ed.dirty = true; };
    if (focus) {
      const box = $(focus, root);
      if (box) box.focus();
    }
    bind(root, handlers);
  };

  // tapping a pill changes the equipment; a pot or pan also ticks what heats it
  const change = (fn) => { sync(); fn(); ed.dirty = true; draw(); };
  const handlers = {
    cancel: () => {
      if (ed.dirty && !confirm("Leave without saving your changes?")) return;
      ed.dirty = false;
      if (history.length > 1) history.back();
      else location.hash = data.original ? recipeLink(data.original) : "#/recipes";
    },
    serv: (button) => change(() => { ed.servings = Math.min(12, Math.max(1, ed.servings + Number(button.dataset.d))); }),
    spice: (button) => change(() => { ed.spice_level = Number(button.dataset.level); }),
    pill: (button) => change(() => {
      const id = button.dataset.id;
      if (ed.ticked.has(id)) {
        ed.ticked.delete(id);
        return;
      }
      ed.ticked.add(id);
      const cookware = options.cookware.find((p) => p.id === id);
      (cookware ? cookware.needs : []).forEach((need) => ed.ticked.add(need));
    }),
    other: (button) => change(() => { ed.others.splice(Number(button.dataset.i), 1); }),
    addOther: () => {
      sync();
      const panel = sheet(`
        <h2>Other equipment</h2>
        <label class="field"><span>What else does it need?</span>
          <input id="otherName" type="text" maxlength="40" placeholder="e.g. mixing bowl, mortar and pestle"></label>
        <div class="actions"><button class="button secondary" data-action="close">Cancel</button>
          <button class="button" data-action="add">Add</button></div>`);
      const input = $("#otherName", panel);
      input.focus();
      const add = (button) => busy(button, async () => {
        const item = input.value.trim();
        if (!item) return;
        const found = await api("/recipe-editor/equipment", { method: "POST", body: { item } });
        panel.close();
        if (found.needs.length) {
          // a known one, e.g. "claypot", ticks its pills and is saved in its own words
          found.needs.forEach((need) => ed.ticked.add(need));
          ed.words.push({ word: found.word, needs: found.needs });
          toast(`${titleCase(found.word)} counts as ${found.needs.map((n) => pillName[n]).join(" and ")}`);
        } else if (!ed.others.some((o) => o.toLowerCase() === found.word.toLowerCase())) {
          ed.others.push(found.word.charAt(0).toUpperCase() + found.word.slice(1));
        }
        ed.dirty = true;
        draw();
      });
      input.addEventListener("keydown", (event) => { if (event.key === "Enter") add($("[data-action=add]", panel)); });
      bind(panel, { close: () => panel.close(), add });
    },
    addIng: () => {
      sync();
      ed.ingredients.push(blankIngredient());
      draw(`[data-ing="${ed.ingredients.length - 1}"] [data-key=name]`);
    },
    dropIng: (button) => change(() => { ed.ingredients.splice(Number(button.dataset.i), 1); }),
    addStep: () => {
      sync();
      ed.steps.push("");
      draw(`[data-step="${ed.steps.length - 1}"]`);
    },
    dropStep: (button) => change(() => { ed.steps.splice(Number(button.dataset.i), 1); }),
    moveStep: (button) => change(() => {
      const i = Number(button.dataset.i), j = i + Number(button.dataset.d);
      if (j < 0 || j >= ed.steps.length) return;
      [ed.steps[i], ed.steps[j]] = [ed.steps[j], ed.steps[i]];
    }),
    save: (button) => { sync(); saveRecipe(button, false); },
  };

  const saveRecipe = (button, saveAnyway) => busy(button, async () => {
    const error = $("#editError");
    error.hidden = true;
    let result;
    try {
      result = await api("/recipes/own", {
        method: "POST",
        body: {
          original: data.original, name: ed.name, servings: ed.servings,
          total_minutes: ed.total_minutes, spice_level: ed.spice_level, difficulty: ed.difficulty,
          ingredients: ed.ingredients, steps: ed.steps, ticked: [...ed.ticked],
          others: ed.others, words: ed.words, notes: ed.notes || "", save_anyway: saveAnyway,
        },
      });
    } catch (problem) {
      if (problem.message === "locked") throw problem;
      error.textContent = problem.message;
      error.hidden = false;
      error.scrollIntoView({ block: "center", behavior: "smooth" });
      return;
    }
    if (!result.saved) {
      const panel = sheet(`
        <h2>Your plans will skip this recipe</h2>
        <p class="muted">Meal plans leave out recipes that:</p>
        <ul>${result.warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>
        <div class="actions"><button class="button secondary" data-action="close">Go back</button>
          <button class="button" data-action="anyway">Save anyway</button></div>`);
      bind(panel, {
        close: () => panel.close(),
        anyway: (b) => { panel.close(); saveRecipe(b, true); },
      });
      return;
    }
    ed.dirty = false;
    toast("Recipe saved to your favourites");
    location.replace(recipeLink(result.name));
  });

  draw();
}

function blankIngredient() {
  return { name: "", amount: "", unit: "pcs", product: "", price: "", agar_agar: false };
}

// #/archived: own recipes the user deleted. Restore one, or delete it for good
async function showArchived() {
  const { recipes } = await api("/archived-recipes");
  const root = view(`
    <a class="button quiet back" href="#/recipes">‹ My Recipes</a>
    <h1>Archived</h1>
    <p class="muted">Recipes you deleted wait here. Plans don't use them. Restore one to bring it back with its notes and rating.</p>
    ${recipes.length ? recipes.map((r) => `
      <article class="card">
        <h3>${esc(titleCase(r.name))}</h3>
        <p class="muted small" style="margin:0">Deleted ${esc(shortDate(r.archived_at))} · ${esc(r.ingredient_names.map(titleCase).join(", "))}</p>
        <div class="actions">
          <button class="button danger" data-action="forever" data-name="${esc(r.name)}">Delete forever</button>
          <button class="button" data-action="restore" data-name="${esc(r.name)}">Restore</button>
        </div>
      </article>`).join("")
    : `<p class="muted center" style="padding:30px 0">Nothing archived.</p>`}
  `);
  const path = (button) => `/archived-recipes/${encodeURIComponent(button.dataset.name)}`;
  bind(root, {
    restore: (button) => busy(button, async () => {
      await api(path(button) + "/restore", { method: "POST" });
      toast("Restored to My Recipes");
      showArchived();
    }),
    forever: (button) => {
      if (!confirm(`Delete ${titleCase(button.dataset.name)} for good? This can't be undone.`)) return;
      busy(button, async () => {
        await api(path(button), { method: "DELETE" });
        toast("Deleted for good");
        showArchived();
      });
    },
  });
}
