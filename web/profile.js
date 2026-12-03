"use strict";
// My Kitchen and Diet & Allergies (#/kitchen, #/diet). Uses the helpers in app.js;
// the same profile and kitchen as the desktop pages (server/profile_routes.py)

// draws a screen again after a change, keeping the scroll position
function redraw(draw, data) {
  const scroll = window.scrollY;
  draw(data);
  window.scrollTo(0, scroll);
}

// ---------- My Kitchen ----------

async function showKitchen(data) {
  data = data || await api("/kitchen");
  const pills = (items, group) => items.map((item) =>
    `<button class="chip" data-action="toggle" data-group="${group}" data-key="${item.key}"
      aria-pressed="${item.on}">${esc(item.label)}</button>`).join("");
  const others = (kind, label) => data.others[kind].map((other) =>
    `<button class="chip" data-action="removeOther" data-id="${other.id}" data-name="${esc(other.name)}"
      aria-pressed="true" aria-label="${esc(other.name)}, tap to remove">${esc(other.name)} ✕</button>`).join("")
    + `<button class="chip add" data-action="addOther" data-kind="${kind}">+ ${label}</button>`;
  const capital = (text) => (text ? text[0].toUpperCase() + text.slice(1) : "");
  const skills = Object.entries(data.skill_options).map(([level, text]) => {
    const [label, description] = text.split(": ");
    return [Number(level), label, capital(description)];
  });

  const root = view(`
    <a class="button quiet back" href="#/home">‹ Home</a>
    <h1>My Kitchen</h1>
    <p class="muted">Plans only suggest recipes you can make with these. If nothing is
    ticked in a section, any is assumed.</p>
    <section class="card">
      <h2>Appliances</h2>
      <div class="chips">${pills(data.appliances, "appliances")}${others("other_appliance", "Add other appliance")}</div>
      ${data.appliances.some((a) => a.on) ? `<p class="group-label">What they can also do</p>
        ${data.appliances.filter((a) => a.on).map((a) => `
          <div class="ability-row">
            <span><b>${esc(a.label)}</b> · ${a.ability_labels.length
              ? "also " + esc(a.ability_labels.map((l) => l.toLowerCase()).join(", "))
              : "just what it usually does"}</span>
            <button class="button quiet small" data-action="abilities" data-key="${a.key}">${a.ability_labels.length ? "Edit" : "+ More"}</button>
          </div>`).join("")}` : ""}
    </section>
    <section class="card">
      <h2>Pots, pans and trays</h2>
      <div class="chips">${pills(data.cookware, "cookware")}${others("other", "Add other equipment")}</div>
    </section>
    <section class="card">
      <h2>Cooking skill</h2>
      <div class="chips">${skills.map(([level, label]) =>
        `<button class="chip" data-action="skill" data-level="${level}" aria-pressed="${level === data.skill}">${esc(label)}</button>`).join("")}</div>
      <p class="muted small" style="margin:8px 0 0">${esc(skills.find(([level]) => level === data.skill)?.[2] || "")}</p>
    </section>
    <section class="card">
      <div class="row between"><h2 style="margin:0">Your exact models</h2>
        <button class="button small" data-action="addModel">+ Add</button></div>
      <p class="muted small" style="margin-top:6px">Recipes prefer what each one is best for.</p>
      ${data.models.length ? data.models.map((m) => `
        <div class="list-row">
          <div style="flex:1;min-width:0"><b>${esc(m.name)}</b> <span class="tag plain">${esc(m.kind_label)}</span>
            ${modelDetails(m)}</div>
          <button class="button quiet small" data-action="editModel" data-id="${m.id}">Edit</button>
          <button class="icon-button" data-action="removeModel" data-id="${m.id}" data-name="${esc(m.name)}"
            aria-label="Remove ${esc(m.name)}">✕</button>
        </div>`).join("") : `<p class="muted small">None yet.</p>`}
    </section>
  `);

  const save = (button, body) => busy(button, async () => {
    redraw(showKitchen, await api("/kitchen/cooking", { method: "PUT", body }));
  });
  bind(root, {
    toggle: (button) => {
      const group = button.dataset.group;
      const keys = data[group].filter((item) => item.on !== (item.key === button.dataset.key))
        .map((item) => item.key);
      save(button, { [group]: keys });
    },
    skill: (button) => save(button, { max_difficulty: Number(button.dataset.level) }),
    addOther: (button) => kitchenOtherSheet(button.dataset.kind),
    removeOther: (button) => {
      if (!confirm(`Remove ${button.dataset.name} from your kitchen?`)) return;
      busy(button, async () => redraw(showKitchen, await api(`/kitchen/appliances/${button.dataset.id}`, { method: "DELETE" })));
    },
    removeModel: (button) => {
      if (!confirm(`Remove ${button.dataset.name} from your kitchen?`)) return;
      busy(button, async () => redraw(showKitchen, await api(`/kitchen/appliances/${button.dataset.id}`, { method: "DELETE" })));
    },
    addModel: () => modelSheet(data),
    // what a ticked appliance can also do: an air fryer that bakes counts as an oven
    abilities: (button) => {
      const item = data.appliances.find((a) => a.key === button.dataset.key);
      abilitiesSheet(`What else can your ${item.label.toLowerCase()} do?`,
        "Tick anything it can also do. Meal plans then count it, e.g. an air fryer that bakes counts as an oven.",
        item.choices, item.abilities, item.usually,
        (features) => api("/kitchen/abilities", { method: "PUT", body: { appliance: item.key, features } }));
    },
    editModel: (button) => {
      const model = data.models.find((m) => String(m.id) === button.dataset.id);
      abilitiesSheet(`What can the ${model.name} do?`,
        `Designed for: ${model.best_for.join(", ") || "nothing listed"}. Tick everything else it can do.`,
        model.choices, model.can_do_keys, [],
        (can_do) => api(`/kitchen/appliances/${model.id}/features`, { method: "PUT", body: { can_do } }));
    },
  });
}

// chips to tick what an appliance can do; save(features) returns the new kitchen
function abilitiesSheet(title, intro, choices, chosen, usually, save) {
  const picked = new Set(chosen);
  const chips = (list) => list.map((c) =>
    `<button class="chip" data-action="pick" data-key="${c.key}" aria-pressed="${picked.has(c.key)}">${esc(c.label)}</button>`).join("");
  const often = choices.filter((c) => usually.includes(c.key));
  const rest = choices.filter((c) => !usually.includes(c.key));
  const panel = sheet(`
    <h2>${esc(title)}</h2>
    <p class="muted small">${esc(intro)}</p>
    ${often.length ? `<p class="group-label">Often can</p><div class="chips">${chips(often)}</div>` : ""}
    <p class="group-label">${often.length ? "Others" : "Can also"}</p><div class="chips">${chips(rest)}</div>
    <div class="actions"><button class="button secondary" data-action="close">Cancel</button>
      <button class="button" data-action="save">Save</button></div>`);
  bind(panel, {
    pick: (button) => {
      const key = button.dataset.key;
      if (picked.has(key)) picked.delete(key); else picked.add(key);
      button.setAttribute("aria-pressed", picked.has(key));
    },
    close: () => panel.close(),
    save: (button) => busy(button, async () => {
      const kitchen = await save(choices.map((c) => c.key).filter((key) => picked.has(key)));
      panel.close();
      toast("Saved. Meal plans use it from now on");
      redraw(showKitchen, kitchen);
    }),
  });
}

function modelDetails(m) {
  const specs = [m.capacity_litres ? `${m.capacity_litres} L` : "", m.power_watts ? `${m.power_watts} W` : ""].filter(Boolean);
  return `<p class="small muted" style="margin:4px 0 0">
    ${specs.length ? esc(specs.join(" · ")) + "<br>" : ""}
    ${m.best_for.length ? `<b>Best for:</b> ${esc(m.best_for.join(", "))}<br>` : ""}
    ${m.can_do.length ? `<b>Can also:</b> ${esc(m.can_do.join(", "))}` : ""}</p>`;
}

function kitchenOtherSheet(kind) {
  const appliance = kind === "other_appliance";
  const panel = sheet(`
    <h2>${appliance ? "Add other appliance" : "Add other equipment"}</h2>
    <label class="field"><span>What is it?</span>
      <input id="otherName" type="text" maxlength="40" autocomplete="off"
        placeholder="${appliance ? "e.g. bread maker, toaster" : "e.g. mortar and pestle, mixing bowl"}"></label>
    <p class="error-text" id="otherError"></p>
    <div class="actions"><button class="button" data-action="add">Add</button>
      <button class="button quiet" data-action="cancel">Cancel</button></div>
  `);
  const input = $("#otherName", panel);
  setTimeout(() => input.focus(), 50);
  const add = (button) => busy(button, async () => {
    try {
      const data = await api("/kitchen/others", { method: "POST", body: { kind, name: input.value } });
      panel.close();
      toast(`Added. Recipes may now use it.`);
      redraw(showKitchen, data);
    } catch (error) {
      $("#otherError", panel).textContent = error.message;
    }
  });
  input.addEventListener("keydown", (event) => { if (event.key === "Enter") add(null); });
  bind(panel, { add, cancel: () => panel.close() });
}

// look a model up: saved models first (free), then the AI if the user asks (one call)
function modelSheet(data) {
  const panel = sheet(`
    <h2>Add an exact model</h2>
    <p class="muted small">The model is usually on a sticker on the back or underneath.</p>
    <label class="field"><span>What is it?</span>
      <select id="mKind">${Object.entries(data.model_kinds).map(([key, label]) =>
        `<option value="${key}">${esc(label)}</option>`).join("")}</select></label>
    <div class="row">
      <label class="field" style="flex:1"><span>Brand</span><input id="mBrand" type="text" placeholder="e.g. Philips"></label>
      <label class="field" style="flex:1"><span>Model</span><input id="mModel" type="text" placeholder="e.g. HD9252"></label>
    </div>
    <div class="actions"><button class="button" data-action="look">Look up</button>
      <button class="button quiet" data-action="cancel">Cancel</button></div>
    <div id="mResults" style="margin-top:14px"></div>
  `);
  const results = $("#mResults", panel);
  const look = (button, online) => busy(button, async () => {
    const body = { kind: $("#mKind", panel).value, brand: $("#mBrand", panel).value,
      model: $("#mModel", panel).value, online };
    results.innerHTML = `<p class="muted center">${online || data.lookup_available
      ? "Searching for this model online…" : "Looking in saved models…"}</p>`;
    try {
      const found = await api("/kitchen/lookup", { method: "POST", body });
      results.innerHTML = `
        <p class="small muted">${found.used_ai ? "Found online." : "Looked up before, so no AI call was needed."}
        ${found.matches.length > 1 ? " Which one is yours?" : ""}</p>
        ${found.matches.map((m, index) => `<div class="list-row">
          <div style="flex:1;min-width:0"><b>${esc(m.name)}</b>${modelDetails(m)}</div>
          <button class="button secondary small" data-action="pick" data-index="${index}">This is mine</button></div>`).join("")}
        ${found.can_search_online ? `<button class="button quiet small" data-action="online">Not in this list? Search online (1 AI call)</button>` : ""}`;
    } catch (error) {
      results.innerHTML = `<p class="error-text">${esc(error.message)}</p>`;
    }
  });
  bind(panel, {
    look: (button) => look(button, false),
    online: (button) => look(button, true),
    pick: (button) => busy(button, async () => {
      const kitchen = await api("/kitchen/models", { method: "POST", body: { index: Number(button.dataset.index) } });
      panel.close();
      toast("Added to your kitchen");
      redraw(showKitchen, kitchen);
    }),
    cancel: () => panel.close(),
  });
}

// ---------- Diet & Allergies ----------

async function showDiet(data) {
  data = data || await api("/diet");
  const saved = new Set(data.allergies.map((a) => a.key));
  const spice = Object.entries(data.spice_options).map(([level, text]) => [Number(level), ...text.split(": ")]);

  const root = view(`
    <a class="button quiet back" href="#/home">‹ Home</a>
    <h1>Diet &amp; Allergies</h1>
    <p class="muted">Used for every meal plan, so you never have to enter them again.</p>
    <section class="card">
      <h2>Diet</h2>
      <div class="chips">${Object.entries(data.diet_options).map(([key, label]) =>
        `<button class="chip" data-action="diet" data-key="${key}" aria-pressed="${data.dietary_requirements.includes(key)}">${esc(label)}</button>`).join("")}</div>
      <p class="muted small" style="margin:8px 0 0">Pick at most one of vegetarian, vegan or pescatarian.</p>
    </section>
    <section class="card">
      <h2>Allergies</h2>
      <p class="muted small">These foods, including hidden sources like sauces, are removed from your plans.</p>
      ${data.allergies.map((a) => {
        const entry = a.entries[0];
        const avoid = a.entries.flatMap((e) => e.examples).slice(0, 6);
        return `<div class="list-row">
          <div style="flex:1;min-width:0"><b>${esc(a.label)}</b>
            ${entry ? `<p class="small muted" style="margin:2px 0 0">${esc(entry.summary)}</p>` : ""}
            ${avoid.length ? `<p class="small" style="margin:2px 0 0"><b>Avoid:</b> ${esc(avoid.join(", "))}</p>` : ""}
            ${a.entries.some((e) => e.hidden_sources.length) ? `<p class="small muted" style="margin:2px 0 0"><b>Also found in:</b>
              ${esc(a.entries.flatMap((e) => e.hidden_sources).slice(0, 6).join(", "))}</p>` : ""}</div>
          <button class="icon-button" data-action="removeAllergy" data-key="${esc(a.key)}" aria-label="Remove ${esc(a.label)}">✕</button>
        </div>`;
      }).join("")}
      <label class="field" style="margin:12px 0 8px"><span>Add an allergy</span>
        <input id="allergySearch" type="search" autocomplete="off" placeholder="e.g. peanuts, prawns, kiwi"></label>
      <div id="allergyMatches" class="stack"></div>
      <div class="chips" style="margin-top:10px">${data.common_allergies.filter((a) => !saved.has(a.key)).map((a) =>
        `<button class="chip add" data-action="addAllergy" data-key="${a.key}">+ ${esc(a.name)}</button>`).join("")}</div>
    </section>
    <section class="card">
      <div class="row between"><h2 style="margin:0">Your own restrictions</h2>
        <button class="button small" data-action="addRestriction">+ Add</button></div>
      <p class="muted small" style="margin-top:6px">For anything not listed, e.g. a kiwi allergy or no beef.</p>
      ${data.restrictions.length ? data.restrictions.map((r) => `<div class="list-row">
        <div style="flex:1;min-width:0"><b>${esc(r.name)}</b> <span class="tag plain">${esc(r.kind_label)}</span>
          <p class="small" style="margin:2px 0 0"><b>Avoid:</b> ${esc(r.avoid.join(", "))}</p>
          ${r.note ? `<p class="small muted" style="margin:2px 0 0">${esc(r.note)}</p>` : ""}</div>
        <button class="icon-button" data-action="removeRestriction" data-name="${esc(r.name)}" aria-label="Remove ${esc(r.name)}">✕</button>
      </div>`).join("") : `<p class="muted small">None.</p>`}
    </section>
    <section class="card">
      <h2>Spice</h2>
      <div class="chips">${spice.map(([level, label]) =>
        `<button class="chip" data-action="spice" data-level="${level}" aria-pressed="${level === data.spice}">${esc(label)}</button>`).join("")}</div>
      <p class="muted small" style="margin:8px 0 0">${esc(spice.find(([level]) => level === data.spice)?.[2] || "")}</p>
    </section>
  `);

  const change = (button, path, method, body) => busy(button, async () => {
    redraw(showDiet, await api(path, { method, body }));
  });
  const addAllergy = (button, allergy) => change(button, "/diet/allergies", "POST", { allergy });

  // suggestions while typing, from the allergen list; anything else is added as typed
  const search = $("#allergySearch");
  const matches = $("#allergyMatches");
  let timer = null;
  search.addEventListener("input", () => {
    clearTimeout(timer);
    const text = search.value.trim();
    if (!text) { matches.innerHTML = ""; return; }
    timer = setTimeout(async () => {
      const found = await api(`/diet/allergen-search?q=${encodeURIComponent(text)}`).catch(() => ({ matches: [] }));
      if (search.value.trim() !== text) return;
      matches.innerHTML = found.matches.filter((a) => !saved.has(a.key)).map((a) => `
        <button class="list-row pick" data-action="addAllergy" data-key="${a.key}">
          <span style="flex:1;text-align:left"><b>${esc(a.name)}</b><br>
          <span class="small muted">${esc(a.examples.slice(0, 4).join(", "))}</span></span><span>+ Add</span></button>`).join("")
        + `<button class="button quiet small" data-action="addTyped">Add “${esc(text)}” as typed</button>`;
    }, 250);
  });
  search.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && search.value.trim()) addAllergy(null, search.value.trim());
  });

  bind(root, {
    diet: (button) => {
      const key = button.dataset.key;
      let chosen = data.dietary_requirements.includes(key)
        ? data.dietary_requirements.filter((k) => k !== key)
        : [...data.dietary_requirements, key];
      if (data.main_diets.includes(key) && !data.dietary_requirements.includes(key)) {
        chosen = chosen.filter((k) => k === key || !data.main_diets.includes(k));   // only one main diet
      }
      change(button, "/diet/dietary", "PUT", { dietary_requirements: chosen });
    },
    addAllergy: (button) => addAllergy(button, button.dataset.key),
    addTyped: (button) => addAllergy(button, search.value.trim()),
    removeAllergy: (button) => change(button, `/diet/allergies/${encodeURIComponent(button.dataset.key)}`, "DELETE"),
    removeRestriction: (button) => {
      if (!confirm(`Remove ${button.dataset.name}?`)) return;
      change(button, `/diet/restrictions/${encodeURIComponent(button.dataset.name)}`, "DELETE");
    },
    addRestriction: () => restrictionSheet(data),
    spice: (button) => change(button, "/diet/spice", "PUT", { spice_tolerance: Number(button.dataset.level) }),
  });
}

function restrictionSheet(data) {
  const panel = sheet(`
    <h2>Add your own restriction</h2>
    <label class="field"><span>Name</span>
      <input id="rName" type="text" maxlength="40" placeholder="e.g. Kiwi allergy, No beef"></label>
    <div class="field"><span style="font-weight:600;display:block;margin-bottom:6px">What kind?</span>
      <div class="chips">${Object.entries(data.restriction_kinds).map(([key, label], index) =>
        `<button class="chip" data-action="kind" data-kind="${key}" aria-pressed="${index === 0}">${esc(label)}</button>`).join("")}</div></div>
    <label class="field"><span>Foods to avoid</span>
      <input id="rAvoid" type="text" placeholder="e.g. kiwi, kiwi juice"></label>
    <label class="field"><span>Note (optional)</span>
      <input id="rNote" type="text" maxlength="200" placeholder="e.g. a small amount is fine"></label>
    <p class="error-text" id="rError"></p>
    <div class="actions"><button class="button" data-action="save">Add</button>
      <button class="button quiet" data-action="cancel">Cancel</button></div>
  `);
  let kind = Object.keys(data.restriction_kinds)[0];
  setTimeout(() => $("#rName", panel).focus(), 50);
  bind(panel, {
    kind: (button) => {
      kind = button.dataset.kind;
      panel.querySelectorAll("[data-action=kind]").forEach((b) => b.setAttribute("aria-pressed", b === button));
    },
    save: (button) => busy(button, async () => {
      try {
        const diet = await api("/diet/restrictions", { method: "POST", body: {
          name: $("#rName", panel).value, kind, avoid: $("#rAvoid", panel).value, note: $("#rNote", panel).value } });
        panel.close();
        toast("Added. Plans will avoid these foods.");
        redraw(showDiet, diet);
      } catch (error) {
        $("#rError", panel).textContent = error.message;
      }
    }),
    cancel: () => panel.close(),
  });
}
