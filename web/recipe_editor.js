"use strict";
// The recipe editor on the phone: #/recipe-edit (a new recipe) or #/recipe-edit/<name>.
// Editing your own recipe changes it; editing any other recipe saves your own copy and
// leaves the original alone. Same rules as the desktop editor (Recipes/recipe_edit.py).

const editLink = (name) => (name ? `#/recipe-edit/${encodeURIComponent(name)}` : "#/recipe-edit");

// preset: an imported draft (POST /api/recipes/import), instead of loading a recipe
async function showRecipeEditor(name, preset = null) {
  const data = preset || await api("/recipe-editor" + (name ? `?name=${encodeURIComponent(name)}` : ""));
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
  const heading = data.mode === "new" ? "New recipe" : data.mode === "import" ? "Check the imported recipe"
    : data.mode === "own" ? `Edit ${titleCase(data.original)}` : `Your version of ${titleCase(data.original)}`;
  const note = data.mode === "new"
    ? "Write down a recipe you cook. It goes into your favourites, and plans from My Recipes can pick it."
    : data.mode === "import" ? "Fix anything read wrongly, then save it to your recipes."
    : data.mode === "own" ? "This is your own recipe, so your changes replace it."
      : "Your changes are saved as your own copy. The original recipe stays as it was.";
  // under an imported ingredient: what to check, its original words, where its price came from
  const hint = (item) => (item.line || item.check || item.price_note) ? `<p class="import-hint">${item.check
    ? `<b>Check:</b> ${esc(item.check)}${item.line ? " · " : ""}` : ""}${item.line ? `“${esc(item.line)}”` : ""}${item.price_note
    ? `<br>${esc(item.price_note)}` : ""}</p>` : "";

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
      ${data.checks ? `<section class="card import-note">
        <ul>${data.checks.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
        <p class="small" style="margin:8px 0">Prices are rough estimates (where each came from is under it). Keep them and correct prices as you shop, or:</p>
        ${data.ai_available ? `<button class="button secondary small" data-action="aiPrices">Get FairPrice prices with AI · 1 AI call</button>` : ""}
      </section>` : ""}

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
            ${hint(item)}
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
    root.oninput = (event) => {
      ed.dirty = true;
      // a price the user typed is kept when the AI prices the rest
      const row = event.target.closest("[data-ing]");
      if (row && event.target.dataset.key === "price") ed.ingredients[Number(row.dataset.ing)].price_basis = "typed";
    };
    if (focus) {
      const box = $(focus, root);
      if (box) box.focus();
    }
    bind(root, handlers);
  };

  // tapping a pill changes the equipment; a pot or pan also ticks what heats it
  const change = (fn) => { sync(); fn(); ed.dirty = true; draw(); };
  const handlers = {
    aiPrices: (button) => {
      sync();
      busy(button, async () => {
        const result = await api("/recipes/import/prices", { method: "POST", body: { ingredients: ed.ingredients } });
        ed.ingredients = result.ingredients;
        ed.dirty = true;
        draw();
        toast("FairPrice prices added. Check them before saving");
      });
    },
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

const YOUTUBE = /(^|\/\/|\.)(youtube\.com|youtu\.be)\//i;

// #/import: a recipe website's link, pasted text (e.g. a video's caption) or screenshots
// -> a draft in the editor to check. Links and text: no AI unless the user taps "Read it
// with AI" (1 AI call). Screenshots: always 1 AI call, for all of them together
async function showImport() {
  state.importMode = state.importMode || "link";
  state.importShots = state.importShots || [];
  const mode = state.importMode;
  const options = await api("/recipe-import");
  const shots = state.importShots;
  const thumbs = shots.map((file, i) => `<figure><img src="${URL.createObjectURL(file)}" alt="Screenshot ${i + 1}">
    <button class="icon-button" data-action="dropShot" data-i="${i}" aria-label="Remove screenshot ${i + 1}">✕</button></figure>`).join("");
  const root = view(`
    <a class="button quiet back" href="#/recipes">‹ My Recipes</a>
    <h1>Import a recipe</h1>
    <p class="muted">From a recipe website, text you copied (such as a video's caption) or screenshots. You check it before it's saved.</p>
    <div class="segmented">
      <button data-action="mode" data-mode="link" aria-pressed="${mode === "link"}">Link</button>
      <button data-action="mode" data-mode="text" aria-pressed="${mode === "text"}">Text</button>
      <button data-action="mode" data-mode="shots" aria-pressed="${mode === "shots"}">Screenshots</button>
    </div>
    <section class="card">
      ${mode === "link" ? `<label class="field"><span>Recipe page link</span>
          <input id="impUrl" type="url" inputmode="url" maxlength="2000" placeholder="https://..." value="${esc(state.importUrl || "")}"></label>
        <div id="linkAction"></div>`
      : mode === "text" ? `<label class="field"><span>The recipe</span>
          <textarea id="impText" rows="12" maxlength="20000" placeholder="Paste the name, ingredients and steps">${esc(state.importText || "")}</textarea></label>
        <button class="button wide" data-action="read">Read recipe · no AI</button>`
      : options.images ? `<p class="muted small" style="margin-top:0">Screenshots of a recipe, e.g. from a video or an app. Up to ${options.max_images}, read together in <b>1 AI call</b>.</p>
        <div class="shot-thumbs">${thumbs}</div>
        ${shots.length < options.max_images ? `<label class="button secondary wide">${shots.length ? "+ Add more" : "Choose screenshots"}
          <input id="impShots" type="file" accept="image/*" multiple hidden></label>` : ""}
        <button class="button wide" data-action="readShots" style="margin-top:10px" ${shots.length ? "" : "disabled"}>Read ${shots.length > 1 ? `${shots.length} screenshots` : "screenshot"} with AI · 1 AI call</button>`
      : `<p class="muted" style="margin:0">Reading screenshots needs an image AI key, the same one Scan Items uses (e.g. GEMINI_API_KEY in .env).</p>`}
    </section>
    <div id="impResult"></div>
  `);
  // a YouTube link is watched by Gemini (opt-in, 1 big AI call); other links read free
  const linkAction = () => {
    const box = $("#linkAction");
    if (!box) return;
    const url = $("#impUrl").value.trim();
    box.innerHTML = YOUTUBE.test(url) ? (options.video
      ? `<p class="muted small">Gemini watches the video: what's said, shown and written on screen. It's <b>1 AI call</b>, but a big one, and takes a minute or two (longer videos take longer). Only public videos work.</p>
        <button class="button wide" data-action="video">Watch the video with AI · 1 AI call</button>`
      : `<p class="muted small">Watching YouTube videos needs a Gemini key (GEMINI_API_KEY in .env). You can paste the video's description as text instead.</p>`)
      : `<p class="muted small">Recipe websites work best. TikTok and Instagram can't be read: paste the caption as text, or use screenshots.</p>
        <button class="button wide" data-action="read">Read recipe · no AI</button>`;
  };
  linkAction();
  if ($("#impUrl")) $("#impUrl").addEventListener("input", linkAction);
  const keep = () => {
    if ($("#impUrl")) state.importUrl = $("#impUrl").value.trim();
    if ($("#impText")) state.importText = $("#impText").value;
  };
  const show = (result) => {
    if (result.found) return showRecipeEditor(null, result.editor);
    $("#impResult").innerHTML = `<section class="card">
      <p class="warning" style="margin-top:0">${esc(result.message)}</p>
      ${result.can_use_ai ? `<p class="muted small">The AI can try to read it. This uses 1 AI call.</p>
        <button class="button secondary wide" data-action="ai">Read it with AI · 1 AI call</button>`
        : `<p class="muted small">Try ${mode === "shots" ? "clearer screenshots" : "pasting just the ingredients and steps"}.</p>`}</section>`;
  };
  const read = (button, useAi) => {
    keep();
    busy(button, async () => {
      const body = mode === "link" ? { url: state.importUrl || "" } : { text: state.importText || "" };
      show(await api("/recipes/import", { method: "POST", body: { ...body, use_ai: useAi } }));
    });
  };
  const picker = $("#impShots");
  if (picker) picker.addEventListener("change", () => {
    state.importShots = [...shots, ...picker.files].slice(0, options.max_images);
    showImport();
  });
  bind(root, {
    mode: (button) => { keep(); state.importMode = button.dataset.mode; showImport(); },
    read: (button) => read(button, false),
    ai: (button) => read(button, true),
    video: (button) => {
      keep();
      busy(button, async () => {
        button.textContent = "Watching the video… this takes a minute or two";
        try {
          show(await api("/recipes/import", { method: "POST", body: { url: state.importUrl, video: true } }));
        } finally {
          if (button.isConnected) button.textContent = "Watch the video with AI · 1 AI call";
        }
      });
    },
    dropShot: (button) => { shots.splice(Number(button.dataset.i), 1); showImport(); },
    readShots: (button) => busy(button, async () => {
      button.textContent = "Reading… this takes a moment";
      const picture = await combineShots(shots);
      const response = await fetch("/api/recipes/import/images", { method: "POST", body: picture,
        headers: { "Content-Type": "image/jpeg" } });
      const result = await response.json().catch(() => ({}));
      if (response.status === 401) { showLocked(); return; }
      if (!response.ok) {
        button.textContent = "Try again · 1 AI call";
        throw new Error(result.detail || `Couldn't read them (${response.status}).`);
      }
      show(result);
    }),
  });
}

// the screenshots side by side, in rows of up to 3, as one JPEG (like
// Recipes/recipe_import.combine_images), so the AI reads them in one call. Receipts
// (web/receipt.js) allow bigger pictures, as their print is small
async function combineShots(files, most = [1000, 2000], limit = 2400) {
  const pictures = [];
  for (const file of files) {
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, most[0] / bitmap.width, most[1] / bitmap.height);
    pictures.push({ bitmap, width: Math.round(bitmap.width * scale), height: Math.round(bitmap.height * scale) });
  }
  const gap = 16, columns = Math.min(3, pictures.length);
  const rows = [];
  for (let i = 0; i < pictures.length; i += columns) rows.push(pictures.slice(i, i + columns));
  const width = Math.max(...rows.map((row) => row.reduce((sum, p) => sum + p.width, 0) + gap * (row.length - 1)));
  const height = rows.reduce((sum, row) => sum + Math.max(...row.map((p) => p.height)), 0) + gap * (rows.length - 1);
  const fit = Math.min(1, limit / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * fit);
  canvas.height = Math.round(height * fit);
  const draw = canvas.getContext("2d");
  draw.fillStyle = "#fff";
  draw.fillRect(0, 0, canvas.width, canvas.height);
  let top = 0;
  for (const row of rows) {
    let left = 0;
    for (const p of row) {
      draw.drawImage(p.bitmap, left * fit, top * fit, p.width * fit, p.height * fit);
      left += p.width + gap;
    }
    top += Math.max(...row.map((p) => p.height)) + gap;
  }
  return new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.85));
}
