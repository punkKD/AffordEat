"use strict";
// Getting started on the phone (#/welcome): the same three steps as the desktop's first
// run (Profile/first_run.py). It opens by itself until the user finishes or skips it.
// While it's open, Diet & Allergies, My Kitchen and My Pantry show a bar back to it.

const SETUP_OPEN = "setupOpen";          // localStorage: Getting started is under way
const SETUP_VISITED = "setupVisited";    // the steps opened (no restrictions is an answer)
const SETUP_SCREENS = { diet: "profile", kitchen: "kitchen", pantry: "my_pantry" };

const setupVisited = () => new Set(JSON.parse(localStorage.getItem(SETUP_VISITED) || "[]"));

async function showWelcome() {
  const setup = await api("/setup");
  localStorage.setItem(SETUP_OPEN, "1");
  const visited = setupVisited();
  const steps = setup.steps.map((step) => ({ ...step, done: step.has_data || visited.has(step.id) }));
  const count = steps.filter((step) => step.done).length;
  const allDone = count === steps.length;
  const root = view(`
    <h1>Welcome to AffordEat!</h1>
    <p class="muted">Three quick steps so your meal plans fit you and your budget. Each takes
      about a minute, and you can change them any time.</p>
    <p class="small" style="font-weight:600">${count} of ${steps.length} steps done</p>
    ${steps.map((step, i) => `
      <section class="card setup-card${step.done ? " done" : ""}">
        <div class="row between">
          <span class="setup-number">${step.done ? "✓" : i + 1}</span>
          <span class="tag ${step.done ? "" : "plain"}">${step.done ? "✓ Done" : "Not yet"}</span>
        </div>
        <h2><span aria-hidden="true">${esc(step.icon)}</span> ${esc(step.title)}</h2>
        <p class="muted small">${esc(step.text)}</p>
        <a class="button wide ${step.done ? "secondary" : ""}" href="${step.link}"
          data-action="open" data-step="${step.id}">${step.done ? "Change" : esc(step.button)}</a>
      </section>`).join("")}
    <button class="button wide ${allDone ? "" : "secondary"}" data-action="finish">
      ${allDone ? "Start using AffordEat" : count ? "Skip the rest for now" : "Skip for now"}</button>
  `);
  bind(root, {
    open: (link) => {
      const seen = setupVisited();
      seen.add(link.dataset.step);
      localStorage.setItem(SETUP_VISITED, JSON.stringify([...seen]));
      location.hash = link.getAttribute("href");
    },
    finish: (button) => busy(button, async () => {
      await api("/setup/finish", { method: "POST" });
      localStorage.removeItem(SETUP_OPEN);
      localStorage.removeItem(SETUP_VISITED);
      toast(allDone ? "You're all set" : "You can finish setting up any time from Home");
      location.hash = "#/home";
    }),
  });
}

// the bar under the top bar, on the setup screens while Getting started is open
function showSetupBar(screen) {
  const bar = $("#setupBar");
  if (bar) bar.hidden = !(localStorage.getItem(SETUP_OPEN) && screen in SETUP_SCREENS);
}
