"use strict";
// Past plans (#/history, #/history/<id>): every saved plan, newest first. "Use this
// plan again" saves a fresh copy as the current plan (latest prices, nothing bought);
// the old plan stays in the history as it was

const PLAN_STATUS = {
  active: ["Current", "tag"],
  completed: ["Finished", "tag plain"],
  replaced: ["Replaced", "tag plain"],
};

async function showHistory() {
  const { plans, track_record: record } = await api("/history");
  const root = view(`
    <a class="button quiet back" href="#/plan">‹ Plan</a>
    <h1>Past plans</h1>
    <p class="muted">Cook a plan you liked again: it comes back with your latest prices.</p>
    ${record ? `<section class="card"><h3 style="margin:0 0 4px">Estimates vs what you paid</h3>
      <p class="small" style="margin:0">${esc(record.text)}</p>
      <p class="muted small" style="margin:4px 0 0">Paid ${money(record.actual)} against ${money(record.estimate)} estimated.
        ${record.percent > 5 ? "Plan with a little more budget, or correct prices that keep coming out low." : ""}</p></section>` : ""}
    ${plans.length ? plans.map((p) => {
      const [label, tag] = PLAN_STATUS[p.status] || [p.status, "tag plain"];
      return `<article class="card recipe-card" data-action="open" data-id="${p.id}">
        <div class="row between"><h3 style="margin:0">${esc(longDate(p.date_created))}</h3>
          <span class="${tag}">${esc(label)}</span></div>
        <p class="small" style="margin:6px 0 4px">${esc(p.meal_names.map(titleCase).join(" · "))}</p>
        <p class="meta">${money(p.estimated_total_sgd)} of ${money(p.budget)} · ${plural(p.meal_names.length, "meal")}
          · ${p.bought_count} of ${p.item_count} bought</p>
        ${p.spending ? `<p class="meta" style="margin-top:2px">${spentText(p.spending)}</p>` : ""}
      </article>`;
    }).join("") : `<p class="muted center" style="padding:30px 0">No saved plans yet.</p>`}
  `);
  bind(root, { open: (card) => { location.hash = `#/history/${card.dataset.id}`; } });
}

// "Paid $43.20 · $3.10 more (+8%)" for a plan with what was paid entered
function spentText(s) {
  const gap = Math.abs(s.difference) < 0.005 ? "as estimated"
    : `${money(Math.abs(s.difference))} ${s.difference > 0 ? "more" : "less"}${s.percent !== null ? ` (${s.percent > 0 ? "+" : ""}${s.percent}%)` : ""}`;
  const what = s.basis === "receipt" ? "" : s.items_priced < s.item_count ? ` for ${s.items_priced} of ${s.item_count} items` : "";
  return `<span class="${s.difference > 0.005 ? "spend-over" : "spend-under"}">Paid ${money(s.actual)}${what} · ${gap}</span>`;
}

function longDate(iso) {
  return iso ? new Date(iso).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" }) : "";
}

async function showPastPlan(planId) {
  const plan = await api(`/history/${planId}`);
  plan.meals.forEach((meal) => { state.planMeals[meal.name.toLowerCase()] = meal; });
  const [label, tag] = PLAN_STATUS[plan.status] || [plan.status, "tag plain"];
  const root = view(`
    <a class="button quiet back" href="#/history">‹ Past plans</a>
    <div class="row between"><h1>${esc(longDate(plan.saved_on))}</h1><span class="${tag}">${esc(label)}</span></div>
    <section class="card">
      <div class="row between"><b>${money(plan.total)}</b>
        <span class="muted small">of ${money(plan.budget)} budget</span></div>
      <p class="muted small" style="margin:4px 0 0">With your latest prices · ${plural(plan.meals.length, "meal")}</p>
      ${plan.spending ? `<p class="small" style="margin:8px 0 0">${esc(plan.spending.text)}</p>` : ""}
    </section>
    ${plan.status === "active" ? `<a class="button wide" href="#/plan/current">Open current plan</a>`
      : `<button class="button wide" data-action="reuse">Use this plan again</button>`}
    <h2 class="section-title">Meals</h2>
    ${plan.meals.map((meal) => `<a class="card recipe-card" href="${recipeLink(meal.name)}">
      <h3>${esc(titleCase(meal.name))}</h3>
      <p class="ingredients muted small" style="margin:0">${esc(meal.ingredients.map((i) => titleCase(i.name)).join(", "))}</p></a>`).join("")}
    <h2 class="section-title">Shopping list</h2>
    <section class="card">${plan.shopping_list.map((item) => `<div class="row between" style="padding:6px 0">
      <span>${item.bought ? "✓ " : ""}${esc(titleCase(item.name))}<br><span class="muted small">${esc(item.product)}</span></span>
      <b>${money(item.estimated_price_sgd)}</b></div>`).join("")}</section>
  `);
  bind(root, {
    reuse: (button) => {
      if (!confirm("Use this plan again? It becomes your current plan with nothing bought yet. "
        + "Your current plan, if you have one, moves to your past plans.")) return;
      busy(button, async () => {
        await api(`/history/${planId}/reuse`, { method: "POST" });
        toast("This plan is your current plan again");
        state.planTab = "shop";
        location.hash = "#/plan/current";
      });
    },
  });
}
