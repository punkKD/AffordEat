// #/household: who you are, who you share with, and joining or leaving.
// The household shares the pantry, My Kitchen, recipes and meal plans; diet, allergies,
// cooking skill, spice, ratings and favourites are each person's own. Everyone has their
// own login link (no passwords), made here.

function loginLink(path) {
  return location.origin + path;
}

// a login link to pass on: the phone's share menu when there is one, else copy it
async function shareLink(name, path) {
  const url = loginLink(path);
  if (navigator.share) {
    try {
      await navigator.share({ title: "AffordEat", text: `${name}'s AffordEat login link. Keep it private: anyone with it can use AffordEat as ${name}.`, url });
      return;
    } catch (error) {
      if (error && error.name === "AbortError") return;
    }
  }
  await copyText(url, "Link copied");
}

async function copyText(text, done = "Copied") {
  try {
    await navigator.clipboard.writeText(text);
    toast(done);
  } catch {
    // no clipboard (e.g. not https): show it so it can be copied by hand
    const panel = sheet(`<h2>Copy this</h2><textarea rows="3" readonly>${esc(text)}</textarea>
      <button class="button wide" data-close>Done</button>`);
    $("textarea", panel).select();
    $("[data-close]", panel).onclick = panel.close;
  }
}

// a new person's link, shown once after adding them
function linkSheet(name, path) {
  const panel = sheet(`<h2>${esc(name)}'s login link</h2>
    <p class="muted small">Send it to ${esc(name)} privately. Opening it on their phone signs
      them in as ${esc(name)}: no password needed. You can find it again under Household.</p>
    <p class="small" style="word-break:break-all"><code>${esc(loginLink(path))}</code></p>
    <button class="button wide" data-share>Share link</button>
    <button class="button quiet wide" data-close>Done</button>`);
  $("[data-share]", panel).onclick = () => shareLink(name, path);
  $("[data-close]", panel).onclick = panel.close;
}

function memberRow(member, household) {
  const allergies = [...member.allergies, ...member.custom_allergies];
  return `<div class="list-row" style="display:block">
    <div class="row between">
      <b>${esc(member.name)}${member.me ? ` <span class="tag plain">You</span>` : ""}</b>
      ${member.me ? "" : `<span class="row" style="gap:6px">
        <button class="button quiet small" data-action="link" data-id="${member.id}">Login link</button>
        ${member.own_space ? "" : `<button class="button quiet small" data-action="remove" data-id="${member.id}" data-name="${esc(member.name)}">Remove</button>`}
      </span>`}
    </div>
    <p class="muted small" style="margin:4px 0 0">${allergies.length
      ? `Allergies: ${allergies.map((a) => esc(titleCase(a))).join(", ")}`
      : "No allergies saved"}</p>
  </div>`;
}

async function showHousehold() {
  const data = await api("/household");
  const { me, household } = data;
  const others = household.members.length - 1;
  const root = view(`
    <h1>Household</h1>
    <p class="muted">Share a pantry, kitchen, recipes and meal plans with the people you cook for.</p>

    <section class="card">
      <h2>You</h2>
      <label class="field"><span>Your name</span>
        <div class="row"><input type="text" id="myName" maxlength="40" value="${esc(me.name)}">
        <button class="button secondary small" data-action="rename-me">Save</button></div></label>
      <p class="muted small">Your login link signs you in on another phone. Keep it private.</p>
      <div class="actions">
        <button class="button secondary small" data-action="my-link">Share my link</button>
        <button class="button quiet small" data-action="new-link">Get a new link</button>
      </div>
    </section>

    <section class="card">
      <h2>${esc(household.name)}</h2>
      ${household.members.map((member) => memberRow(member, household)).join("")}
      ${others ? `<p class="muted small" style="margin-top:10px">Meal plans avoid
        <b>everyone's</b> allergies here. Diets (e.g. vegetarian), cooking skill and spice are
        each person's own.</p>` : ""}
      <h3 style="margin-top:14px">Add someone</h3>
      <div class="row"><input type="text" id="newName" maxlength="40" placeholder="Their name, e.g. Mum">
        <button class="button small" data-action="add">Add</button></div>
      <p class="muted small">They get their own login link and join this household.</p>
      <h3 style="margin-top:14px">Invite code</h3>
      <p class="muted small">Someone who already uses AffordEat here can join with this code.</p>
      <div class="row between"><b style="font-size:1.3em;letter-spacing:3px">${esc(household.invite_code)}</b>
        <span class="row" style="gap:6px">
          <button class="button quiet small" data-action="copy-code">Copy</button>
          <button class="button quiet small" data-action="new-code">New code</button></span></div>
      <details style="margin-top:12px"><summary class="small">Rename household</summary>
        <div class="row" style="margin-top:8px"><input type="text" id="householdName" maxlength="40" value="${esc(household.name)}">
        <button class="button secondary small" data-action="rename-household">Save</button></div></details>
    </section>

    <section class="card">
      <h3>What's shared</h3>
      <p class="small"><b>Shared:</b> pantry, My Kitchen, recipes you write (with notes), meal
        plans, the shopping list and price corrections.<br>
        <b>Just yours:</b> diet and allergies, cooking skill and spice, ratings and favourites.</p>
    </section>

    ${household.own_space ? "" : `<section class="card">
      <h3>Leave ${esc(household.name)}</h3>
      <p class="muted small">You go back to your own space, as you left it, with a copy of the
        recipes you wrote here. The pantry and kitchen stay with the household.</p>
      <button class="button secondary wide" data-action="leave">Leave household</button>
    </section>`}

    <section class="card">
      <h3>Join another household</h3>
      <label class="field"><span>Their invite code</span>
        <input type="text" id="joinCode" maxlength="20" autocapitalize="characters" placeholder="e.g. K7MQ2P"></label>
      <label class="row small" style="margin-bottom:12px"><input type="checkbox" id="bringRecipes" checked>
        Bring my recipes (a copy)</label>
      <button class="button secondary wide" data-action="join">Join</button>
    </section>
  `);

  const again = (message) => { if (message) toast(message); showHousehold(); };
  bind(root, {
    "rename-me": (button) => busy(button, async () => {
      await api("/me", { method: "PUT", body: { name: $("#myName").value } });
      again("Saved");
    }),
    "my-link": () => shareLink(me.name, me.login_path),
    "new-link": (button) => {
      if (!confirm("Make a new login link? Your old link stops working on other phones. This phone stays signed in.")) return;
      busy(button, async () => {
        const fresh = await api("/me/new-link", { method: "POST" });
        linkSheet(fresh.me.name, fresh.me.login_path);
        showHousehold();
      });
    },
    add: (button) => busy(button, async () => {
      const added = await api("/household/people", { method: "POST", body: { name: $("#newName").value } });
      await showHousehold();
      linkSheet(added.name, added.login_path);
    }),
    link: (button) => busy(button, async () => {
      const found = await api(`/household/members/${button.dataset.id}/link`);
      linkSheet(found.name, found.login_path);
    }),
    remove: (button) => {
      const name = button.dataset.name;
      if (!confirm(`Remove ${name} from ${household.name}? They go back to their own space with a copy of the recipes they wrote.`)) return;
      busy(button, async () => {
        await api(`/household/members/${button.dataset.id}/remove`, { method: "POST" });
        again(`${name} was removed`);
      });
    },
    "copy-code": () => copyText(household.invite_code, "Code copied"),
    "new-code": (button) => {
      if (!confirm("Make a new invite code? The old one stops working. People already in the household stay.")) return;
      busy(button, async () => { await api("/household/invite-code", { method: "POST" }); again(); });
    },
    "rename-household": (button) => busy(button, async () => {
      await api("/household", { method: "PUT", body: { name: $("#householdName").value } });
      again("Saved");
    }),
    leave: (button) => {
      if (!confirm(`Leave ${household.name}? Its pantry and kitchen stay there.`)) return;
      busy(button, async () => {
        const result = await api("/household/leave", { method: "POST" });
        again(result.message || "You're back in your own space");
      });
    },
    join: (button) => {
      const code = $("#joinCode").value.trim();
      if (!code) { toast("Enter their invite code", true); return; }
      if (!confirm("Join this household? You'll share its pantry, kitchen, recipes and plans. Your own space is kept for if you leave.")) return;
      busy(button, async () => {
        const result = await api("/household/join", { method: "POST", body: { code, bring_recipes: $("#bringRecipes").checked } });
        again(`Welcome to ${result.household.name}! ${result.message}`);
      });
    },
  });
}
