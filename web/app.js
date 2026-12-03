"use strict";
// AffordEat on a phone: one page, the screens are drawn from the server's JSON API
// (server/app.py). The address after # says which screen: #/home, #/plan,
// #/welcome (first run), #/plan/new, #/plan/current, #/recipes, #/recipe/<name>, #/recipe-edit/<name>, #/import, #/archived, #/pantry

const NAV = ["home", "plan", "recipes", "pantry"];
// the same loading messages as the desktop app (GUI/components/loading_panel.py)
const PLAN_MESSAGES = ["Deciphering what you just said…", "Calling all chefs to brainstorm…",
  "Chefs assembled…", "Cooking up their suggestions…"];
const SWITCH_MESSAGES = ["Firing the chef who likes pineapple on pizza…",
  "Finding the missing ingredient…", "Found it. The fired chef hid it.",
  "What an idiot sandwich…", "Cooking up their suggestions…"];
const UNITS = ["pcs", "g", "kg", "ml", "l", "pack", "packet", "bag", "box", "can", "bottle",
  "jar", "bunch", "cup", "tbsp", "tsp", "dozen"];
const SPICE = ["Not spicy", "Mild", "Medium", "Hot"];
const RECIPE_FILTERS = [
  ["easy", "Easy", (r) => r.facts.level <= 1],
  ["quick", "30 min or less", (r) => r.facts.minutes <= 30],
  ["mild", "Not spicy", (r) => r.facts.spice === 0],
  ["noprep", "No advance prep", (r) => r.facts.prep === 0],
  ["fits", "Fits my diet & kitchen", (r) => r.warnings.length === 0],
  ["pantry", "Uses my pantry", (r) => r.facts.pantry > 0],
  ["liked", "Liked", (r) => r.rating > 0],
];
const SORTS = {
  az: ["A–Z", (a, b) => a.facts.name.localeCompare(b.facts.name)],
  cheap: ["Cheapest first", (a, b) => a.facts.cost - b.facts.cost],
  quick: ["Quickest first", (a, b) => a.facts.minutes - b.facts.minutes],
  pantry: ["Most from my pantry", (a, b) => b.facts.pantry - a.facts.pantry || a.facts.cost - b.facts.cost],
};

const state = {
  recipes: [], recipeTab: "mine", filters: new Set(), sort: "az", query: "",
  planTab: "meals", servings: {}, planMeals: {},
};
let routeId = 0;                 // a newer screen stops older timers and replies
let timers = [];

// ---------- small helpers ----------

const $ = (selector, root = document) => root.querySelector(selector);
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (n) => (n < 0 ? "-$" : "$") + Math.abs(Number(n) || 0).toFixed(2);
// "mum's soup" -> "Mum's Soup" (not "Mum'S", like the desktop title_case)
const titleCase = (s) => String(s ?? "").replace(/(^|[\s(/-])(\p{Ll})/gu, (_m, p, c) => p + c.toUpperCase());
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const shortDate = (iso) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "");
const recipeLink = (name) => `#/recipe/${encodeURIComponent(name)}`;

function amount(quantity) {
  const rounded = Math.round(quantity * 100) / 100;
  const whole = Math.floor(rounded), part = rounded - whole;
  const fractions = { 0.25: "¼", 0.33: "⅓", 0.5: "½", 0.67: "⅔", 0.75: "¾" };
  const symbol = fractions[Math.round(part * 100) / 100];
  if (symbol) return (whole ? whole : "") + symbol;
  return String(rounded);
}

function view(html) {
  const root = $("#view");
  root.innerHTML = html;
  root.onclick = null;
  return root;
}

// buttons say what they do with data-action="name"; one handler per screen
function bind(root, handlers) {
  root.onclick = (event) => {
    const target = event.target.closest("[data-action]");
    if (!target || !root.contains(target)) return;
    const handler = handlers[target.dataset.action];
    if (handler) {
      event.preventDefault();
      handler(target, event);
    }
  };
}

// runs an action, greying out its button meanwhile; errors become a toast
async function busy(button, work) {
  if (button) button.disabled = true;
  try {
    return await work();
  } catch (error) {
    if (error.message !== "locked") toast(error.message, true);
  } finally {
    if (button && button.isConnected) button.disabled = false;
  }
}

function toast(message, isError = false) {
  const box = $("#toast");
  box.textContent = message;
  box.className = "toast" + (isError ? " error" : "");
  box.hidden = false;
  clearTimeout(box._timer);
  box._timer = setTimeout(() => { box.hidden = true; }, isError ? 5000 : 2600);
}

function later(fn, ms, repeat = false) {
  const mine = routeId;
  const guarded = () => { if (mine === routeId) fn(); };
  const id = repeat ? setInterval(guarded, ms) : setTimeout(guarded, ms);
  timers.push(id);
  return id;
}

function stopTimers() {
  timers.forEach((id) => { clearInterval(id); clearTimeout(id); });
  timers = [];
}

async function api(path, { method = "GET", body } = {}) {
  let response;
  try {
    response = await fetch("/api" + path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
      // reading gives up after 15 s; saving waits (a photo scan can take a while)
      signal: method === "GET" && window.AbortSignal && AbortSignal.timeout ? AbortSignal.timeout(15000) : undefined,
    });
  } catch {
    throw new Error("Can't reach the AffordEat server. Check it's running and that this phone "
      + "is on the same Wi-Fi or on Tailscale.");
  }
  if (response.status === 401) {
    showLocked();
    throw new Error("locked");
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail
      : response.status === 422 ? "Please check what you entered."
        : `Something went wrong (${response.status}).`);
  }
  return data;
}

// a panel that slides up from the bottom; returns it with a close() function
function sheet(html) {
  const backdrop = document.createElement("div");
  backdrop.className = "backdrop";
  backdrop.innerHTML = `<div class="sheet" role="dialog" aria-modal="true">${html}</div>`;
  const close = () => backdrop.remove();
  backdrop.addEventListener("click", (event) => { if (event.target === backdrop) close(); });
  document.body.appendChild(backdrop);
  const panel = $(".sheet", backdrop);
  panel.close = close;
  return panel;
}

// ---------- screens ----------

function showLocked() {
  stopTimers();
  document.body.classList.add("locked");
  view(`<section class="card center" style="margin-top:40px">
    <h1>Connect this phone</h1>
    <p class="muted">Open the link shown in the AffordEat server window on your PC
    (it starts with /login?token=). You only need to do this once.</p>
    <p class="muted small">Using the installed app? Paste the link here instead:</p>
    <form id="loginForm" class="stack">
      <input id="loginLink" type="text" autocomplete="off" autocapitalize="off" spellcheck="false"
        placeholder="https://…/login?token=…">
      <button class="button wide" type="submit">Connect</button>
    </form></section>`);
  $("#loginForm").addEventListener("submit", (event) => {
    event.preventDefault();
    const text = $("#loginLink").value.trim();
    const found = text.match(/[?&]token=([^&#\s]+)/);
    const token = found ? decodeURIComponent(found[1]) : text;
    if (token) location.href = "/login?token=" + encodeURIComponent(token);
  });
}

async function showHome() {
  const s = await api("/summary");
  if (s.setup_needed) {           // first run: Getting started comes first
    location.replace("#/welcome");
    return;
  }
  let plan;
  if (s.job && s.job.status === "running") {
    plan = ["Your meal plan is being made", esc(s.job.message), "See progress", "#/plan"];
  } else if (s.has_draft) {
    plan = ["A new plan is waiting", "Swap meals if you like, then save it.", "Review plan", "#/plan"];
  } else if (s.current) {
    const c = s.current;
    plan = ["Current plan", `${plural(c.meal_count, "meal")}, saved ${esc(shortDate(c.saved_on))}. `
      + `${c.bought_count} of ${c.item_count} items bought.`, "View current plan", "#/plan"];
  } else {
    plan = ["No meal plan yet", "Tell AffordEat your budget and it plans your meals.",
      "Plan meals", "#/plan/new"];
  }
  const soon = [...s.expired, ...s.expiring];
  const profile = s.profile;
  view(`
    <h1>Hello!</h1>
    <p class="muted">Eat well for less.</p>
    ${localStorage.getItem(SETUP_OPEN) ? `<section class="card">
      <h2>Finish getting started</h2>
      <p class="muted small">A few steps left so plans fit your diet and kitchen.</p>
      <a class="button secondary wide" href="#/welcome">Back to getting started</a></section>` : ""}
    <section class="card highlight">
      <h2>${plan[0]}</h2><p>${plan[1]}</p>
      <a class="button wide" href="${plan[3]}">${plan[2]}</a>
    </section>
    ${soon.length ? `
      <h2 class="section-title">Use it soon</h2>
      <section class="card">
        ${soon.map((item) => `<div class="row between" style="padding:4px 0">
          <span>${esc(titleCase(item.name))}</span>${daysTag(item.days_left)}</div>`).join("")}
        <a class="button quiet small" href="#/plan/new">Plan meals that use these</a>
      </section>` : ""}
    <div class="row" style="gap:12px">
      <a class="card" href="#/recipes" style="flex:1;text-decoration:none;color:inherit">
        <h2>${s.recipe_count}</h2><p class="muted small">recipes, ${s.favourite_count} favourites</p></a>
      <a class="card" href="#/pantry" style="flex:1;text-decoration:none;color:inherit">
        <h2>${s.pantry_count}</h2><p class="muted small">items in your pantry</p></a>
    </div>
    <section class="card">
      <div class="row between"><h3>${s.household && s.household.people > 1 ? esc(s.household.me) : "You"}</h3>
        <a class="button quiet small" href="#/household">${s.household && s.household.people > 1
          ? `👪 ${esc(s.household.name)} · ${s.household.people}` : "👪 Household"}</a></div>
      ${profile ? `<p class="small"><b>Diet:</b> ${esc(profile.diet)}<br><b>Allergies:</b> ${esc(profile.allergy_text)}
      <br><b>Kitchen:</b> ${esc(profile.appliance_text)}<br><b>Cookware:</b> ${esc(profile.cookware_text)}</p>`
      : `<p class="muted small">Tell AffordEat your diet, allergies and kitchen, so plans only
         suggest meals you can eat and make.</p>`}
      <div class="actions">
        <a class="button secondary small" href="#/diet">Diet &amp; Allergies</a>
        <a class="button secondary small" href="#/kitchen">My Kitchen</a>
      </div>
    </section>
    <div id="installSlot"></div>
  `);
  drawInstallCard($("#installSlot"));
}

function daysTag(days) {
  if (days === null || days === undefined) return `<span class="tag plain">No expiry</span>`;
  if (days < 0) return `<span class="tag red">Expired</span>`;
  if (days === 0) return `<span class="tag red">Today</span>`;
  if (days <= 3) return `<span class="tag amber">${plural(days, "day")} left</span>`;
  return `<span class="tag">${plural(days, "day")} left</span>`;
}

// #/plan: the plan being made, else a new unsaved plan, else the current plan
async function showPlan(which) {
  const plans = await api("/plan");
  if (which !== "current") {
    if (plans.job && plans.job.status === "running") return showJob(plans.job);
    if (plans.draft) return showPlanDetail(plans.draft, Boolean(plans.current));
  }
  if (plans.current) return showPlanDetail(plans.current);
  location.hash = "#/plan/new";
}

// the kinds of dish in a family-style spread, as Meals/family_meals.py names them
const DISH_KINDS = { meat: "Meat", seafood: "Fish or seafood", vegetable: "Vegetables",
  soup: "Soup", tofu: "Tofu", egg: "Egg" };

async function showPlanForm() {
  const [profileData, pantry] = await Promise.all([api("/profile"), api("/pantry")]);
  const saved = JSON.parse(localStorage.getItem("planForm") || "{}");
  const form = {
    budget: saved.budget ?? 40, meals: saved.meals ?? 5,
    mode: saved.mode ?? "strict", ingredients: saved.ingredients ?? "",
    diet: new Set(saved.diet ?? []),
    style: saved.style ?? "single", dishes: new Set(saved.dishes ?? []),
    // who's eating: everyone in the household to start with
    eaters: new Set(profileData.members.map((m) => m.id)
      .filter((id) => !saved.eaters || saved.eaters.includes(id) || profileData.members.find((m) => m.id === id).me)),
    people: saved.people ?? 1,
    guests: new Set((saved.guests ?? []).filter((id) => profileData.guests.some((g) => g.id === id))),
    // a spread's dishes some people skip: {dish: Set of "user:2" / "guest:5"}
    skips: Object.fromEntries(Object.entries(saved.skips ?? {}).map(([dish, keys]) => [dish, new Set(keys)])),
    skipOpen: Object.values(saved.skips ?? {}).some((keys) => keys.length),
    // pantry items that go off within 3 days are ticked to start with
    pantry: new Set(pantry.items.filter((i) => i.days_left !== null && i.days_left <= 3)
      .map((i) => i.name)),
  };
  const noProfile = !profileData.profile;
  const modes = profileData.budget_modes;
  const members = profileData.members;
  const guests = profileData.guests;
  // at least everyone ticked; more for guests who aren't saved
  const leastPeople = () => (members.length > 1 ? form.eaters.size : 1) + form.guests.size;
  form.people = Math.max(form.people, leastPeople());
  const pantryNames = [...new Set(pantry.items.map((i) => i.name))];

  const root = view(`
    <h1>Plan meals</h1>
    <p class="muted">Your diet, allergies and kitchen are used automatically.</p>
    <section class="card">
      <label class="field"><span>Budget</span>
        <div class="money-input"><input id="budget" type="number" inputmode="decimal" min="5" step="1" value="${esc(form.budget)}"></div>
      </label>
      <div class="field"><span style="font-weight:600;display:block;margin-bottom:6px">How should the plan use it?</span>
        <div class="chips" id="modes">${Object.entries(modes).map(([key, m]) =>
          `<button class="chip" data-action="mode" data-mode="${key}" aria-pressed="${key === form.mode}">${esc(m.label)}</button>`).join("")}</div>
        <p class="muted small" id="modeText" style="margin-top:6px"></p>
      </div>
      <div class="field"><span style="font-weight:600;display:block;margin-bottom:6px">Meals</span>
        <div class="stepper"><button data-action="meals" data-d="-1" aria-label="Fewer meals">−</button>
        <output id="meals">${form.meals}</output>
        <button data-action="meals" data-d="1" aria-label="More meals">+</button></div>
      </div>
    </section>
    <section class="card">
      ${members.length > 1 ? `<h3>Who's eating?</h3>
        <p class="muted small">Their diets and spice levels count too. The household's allergies always do; a guest's when they're ticked.</p>
        <div class="chips" style="margin-bottom:14px">${members.map((m) =>
          `<button class="chip" data-action="eater" data-id="${m.id}" aria-pressed="${form.eaters.has(m.id)}">${esc(m.name)}${m.me ? " (you)" : ""}</button>`).join("")}</div>` : ""}
      ${guests.length ? `<h3>Guests</h3>
        <div class="chips" style="margin-bottom:6px">${guests.map((g) =>
          `<button class="chip" data-action="guest" data-id="${g.id}" aria-pressed="${form.guests.has(g.id)}">${esc(g.name)}</button>`).join("")}</div>
        <p class="muted small" style="margin-bottom:14px"><a href="#/household">Add or change guests</a></p>`
        : `<p class="muted small">Cooking for someone regularly? <a href="#/household">Save them as a guest</a> with their diet and allergies.</p>`}
      <div class="field"><span style="font-weight:600;display:block;margin-bottom:6px">Cooking for</span>
        <div class="stepper"><button data-action="people" data-d="-1" aria-label="Fewer people">−</button>
        <output id="people">${form.people}</output>
        <button data-action="people" data-d="1" aria-label="More people">+</button></div>
        <p class="muted small" id="peopleText" style="margin-top:6px"></p>
      </div>
      <div class="field" style="margin:0"><span style="font-weight:600;display:block;margin-bottom:6px">Meal style</span>
        <div class="chips" id="styles">${Object.entries(profileData.meal_styles).map(([key, m]) =>
          `<button class="chip" data-action="style" data-style="${key}" aria-pressed="${key === form.style}">${esc(m.label)}</button>`).join("")}</div>
        <p class="muted small" id="styleText" style="margin-top:6px"></p>
        <div id="dishBox"></div>
      </div>
    </section>
    <section class="card">
      ${pantryNames.length ? `<h3>Cook with my pantry</h3>
        <p class="muted small">Ticked items are used first.</p>
        <div class="chips" style="margin-bottom:14px">${pantryNames.map((name) =>
          `<button class="chip" data-action="pantry" data-name="${esc(name)}" aria-pressed="${form.pantry.has(name)}">${esc(titleCase(name))}</button>`).join("")}</div>` : ""}
      <label class="field" style="margin:0"><span>Anything else at home?</span>
        <input id="ingredients" type="text" placeholder="e.g. rice, eggs, soy sauce" value="${esc(form.ingredients)}"></label>
    </section>
    ${noProfile ? `<section class="card"><h3>Diet</h3><div class="chips">${Object.entries(profileData.diet_options).map(([key, label]) =>
      `<button class="chip" data-action="diet" data-key="${key}" aria-pressed="${form.diet.has(key)}">${esc(label)}</button>`).join("")}</div></section>` : ""}
    <p class="error-text" id="formError"></p>
    <button class="button wide" data-action="ai">Plan with the AI</button>
    <button class="button secondary wide" data-action="saved" style="margin-top:10px">Plan from my recipes (no AI)</button>
    <a class="button quiet wide" href="#/history" style="margin-top:6px">Or cook a past plan again</a>
  `);
  const showMode = () => { $("#modeText").textContent = modes[form.mode].description; };
  showMode();
  const showPeople = () => {
    $("#people").textContent = form.people;
    const extra = form.people - leastPeople() + form.guests.size;
    $("#peopleText").textContent = (form.people === 1 ? "1 person" : `${form.people} people`)
      + (extra > 0 ? `, including ${extra} guest${extra > 1 ? "s" : ""}` : "")
      + ". Recipes and the shopping list are for all of them.";
  };
  // everyone eating, as {key, name}: the household members ticked and the guests ticked
  const eating = () => [
    ...(members.length > 1 ? members.filter((m) => form.eaters.has(m.id)) : members.slice(0, 1))
      .map((m) => ({ key: `user:${m.id}`, name: m.me ? "You" : m.name })),
    ...guests.filter((g) => form.guests.has(g.id)).map((g) => ({ key: `guest:${g.id}`, name: g.name })),
  ];
  const spreadDishes = () => (form.dishes.size
    ? Object.keys(profileData.family_dishes).filter((d) => form.dishes.has(d)) : profileData.default_dishes);
  // only the skips that still make sense: dishes in the spread, people eating
  const currentSkips = () => {
    const keys = new Set(eating().map((p) => p.key));
    return Object.fromEntries(spreadDishes()
      .map((dish) => [dish, [...(form.skips[dish] ?? [])].filter((key) => keys.has(key))])
      .filter(([, people]) => people.length));
  };
  // dishes that don't have to suit everyone: who skips each one (allergies always count)
  const skipBox = () => {
    const people = eating();
    if (form.style !== "family" || people.length < 2) return "";
    const skips = currentSkips();
    return `<details id="skipBox" ${form.skipOpen ? "open" : ""} style="margin-top:12px">
      <summary class="small"><b>Some dishes don't have to suit everyone</b>${Object.keys(skips).length
        ? ` · ${Object.keys(skips).length} chosen` : ""}</summary>
      <p class="muted small" style="margin:8px 0">Tick who skips a dish. That dish then only has to suit
        the others, e.g. a pork dish when Mum is vegetarian. Everyone's allergies still count, and the
        rest of the spread suits everyone.</p>
      ${spreadDishes().map((dish) => `<p class="small" style="margin:10px 0 4px"><b>${esc(profileData.family_dishes[dish])}</b>
        ${skips[dish] ? `· not for ${esc(people.filter((p) => skips[dish].includes(p.key)).map((p) => p.name).join(", "))}` : "· for everyone"}</p>
        <div class="chips">${people.map((p) => `<button class="chip" data-action="skip" data-dish="${dish}"
          data-key="${p.key}" aria-pressed="${(skips[dish] ?? []).includes(p.key)}">${p.name === "You" ? "You skip" : `${esc(p.name)} skips`}</button>`).join("")}</div>`).join("")}
    </details>`;
  };
  // the shared dishes of a family-style spread; none picked means meat, vegetables and soup
  const showStyle = () => {
    $("#styleText").textContent = profileData.meal_styles[form.style].description;
    $("#dishBox").innerHTML = form.style !== "family" ? "" : `
      <p class="small" style="margin:10px 0 6px"><b>Dishes with the rice</b> · up to ${profileData.max_dishes}</p>
      <div class="chips">${Object.entries(profileData.family_dishes).map(([key, label]) =>
        `<button class="chip" data-action="dish" data-key="${key}" aria-pressed="${form.dishes.has(key)}">${esc(label)}</button>`).join("")}</div>
      <p class="muted small" style="margin-top:6px">${form.dishes.size ? "" : `None picked: ${profileData.default_dishes.map((d) => profileData.family_dishes[d].toLowerCase()).join(", ")}.`}</p>
      ${skipBox()}`;
    const box = $("#skipBox");
    if (box) box.ontoggle = () => { form.skipOpen = box.open; };
  };
  showPeople();
  showStyle();

  const read = () => {
    const body = {
      budget: Number($("#budget").value),
      number_of_meals: form.meals,
      budget_mode: form.mode,
      ingredients: $("#ingredients").value.split(",").map((s) => s.trim()).filter(Boolean),
      pantry_items: [...form.pantry],
      dietary_requirements: [...form.diet],
      people: form.people,
      eaters: members.length > 1 ? [...form.eaters] : [],
      guests: [...form.guests],
      meal_style: form.style,
      family_dishes: form.style === "family" ? [...form.dishes] : [],
      dish_skips: form.style === "family" ? currentSkips() : {},
    };
    localStorage.setItem("planForm", JSON.stringify({
      budget: body.budget, meals: form.meals, mode: form.mode,
      ingredients: $("#ingredients").value, diet: [...form.diet],
      people: form.people, style: form.style, dishes: [...form.dishes], eaters: [...form.eaters],
      guests: [...form.guests],
      skips: Object.fromEntries(Object.entries(form.skips).map(([dish, keys]) => [dish, [...keys]])),
    }));
    return body;
  };
  const toggle = (button, set, key) => {
    if (set.has(key)) set.delete(key); else set.add(key);
    button.setAttribute("aria-pressed", set.has(key));
  };

  bind(root, {
    mode: (button) => {
      form.mode = button.dataset.mode;
      root.querySelectorAll("#modes .chip").forEach((chip) =>
        chip.setAttribute("aria-pressed", chip.dataset.mode === form.mode));
      showMode();
    },
    meals: (button) => {
      form.meals = Math.min(21, Math.max(1, form.meals + Number(button.dataset.d)));
      $("#meals").textContent = form.meals;
    },
    pantry: (button) => toggle(button, form.pantry, button.dataset.name),
    diet: (button) => toggle(button, form.diet, button.dataset.key),
    eater: (button) => {
      const id = Number(button.dataset.id);
      if (form.eaters.has(id) && form.eaters.size === 1) { toast("Someone has to eat!", true); return; }
      const before = form.eaters.size;
      toggle(button, form.eaters, id);
      // the count follows the people ticked; extra guests stay
      form.people = Math.max(leastPeople(), form.people + form.eaters.size - before);
      showPeople();
      showStyle();
    },
    guest: (button) => {
      const id = Number(button.dataset.id);
      toggle(button, form.guests, id);
      form.people = Math.max(leastPeople(), form.people + (form.guests.has(id) ? 1 : -1));
      showPeople();
      showStyle();
    },
    skip: (button) => {
      const { dish, key } = button.dataset;
      const skips = currentSkips();
      const skipping = new Set(skips[dish] ?? []);
      if (!skipping.has(key)) {
        if (skipping.size + 1 >= eating().length) { toast("Someone has to eat it", true); return; }
        if (spreadDishes().every((d) => d === dish || (skips[d] ?? []).includes(key))) {
          toast("Leave them at least one dish", true);
          return;
        }
      }
      form.skips[dish] = new Set(skipping);
      if (skipping.has(key)) form.skips[dish].delete(key); else form.skips[dish].add(key);
      showStyle();
    },
    people: (button) => {
      form.people = Math.min(profileData.max_people, Math.max(leastPeople(), form.people + Number(button.dataset.d)));
      showPeople();
    },
    style: (button) => {
      form.style = button.dataset.style;
      root.querySelectorAll("#styles .chip").forEach((chip) =>
        chip.setAttribute("aria-pressed", chip.dataset.style === form.style));
      showStyle();
    },
    dish: (button) => {
      const key = button.dataset.key;
      if (!form.dishes.has(key) && form.dishes.size >= profileData.max_dishes) {
        toast(`Up to ${profileData.max_dishes} dishes`, true);
        return;
      }
      toggle(button, form.dishes, key);
      showStyle();
    },
    ai: (button) => busy(button, async () => {
      $("#formError").textContent = "";
      try {
        const job = await api("/plan/jobs", { method: "POST", body: read() });
        history.replaceState(null, "", "#/plan");
        showJob(job);
      } catch (error) {
        $("#formError").textContent = error.message;
      }
    }),
    saved: (button) => busy(button, async () => {
      $("#formError").textContent = "";
      try {
        const draft = await api("/plan/from-recipes", { method: "POST", body: read() });
        history.replaceState(null, "", "#/plan");
        showPlanDetail(draft, true);
      } catch (error) {
        $("#formError").textContent = error.message;
      }
    }),
  });
}

// the AI is cooking: show the pan and ask the server every 2 seconds
function showJob(job) {
  view(`<section class="loading">
      <div class="pan" aria-hidden="true">🍳</div>
      <h2 id="jobMessage">${esc(PLAN_MESSAGES[0])}</h2>
      <p class="muted">This can take up to a minute. You can leave this screen:
      the plan keeps cooking.</p></section>`);
  let list = PLAN_MESSAGES, index = 0;
  const say = (text) => { const box = $("#jobMessage"); if (box) box.textContent = text; };
  later(() => { index = Math.min(index + 1, list.length - 1); say(list[index]); }, 4000, true);
  const poll = later(async () => {
    let status;
    try { status = await api(`/plan/jobs/${job.id}`); } catch (error) { return; }
    if (status.message.includes("didn't answer") && list !== SWITCH_MESSAGES) {
      list = SWITCH_MESSAGES; index = 0; say(list[0]);
    }
    if (status.status === "done") {
      stopTimers();
      say("Presenting your dishes…");
      later(() => showPlanDetail(status.draft, true), 900);
    } else if (status.status === "failed") {
      stopTimers();
      view(`<section class="card" style="margin-top:20px">
        <h2>Could not make the meal plan</h2>
        <p class="error-text">${esc(status.error)}</p>
        <a class="button wide" href="#/plan/new">Try again</a></section>`);
    }
  }, 2000, true);
  return poll;
}

// shopping items grouped by supermarket section, in the server's order (Meals/shop_sections.py)
function sections(items) {
  const groups = new Map();
  items.forEach((item) => {
    const key = item.section_name || "Other";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  });
  return [...groups.entries()];
}

function showPlanDetail(plan, hasOther = false) {
  const draft = !plan.saved;
  plan.meals.forEach((meal) => { state.planMeals[meal.name.toLowerCase()] = meal; });
  const scroll = window.scrollY;
  const stretched = plan.total > plan.budget;
  const used = plan.budget ? Math.min(plan.total / plan.budget, 1) : 0;
  const left = plan.budget - plan.spent;

  const meals = plan.meals.map((meal, index) => `
    <article class="card meal-card">
      <h3>${esc(titleCase(meal.name))}</h3>
      <div class="badges">
        ${(meal.dishes || []).length ? `<span class="tag brand">👪 Spread · ${meal.dishes.length} dishes + rice</span>` : ""}
        ${(meal.dishes || []).filter((d) => d.not_for).map((d) => `<span class="tag amber">${esc(DISH_KINDS[d.kind] || "A dish")} not for ${esc(d.not_for.join(", "))}</span>`).join("")}
        ${meal.servings > 1 ? `<span class="tag plain">For ${meal.servings}</span>` : ""}
        ${meal.total_minutes ? `<span class="tag plain">⏱ ${meal.total_minutes} min</span>` : ""}
        ${meal.nutrition ? `<span class="tag plain">🔥 ${esc(meal.nutrition.label)}</span>` : ""}
        ${meal.difficulty_label ? `<span class="tag plain">${esc(meal.difficulty_label)}</span>` : ""}
        ${meal.spice_level ? `<span class="tag amber">${SPICE[meal.spice_level]}</span>` : ""}
        ${meal.advance_prep_minutes ? `<span class="tag amber">Prep ahead</span>` : ""}
      </div>
      <p class="ingredients">${esc(meal.ingredients.map((i) => titleCase(i.name)).join(", "))}</p>
      <div class="actions">
        <a class="button secondary small" href="${recipeLink(meal.name)}">Recipe</a>
        ${draft ? `<button class="button quiet small" data-action="swap" data-index="${index}"
          ${plan.spare_count ? "" : "disabled"}>Swap meal</button>` : ""}
      </div>
    </article>`).join("");

  const n = plan.nutrition;
  const nutrition = n ? `
    <section class="card">
      <h2>Nutrition · an average meal, per person</h2>
      <div class="nutrition">${[[`${Math.round(n.per_meal.kcal / 10) * 10}`, "kcal"],
        [`${Math.round(n.per_meal.protein)} g`, "protein"], [`${Math.round(n.per_meal.carbs)} g`, "carbs"],
        [`${Math.round(n.per_meal.fat)} g`, "fat"]].map(([value, name]) =>
        `<div><b>${value}</b><span>${name}</span></div>`).join("")}</div>
      <p class="small" style="margin:10px 0 0">Across ${plural(n.meals_counted, "meal")}, each person eats about
        ${(Math.round(n.total.kcal / 10) * 10).toLocaleString("en-SG")} kcal
        and ${Math.round(n.total.protein)} g protein. Energy from protein ${n.energy_split.protein}%,
        carbs ${n.energy_split.carbs}%, fat ${n.energy_split.fat}%.${n.meals_left_out.length
          ? ` Leaves out ${esc(n.meals_left_out.map(titleCase).join(", "))}.` : ""}</p>
      <p class="muted small" style="margin:6px 0 0">A rough estimate from the ingredients. Most adults need
        about 2,000 kcal a day, so a main meal is often ${n.guide_kcal[0]}–${n.guide_kcal[1]} kcal.</p>
    </section>` : "";

  // what was actually paid: only for a saved plan (Meals/spending.py)
  const spend = plan.spending;
  const spendCard = draft ? "" : `<section class="card spend-card">
      <div class="row between"><h3 style="margin:0">What you paid</h3>
        <button class="button quiet small" data-action="spending">${spend ? "Change" : "Enter"}</button></div>
      <p class="small" style="margin:4px 0 0">${spend ? `<span class="${spend.difference > 0.005 ? "spend-over" : "spend-under"}">${esc(spend.text)}</span>`
        : `<span class="muted">Type the receipt total, or what items cost, to see how the estimate did.</span>`}</p>
      <a class="button secondary small wide" href="#/receipt/plan" style="margin-top:10px">🧾 Scan the receipt · 1 AI call</a>
    </section>`;

  const shopping = `${spendCard}
    <div class="sticky-basket">
      <div class="row between"><b>In your basket: ${money(plan.spent)}</b>
      <span class="muted small">${plan.bought_count} of ${plan.item_count}</span></div>
      <p class="small ${left < 0 ? "error-text" : "muted"}" style="margin:2px 0 0">${left >= 0
        ? `${money(left)} of your ${money(plan.budget)} budget left`
        : `${money(-left)} over your ${money(plan.budget)} budget`}</p>
    </div>
    ${plan.shopping_list.length ? `<button class="button secondary small wide" data-action="share-list"
      style="margin:0 0 4px">Share the list</button>` : ""}
    ${sections(plan.shopping_list).map(([title, items]) => `
      <h3 class="section-title">${esc(title)}</h3>
      ${items.map((item) => `
      <div class="shop-item ${item.bought ? "done" : ""}">
        <button class="tick" data-action="tick" data-name="${esc(item.name)}" aria-pressed="${item.bought}">
          <span class="box">${item.bought ? "✓" : ""}</span>
          <span class="info"><span class="name">${esc(titleCase(item.name))}</span><br>
          <span class="muted small">${esc(item.product)}${item.bought ? " · in your pantry" : ""}</span>
          ${item.my_price ? `<br><span class="tag brand">Your price · ${esc(item.my_price.store)}</span>`
            : item.shared_price ? `<br><span class="tag plain" title="${esc(item.shared_price.text)}">${esc(item.shared_price.label)} · ${item.shared_price.people} people · ${esc(item.shared_price.store)}</span>` : ""}</span>
        </button>
        <button class="price" data-action="price" data-index="${plan.shopping_list.indexOf(item)}"
          aria-label="Correct the price of ${esc(item.name)}">${money(item.estimated_price_sgd)}<span class="pen">✎</span></button>
      </div>`).join("")}`).join("")}`;

  const root = view(`
    <div class="row between">
      <h1>${draft ? "Your new plan" : "Current plan"}</h1>
      ${draft ? `<span class="tag amber">Not saved</span>` : `<span class="tag">Saved ${esc(shortDate(plan.saved_on))}</span>`}
    </div>
    ${draft && hasOther ? `<p class="muted small">Your current plan stays until you save this one.</p>` : ""}
    ${plan.meals.length < plan.meals_asked ? `<p class="warning">Only ${plan.meals.length} of the
      ${plan.meals_asked} meals you asked for fit your budget, diet and kitchen.</p>` : ""}
    <section class="card">
      <div class="row between"><b>${money(plan.total)}</b>
        <span class="muted small">of ${money(plan.budget)} budget</span></div>
      <div class="budget-bar ${stretched ? "stretched" : ""}"><div style="width:${used * 100}%"></div></div>
      <p class="small ${stretched ? "" : "muted"}" style="margin:0;${stretched ? "color:var(--amber)" : ""}">
        ${stretched ? `Best value: ${money(plan.total - plan.budget)} over` : `${money(plan.remaining)} left`}
        · ${plural(plan.meals.length, "meal")}</p>
    </section>
    <div class="segmented" role="tablist">
      <button data-action="tab" data-tab="meals" aria-pressed="${state.planTab === "meals"}">Meals</button>
      <button data-action="tab" data-tab="shop" aria-pressed="${state.planTab === "shop"}">Shopping (${plan.bought_count}/${plan.item_count})</button>
    </div>
    ${state.planTab === "meals" ? nutrition + meals : shopping}
    <div class="actions">
      ${draft ? `<button class="button" data-action="save">Save plan</button>
                 <button class="button danger" data-action="discard">Discard</button>`
              : `<button class="button secondary" data-action="finish">✓ Finish plan</button>
                 <a class="button quiet" href="#/plan/new">New plan</a>`}
    </div>
    <a class="button quiet small" href="#/history" style="margin-top:8px">Past plans</a>
  `);
  window.scrollTo(0, scroll);
  const which = draft ? "draft" : "current";

  bind(root, {
    tab: (button) => { state.planTab = button.dataset.tab; showPlanDetail(plan, hasOther); },
    swap: (button) => busy(button, async () => {
      const swapped = await api("/plan/draft/swap", { method: "POST", body: { meal_index: Number(button.dataset.index) } });
      toast("Meal swapped");
      showPlanDetail(swapped, hasOther);
    }),
    tick: (button) => busy(button, async () => {
      const bought = button.getAttribute("aria-pressed") !== "true";
      const updated = await api(`/plan/${which}/bought`, { method: "POST", body: { name: button.dataset.name, bought } });
      showPlanDetail(updated, hasOther);
    }),
    "share-list": () => shareText("Shopping list", plan.share_text),
    spending: () => spendingSheet(plan, (updated) => showPlanDetail(updated, hasOther)),
    price: (button) => priceSheet(plan.shopping_list[Number(button.dataset.index)], async () => {
      const plans = await api("/plan");
      showPlanDetail(draft ? plans.draft : plans.current, hasOther);
    }),
    save: (button) => busy(button, async () => {
      const saved = await api("/plan/draft/save", { method: "POST" });
      toast("Plan saved");
      showPlanDetail(saved);
    }),
    discard: (button) => {
      if (!confirm("Discard this plan? Its recipes stay in My Recipes.")) return;
      busy(button, async () => {
        await api("/plan/draft", { method: "DELETE" });
        location.hash = hasOther ? "#/plan/current" : "#/plan/new";
      });
    },
    finish: (button) => {
      if (!confirm("Finished cooking from this plan? It stays in your history.")) return;
      busy(button, async () => {
        await api("/plan/current/finish", { method: "POST" });
        toast("Plan finished. Well done!");
        rateMealsSheet(plan.meals, () => (location.hash = "#/home"));
      });
    },
  });
}

// what was paid: the receipt total and/or what each item cost. Items bought are listed
// first; any can be left blank
function spendingSheet(plan, done) {
  const items = [...plan.shopping_list].sort((a, b) => (b.bought ? 1 : 0) - (a.bought ? 1 : 0));
  const panel = sheet(`<h2>What you paid</h2>
    <p class="muted small">Either is enough. The receipt total is compared with the whole
      plan; item prices only with those items' estimates.</p>
    <label class="field"><span>Receipt total</span>
      <div class="money-input"><input id="receiptTotal" type="number" inputmode="decimal" min="0" step="0.01"
        value="${plan.receipt_total ?? ""}" placeholder="${plan.total.toFixed(2)}"></div></label>
    <p class="small" style="margin:14px 0 6px"><b>Or what items cost</b></p>
    ${items.map((item, i) => `<div class="row between" style="gap:10px;padding:4px 0">
      <span class="small" style="flex:1">${item.bought ? "✓ " : ""}${esc(titleCase(item.name))}
        <br><span class="muted">estimated ${money(item.estimated_price_sgd)}</span></span>
      <div class="money-input" style="width:110px"><input type="number" inputmode="decimal" min="0" step="0.01"
        data-i="${i}" value="${plan.paid[item.name] ?? ""}" aria-label="What ${esc(item.name)} cost"></div></div>`).join("")}
    <p class="error-text" id="spendError"></p>
    <button class="button wide" data-save>Save</button>
    ${plan.spending ? `<button class="button quiet wide" data-clear>Clear what you paid</button>` : ""}
    <button class="button quiet wide" data-close>Cancel</button>`);
  const send = (body) => async (event) => busy(event.target, async () => {
    try {
      const updated = await api("/plan/current/spending", { method: "POST", body });
      panel.close();
      toast(updated.spending ? "Saved what you paid" : "Cleared");
      done(updated);
    } catch (error) {
      $("#spendError", panel).textContent = error.message;
    }
  });
  $("[data-close]", panel).onclick = panel.close;
  $("[data-save]", panel).onclick = (event) => {
    const paid = {};
    panel.querySelectorAll("input[data-i]").forEach((input) => {
      paid[items[Number(input.dataset.i)].name] = input.value === "" ? null : Number(input.value);
    });
    const total = $("#receiptTotal", panel).value;
    send({ paid, receipt_total: total === "" ? null : Number(total) })(event);
  };
  const clear = $("[data-clear]", panel);
  if (clear) clear.onclick = send({ paid: {}, receipt_total: null });
}

// after finishing a plan: a thumbs up or down for each meal, all optional
function rateMealsSheet(meals, done) {
  if (!meals.length) return done();
  const picked = {};
  const panel = sheet(`
    <h2>How were they?</h2>
    <p class="muted small">Rate what you cooked, or skip. Plans pick meals you liked more often, and the ones that weren't for you last.</p>
    ${meals.map((m, i) => `<div class="ability-row"><span><b>${esc(titleCase(m.name))}</b></span>
      <button class="chip" data-action="pick" data-i="${i}" data-v="1" aria-pressed="false" aria-label="Liked ${esc(m.name)}">👍</button>
      <button class="chip" data-action="pick" data-i="${i}" data-v="-1" aria-pressed="false" aria-label="${esc(m.name)} was not for me">👎</button></div>`).join("")}
    <div class="actions"><button class="button secondary" data-action="close">Skip</button>
      <button class="button" data-action="save">Save ratings</button></div>`);
  // tapping outside the sheet skips too
  panel.parentElement.addEventListener("click", (event) => { if (event.target === panel.parentElement) done(); });
  bind(panel, {
    pick: (button) => {
      const i = button.dataset.i, value = Number(button.dataset.v);
      picked[i] = picked[i] === value ? 0 : value;
      panel.querySelectorAll(`[data-i="${i}"]`).forEach((b) =>
        b.setAttribute("aria-pressed", Number(b.dataset.v) === picked[i]));
    },
    close: () => { panel.close(); done(); },
    save: (button) => busy(button, async () => {
      const ratings = Object.entries(picked).filter(([, v]) => v)
        .map(([i, rating]) => ({ name: meals[i].name, rating }));
      if (ratings.length) await api("/recipes/ratings", { method: "POST", body: { ratings } });
      panel.close();
      if (ratings.length) toast("Thanks! Plans will use your ratings");
      done();
    }),
  });
}

// ---------- recipes ----------

async function showRecipes() {
  const data = await api("/recipes");
  state.recipes = data.recipes;
  const mineCount = state.recipes.filter((r) => r.favourite || r.own).length;
  const root = view(`
    <div class="row between"><h1>My Recipes</h1>
      <div class="row" style="gap:8px"><a class="button secondary small" href="#/import">Import</a>
      <a class="button small" href="${editLink()}">+ New recipe</a></div></div>
    <div class="segmented">
      <button data-action="rtab" data-tab="mine" aria-pressed="${state.recipeTab === "mine"}">Favourites &amp; mine (${mineCount})</button>
      <button data-action="rtab" data-tab="all" aria-pressed="${state.recipeTab === "all"}">All (${state.recipes.length})</button>
    </div>
    <input id="search" type="search" placeholder="Search recipes or ingredients" value="${esc(state.query)}">
    <div class="chips scroll-x" style="margin:10px 0">
      ${RECIPE_FILTERS.map(([key, label]) =>
        `<button class="chip" data-action="filter" data-key="${key}" aria-pressed="${state.filters.has(key)}">${esc(label)}</button>`).join("")}
    </div>
    <div class="row between" style="margin-bottom:10px">
      <span class="muted small" id="recipeCount"></span>
      <select id="sort" style="width:auto;min-height:38px">${Object.entries(SORTS).map(([key, [label]]) =>
        `<option value="${key}" ${key === state.sort ? "selected" : ""}>${label}</option>`).join("")}</select>
    </div>
    <div id="recipeList"></div>
    ${data.archived_count ? `<p class="center"><a class="button quiet small" href="#/archived">Archived (${data.archived_count})</a></p>` : ""}
  `);
  renderRecipeList();
  $("#search").addEventListener("input", (event) => { state.query = event.target.value; renderRecipeList(); });
  $("#sort").addEventListener("change", (event) => { state.sort = event.target.value; renderRecipeList(); });
  bind(root, {
    rtab: (button) => {
      state.recipeTab = button.dataset.tab;
      root.querySelectorAll("[data-action=rtab]").forEach((b) => b.setAttribute("aria-pressed", b === button));
      renderRecipeList();
    },
    filter: (button) => {
      const key = button.dataset.key;
      if (state.filters.has(key)) state.filters.delete(key); else state.filters.add(key);
      button.setAttribute("aria-pressed", state.filters.has(key));
      renderRecipeList();
    },
    fav: (button, event) => {
      event.stopPropagation();
      const recipe = state.recipes.find((r) => r.name === button.dataset.name);
      busy(button, async () => {
        await api(`/recipes/${encodeURIComponent(recipe.name)}/favourite`, { method: recipe.favourite ? "DELETE" : "PUT" });
        recipe.favourite = !recipe.favourite;
        renderRecipeList();
      });
    },
    open: (card) => { location.hash = recipeLink(card.dataset.name); },
  });
}

function renderRecipeList() {
  const query = state.query.trim().toLowerCase();
  const pool = state.recipeTab === "mine" ? state.recipes.filter((r) => r.favourite || r.own) : state.recipes;
  const tests = RECIPE_FILTERS.filter(([key]) => state.filters.has(key)).map(([, , test]) => test);
  const shown = pool.filter((r) => (!query || r.name.toLowerCase().includes(query)
      || r.ingredient_names.some((n) => n.toLowerCase().includes(query)))
    && tests.every((test) => test(r)))
    .sort(SORTS[state.sort][1]);
  $("#recipeCount").textContent = `Showing ${shown.length} of ${pool.length}`;
  $("#recipeList").innerHTML = shown.length ? shown.map((r) => `
    <article class="card recipe-card" data-action="open" data-name="${esc(r.name)}">
      <div class="row between" style="align-items:flex-start">
        <div style="min-width:0">
          <h3>${esc(titleCase(r.name))} ${r.own ? `<span class="tag brand">Mine</span>` : ""}</h3>
          <div class="badges">
            ${r.rating ? `<span class="tag ${r.rating > 0 ? "good" : "plain"}">${r.rating > 0 ? "👍 Liked" : "👎 Not for me"}</span>` : ""}
            ${r.facts.minutes ? `<span class="tag plain">⏱ ${r.facts.minutes} min</span>` : ""}
            ${r.facts.kcal ? `<span class="tag plain">🔥 ≈${Math.round(r.facts.kcal / 10) * 10} kcal</span>` : ""}
            ${r.facts.spice ? `<span class="tag amber">${SPICE[r.facts.spice]}</span>` : ""}
          </div>
        </div>
        <button class="heart" data-action="fav" data-name="${esc(r.name)}"
          aria-label="${r.favourite ? "Remove from favourites" : "Add to favourites"}">${r.favourite ? "♥" : "♡"}</button>
      </div>
      <p class="muted small" style="margin:0">${esc(r.ingredient_names.map(titleCase).join(", "))}</p>
      <p class="meta">About ${money(r.facts.cost)} to buy${r.facts.pantry
        ? ` · ${plural(r.facts.pantry, "ingredient")} already in your pantry` : ""}</p>
      ${r.warnings.length ? `<p class="small" style="color:var(--amber);margin:4px 0 0">Plans skip it: ${esc(r.warnings[0])}</p>` : ""}
    </article>`).join("")
    : `<p class="muted center" style="padding:30px 0">${pool.length
      ? "No recipe matches. Try fewer filters."
      : state.recipeTab === "mine" ? "No favourites yet. Tap ♡ on a recipe you like." : "No recipes yet. Plan meals with the AI first."}</p>`;
}

async function showRecipe(name) {
  let recipe;
  try {
    recipe = await api(`/recipes/${encodeURIComponent(name)}`);
  } catch (error) {
    recipe = state.planMeals[name.toLowerCase()];   // a plan meal not in the library
    if (!recipe) throw error;
  }
  const key = recipe.name.toLowerCase();
  const base = recipe.servings || 1;
  const draw = () => {
    const servings = state.servings[key] || recipe.preferred_servings || base;
    const factor = servings / base;
    const root = view(`
      <button class="button quiet back" data-action="back">‹ Back</button>
      <div class="row between" style="align-items:flex-start">
        <h1>${esc(titleCase(recipe.name))}</h1>
        ${"favourite" in recipe ? `<button class="heart" data-action="fav"
          aria-label="${recipe.favourite ? "Remove from favourites" : "Add to favourites"}">${recipe.favourite ? "♥" : "♡"}</button>` : ""}
      </div>
      <div class="badges">
        ${recipe.own ? `<span class="tag brand">Mine</span>` : ""}
        ${(recipe.dishes || []).length ? `<span class="tag brand">👪 Family spread</span>` : ""}
        ${recipe.total_minutes ? `<span class="tag plain">⏱ ${recipe.total_minutes} min</span>` : ""}
        ${recipe.difficulty_label ? `<span class="tag plain">${esc(recipe.difficulty_label)}</span>` : ""}
        <span class="tag ${recipe.spice_level ? "amber" : "plain"}">${SPICE[recipe.spice_level || 0]}</span>
      </div>
      ${"rating" in recipe ? `<div class="rate-row"><span class="muted small">Cooked it?</span>
        <button class="chip" data-action="rate" data-v="1" aria-pressed="${recipe.rating === 1}">👍 Liked it</button>
        <button class="chip" data-action="rate" data-v="-1" aria-pressed="${recipe.rating === -1}">👎 Not for me</button></div>` : ""}
      ${(recipe.warnings || []).map((w) => `<p class="warning">Plans skip it: ${esc(w)}
        <a href="${/kitchen/i.test(w) ? "#/kitchen" : "#/diet"}">${/kitchen/i.test(w) ? "Open My Kitchen" : "Open Diet &amp; Allergies"}</a></p>`).join("")}
      ${recipe.advance_prep_minutes ? `<p class="warning">Prep ahead: ${esc(recipe.advance_prep_note || `${recipe.advance_prep_minutes} min before cooking`)}</p>` : ""}
      ${recipe.notes ? `<section class="card"><h2>Your notes</h2><p class="notes">${esc(recipe.notes)}</p></section>` : ""}
      ${(recipe.dishes || []).length ? `<section class="card"><h2>On the table</h2>
        <ul class="ingredient-list"><li><span>Plain rice</span></li>${recipe.dishes.map((d) => `<li><span>${esc(titleCase(d.name))}</span>
          <span class="muted small">${esc(DISH_KINDS[d.kind] || "")}${d.not_for ? ` · not for ${esc(d.not_for.join(", "))}` : ""}</span></li>`).join("")}</ul>
        <p class="muted small">Cooked together: each step says which dish it's for.</p></section>` : ""}
      <section class="card">
        <div class="row between"><h2 style="margin:0">Ingredients</h2>
          <div class="stepper"><button data-action="serv" data-d="-1" aria-label="Fewer servings">−</button>
          <output>${servings}</output><button data-action="serv" data-d="1" aria-label="More servings">+</button></div></div>
        <p class="muted small" style="margin-top:6px">${plural(servings, "serving")}</p>
        <ul class="ingredient-list">${recipe.ingredients.map((i) => `<li>
          <span>${esc(titleCase(i.name))}<br><span class="muted small">${esc(i.product)}</span></span>
          <span style="text-align:right;white-space:nowrap">${i.quantity ? `${amount(i.quantity * factor)} ${esc(i.unit || "")}` : ""}</span></li>`).join("")}</ul>
      </section>
      ${recipe.nutrition ? nutritionCard(recipe.nutrition) : ""}
      ${(recipe.equipment || []).length ? `<section class="card"><h2>You'll need</h2>
        <div class="chips">${recipe.equipment.map((e) => `<span class="tag plain">${esc(titleCase(e))}</span>`).join("")}</div></section>` : ""}
      ${(recipe.steps || []).length ? `<section class="card"><h2>Method</h2>
        <ol class="step-list">${recipe.steps.map((step) => `<li><span>${esc(step)}</span></li>`).join("")}</ol>
        ${factor !== 1 ? `<p class="muted small">Amounts inside the steps are for ${plural(base, "serving")}.</p>` : ""}</section>` : ""}
      ${"favourite" in recipe ? `<div class="actions">${recipe.own
        ? `<a class="button secondary" href="${editLink(recipe.name)}">Edit</a>
           <button class="button danger" data-action="delete">Delete</button>`
        : `<a class="button secondary" href="${editLink(recipe.name)}">Make my own version</a>`}</div>
        ${recipe.own ? "" : `<p class="muted small center">Your version is saved as your own copy; this one stays as it is.</p>`}` : ""}
    `);
    bind(root, {
      back: () => (history.length > 1 ? history.back() : (location.hash = "#/recipes")),
      serv: (button) => {
        state.servings[key] = Math.min(12, Math.max(1, servings + Number(button.dataset.d)));
        draw();
      },
      fav: (button) => busy(button, async () => {
        await api(`/recipes/${encodeURIComponent(recipe.name)}/favourite`, { method: recipe.favourite ? "DELETE" : "PUT" });
        recipe.favourite = !recipe.favourite;
        toast(recipe.favourite ? "Added to favourites" : "Removed from favourites");
        draw();
      }),
      // tapping the chosen thumb again clears it
      rate: (button) => busy(button, async () => {
        const value = Number(button.dataset.v);
        const rating = recipe.rating === value ? 0 : value;
        await api(`/recipes/${encodeURIComponent(recipe.name)}/rating`, { method: "PUT", body: { rating } });
        recipe.rating = rating;
        toast(rating > 0 ? "Liked. Plans pick it more often" : rating < 0 ? "Noted. Plans pick it last" : "Rating cleared");
        draw();
      }),
      delete: (button) => {
        if (!confirm(`Delete ${titleCase(recipe.name)}? It moves to Archived, so you can restore it any time.`)) return;
        busy(button, async () => {
          await api(`/recipes/${encodeURIComponent(recipe.name)}/own`, { method: "DELETE" });
          toast("Moved to Archived");
          location.replace("#/recipes");
        });
      },
    });
  };
  draw();
}

// calories, protein, carbs and fat for one serving (server: Meals/nutrition.py)
function nutritionCard(n) {
  const tiles = [[`${Math.round(n.kcal / 10) * 10}`, "kcal"], [`${Math.round(n.protein)} g`, "protein"],
    [`${Math.round(n.carbs)} g`, "carbs"], [`${Math.round(n.fat)} g`, "fat"]];
  return `<section class="card"><h2>Nutrition per serving</h2>
    <div class="nutrition">${tiles.map(([value, name]) =>
      `<div><b>${value}</b><span>${name}</span></div>`).join("")}</div>
    <p class="muted small" style="margin:8px 0 0">A rough estimate from the ingredients, for one serving.${n.missing.length
      ? ` Leaves out ${esc(n.missing.map(titleCase).join(", "))}.` : ""}</p></section>`;
}

// ---------- pantry ----------

async function showPantry() {
  const { items } = await api("/pantry");
  drawPantry(items);
}

function drawPantry(items) {
  const root = view(`
    <div class="row between"><h1>My Pantry</h1>
      <div class="row" style="gap:8px"><a class="button secondary small" href="#/scan">📷 Scan</a>
      <button class="button small" data-action="add">+ Add</button></div></div>
    <p class="muted">${plural(items.length, "item")} · soonest to expire first</p>
    ${items.length ? items.map((item) => `
      <button class="pantry-item" data-action="edit" data-id="${item.id}">
        <span class="info"><span class="name">${esc(titleCase(item.name))}</span><br>
        <span class="muted small">${esc(amount(item.quantity))} ${esc(item.unit)}</span></span>
        ${daysTag(item.days_left)}
      </button>`).join("")
      : `<p class="muted center" style="padding:30px 0">Your pantry is empty. Add what you have,
         or tick items on your shopping list.</p>`}
  `);
  bind(root, {
    add: () => pantrySheet(null),
    edit: (button) => pantrySheet(items.find((i) => i.id === Number(button.dataset.id))),
  });
}

function pantrySheet(item) {
  const unitOptions = [...new Set([...(item ? [item.unit] : []), ...UNITS])];
  const panel = sheet(`
    <h2>${item ? esc(titleCase(item.name)) : "Add to pantry"}</h2>
    ${item ? "" : `<label class="field"><span>What is it?</span>
      <input id="pName" type="text" maxlength="60" placeholder="e.g. eggs" autocomplete="off"></label>`}
    <div class="row" style="align-items:flex-end">
      <label class="field" style="flex:1"><span>Amount</span>
        <input id="pQty" type="number" inputmode="decimal" min="0.01" step="any" value="${item ? item.quantity : 1}"></label>
      <label class="field" style="flex:1"><span>Unit</span>
        <select id="pUnit">${unitOptions.map((u) => `<option ${u === (item ? item.unit : "pcs") ? "selected" : ""}>${esc(u)}</option>`).join("")}</select></label>
    </div>
    <label class="field"><span>Expiry date</span>
      <input id="pExpiry" type="date" value="${item && item.expiry_date ? item.expiry_date : ""}"></label>
    <p class="muted small" style="margin-top:-8px">${item ? "Leave empty if it doesn't expire."
      : "Leave empty and AffordEat estimates it for common foods."}</p>
    <p class="error-text" id="pError"></p>
    <div class="actions">
      <button class="button" data-action="save">${item ? "Save" : "Add"}</button>
      ${item ? `<button class="button danger" data-action="remove">Remove</button>` : ""}
      <button class="button quiet" data-action="cancel">Cancel</button>
    </div>
  `);
  if (!item) setTimeout(() => $("#pName", panel).focus(), 50);
  bind(panel, {
    cancel: () => panel.close(),
    save: (button) => busy(button, async () => {
      const quantity = Number($("#pQty", panel).value);
      const unit = $("#pUnit", panel).value;
      const expiry = $("#pExpiry", panel).value || null;
      try {
        let result;
        if (item) {
          result = await api(`/pantry/${item.id}`, { method: "PATCH", body: {
            quantity, unit, expiry_date: expiry, clear_expiry: !expiry } });
        } else {
          const name = $("#pName", panel).value.trim();
          if (!name) throw new Error("Type what the item is.");
          result = await api("/pantry", { method: "POST", body: { name, quantity, unit, expiry_date: expiry } });
          toast(result.stacked ? `Added to the ${titleCase(name)} you already had` : `Added ${titleCase(name)}`);
        }
        panel.close();
        drawPantry(result.items);
      } catch (error) {
        $("#pError", panel).textContent = error.message;
      }
    }),
    remove: (button) => {
      if (!confirm(`Remove ${titleCase(item.name)} from your pantry?`)) return;
      busy(button, async () => {
        const result = await api(`/pantry/${item.id}`, { method: "DELETE" });
        panel.close();
        toast(`Removed ${titleCase(item.name)}`);
        drawPantry(result.items);
      });
    },
  });
}

// ---------- routing ----------

async function route() {
  routeId += 1;
  stopTimers();
  document.querySelectorAll(".backdrop").forEach((b) => b.remove());
  const [name = "home", ...rest] = location.hash.replace(/^#\/?/, "").split("/");
  const tab = { welcome: "home", recipe: "recipes", "recipe-edit": "recipes", archived: "recipes", import: "recipes", scan: "pantry", receipt: rest[0] === "plan" ? "plan" : "pantry", history: "plan", household: "home" }[name] || (NAV.includes(name) ? name : "home");
  document.querySelectorAll("#nav a").forEach((link) => {
    if (link.dataset.tab === tab) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  window.scrollTo(0, 0);
  showSetupBar(name);
  try {
    if (name === "plan" && rest[0] === "new") await showPlanForm();
    else if (name === "plan") await showPlan(rest[0]);
    else if (name === "recipes") await showRecipes();
    else if (name === "recipe") await showRecipe(decodeURIComponent(rest.join("/")));
    else if (name === "recipe-edit") await showRecipeEditor(rest.length ? decodeURIComponent(rest.join("/")) : null);
    else if (name === "archived") await showArchived();
    else if (name === "import") await showImport();
    else if (name === "pantry") await showPantry();
    else if (name === "kitchen") await showKitchen();
    else if (name === "diet") await showDiet();
    else if (name === "scan") await showScan();
    else if (name === "receipt") await showReceipt(rest[0]);
    else if (name === "history" && rest[0]) await showPastPlan(Number(rest[0]));
    else if (name === "history") await showHistory();
    else if (name === "welcome") await showWelcome();
    else if (name === "household") await showHousehold();
    else await showHome();
    document.body.classList.remove("locked");
  } catch (error) {
    if (error.message === "locked") return;
    const offline = /reach the AffordEat server/.test(error.message);
    view(`<section class="card" style="margin-top:20px"><h2>${offline ? "Can't connect" : "Something went wrong"}</h2>
      <p class="error-text">${esc(error.message)}</p>
      ${offline ? "" : `<p class="muted small">Is the AffordEat server still running?</p>`}
      <button class="button" onclick="route()">Try again</button></section>`);
  }
}

// what others in the household change (a ticked item, a pantry item, a new plan) shows
// up without reloading: when the app is opened again, and every 30 seconds on the
// screens people watch together. Never while typing, in a sheet, or on a form
const LIVE_SCREENS = new Set(["home", "plan", "pantry", "recipes", "recipe", "history",
  "household", "archived"]);
async function refreshQuietly() {
  if (document.visibilityState !== "visible" || document.querySelector(".backdrop")) return;
  if (!navigator.onLine) return;      // e.g. just woken up: no error screen for that
  const active = document.activeElement;
  if (active && /^(INPUT|TEXTAREA|SELECT)$/.test(active.tagName)) return;
  const [name = "home", sub] = location.hash.replace(/^#\/?/, "").split("/");
  if (!LIVE_SCREENS.has(name) || (name === "plan" && sub === "new")) return;
  if (name === "plan" && document.querySelector(".pan")) return;   // the AI is cooking
  const y = window.scrollY;
  await route();
  window.scrollTo(0, y);
}
document.addEventListener("visibilitychange", refreshQuietly);
setInterval(() => {
  const name = location.hash.replace(/^#\/?/, "").split("/")[0] || "home";
  if (["home", "plan", "pantry"].includes(name)) refreshQuietly();
}, 30000);

// swipe left or right on a screen to move between the bottom tabs
(function enableSwipe() {
  let start = null;
  const main = $("#view");
  main.addEventListener("touchstart", (event) => {
    const touch = event.touches[0];
    // no swiping away from the recipe editor, so nothing typed is lost
    start = event.target.closest(".scroll-x, input, select, textarea") || $(".editor", main) ? null : { x: touch.clientX, y: touch.clientY };
  }, { passive: true });
  main.addEventListener("touchend", (event) => {
    if (!start || document.querySelector(".backdrop")) return;
    const touch = event.changedTouches[0];
    const dx = touch.clientX - start.x, dy = touch.clientY - start.y;
    start = null;
    if (Math.abs(dx) < 80 || Math.abs(dy) > Math.abs(dx) * 0.6) return;
    const current = $("#nav a[aria-current=page]");
    const index = NAV.indexOf(current ? current.dataset.tab : "home");
    const next = NAV[index + (dx < 0 ? 1 : -1)];
    if (next) location.hash = `#/${next}`;
  }, { passive: true });
})();

window.addEventListener("hashchange", route);
route();
