"use strict";
// Scan a receipt (#/receipt, or #/receipt/plan from the shopping list): photos of one
// receipt -> 1 AI call reads it (server: Prices/receipts.py) -> the user checks each
// line, then the ticked ones become their prices, go into the pantry and count towards
// what they paid for the current plan. The photos aren't kept

const RECEIPT_MESSAGES = ["Reading your receipt…", "Finding each item and price…",
  "Matching them to your shopping list…", "Almost there…"];
const RECEIPT_SIZE = [1400, 2800];    // each photo at most (Prices/receipts.PHOTO_SIZE)
const RECEIPT_LIMIT = 3000;

async function showReceipt(from) {
  const info = await api("/receipt");
  const back = from === "plan" ? ["#/plan", "Plan"] : ["#/scan", "Scan items"];
  const root = view(`
    <a class="button quiet back" href="${back[0]}">‹ ${back[1]}</a>
    <h1>Scan a receipt</h1>
    <p class="muted">Its prices become your prices, what you bought goes into the pantry,
      and it counts towards what you paid for your current plan. You check it all first.</p>
    ${info.available ? `<section class="card stack">
        <label class="button wide">📷 Take a photo
          <input id="receiptCamera" type="file" accept="image/*" capture="environment" hidden></label>
        <label class="button secondary wide">Choose photos
          <input id="receiptPick" type="file" accept="image/jpeg,image/png,image/webp" multiple hidden></label>
        <p class="muted small" style="margin:0">Flat, in good light, with the whole receipt in view.
          A long receipt can be up to ${info.max_photos} photos, top to bottom.
          <b>1 AI call</b> per receipt; the photos aren't kept.</p>
      </section>`
      : `<section class="card"><p class="error-text" style="margin:0">Reading receipts needs a vision
         AI key on the server (e.g. GEMINI_API_KEY in .env).</p></section>`}
    <div id="receiptResult"></div>`);
  ["#receiptCamera", "#receiptPick"].forEach((id) => {
    const input = $(id, root);
    if (input) input.addEventListener("change", () => {
      const files = [...input.files].slice(0, info.max_photos);
      if (input.files.length > info.max_photos) toast(`Only the first ${info.max_photos} photos are read`, true);
      if (files.length) readReceipt(files, info.stores, back[0]);
    });
  });
}

async function readReceipt(files, stores, back) {
  const box = $("#receiptResult");
  box.innerHTML = `<section class="loading" style="padding:30px 10px">
    <div class="pan" aria-hidden="true">🧾</div><h2 id="receiptMessage">${RECEIPT_MESSAGES[0]}</h2></section>`;
  const buttons = document.querySelectorAll("#view label.button");
  buttons.forEach((b) => b.setAttribute("disabled", ""));
  box.scrollIntoView({ behavior: "smooth" });
  let index = 0;
  later(() => {
    index = Math.min(index + 1, RECEIPT_MESSAGES.length - 1);
    const message = $("#receiptMessage");
    if (message) message.textContent = RECEIPT_MESSAGES[index];
  }, 3500, true);
  let found;
  try {
    const picture = await combineShots(files, RECEIPT_SIZE, RECEIPT_LIMIT);
    const response = await fetch("/api/receipt/read", { method: "POST", body: picture,
      headers: { "Content-Type": "image/jpeg" } });
    found = await response.json().catch(() => ({}));
    if (response.status === 401) { showLocked(); return; }
    if (!response.ok) throw new Error(found.detail || `The receipt couldn't be read (${response.status}).`);
  } catch (error) {
    stopTimers();
    buttons.forEach((b) => b.removeAttribute("disabled"));
    box.innerHTML = `<section class="card"><p class="error-text">${esc(error.message)}</p>
      <p class="muted small" style="margin:0">Try another photo.</p></section>`;
    return;
  }
  stopTimers();
  buttons.forEach((b) => b.removeAttribute("disabled"));
  showReceiptReview(found, back);
}

function showReceiptReview(found, back) {
  const box = $("#receiptResult");
  const plan = found.plan;
  const lines = found.lines.map((line) => ({ ...line }));
  const choice = { store: found.store, total: found.total ?? "",
    forPlan: !!(plan && plan.saved), mode: "add" };
  const listOptions = (line) => plan ? `<select data-i="${line.i}" data-field="item"
      aria-label="Shopping-list item for ${esc(line.text)}">
      <option value="">Not on your list</option>
      ${plan.items.map((name) => `<option value="${esc(name)}" ${name === line.item ? "selected" : ""}>
        ${esc(titleCase(name))}${plan.bought.includes(name) ? " ✓" : ""}</option>`).join("")}</select>` : "";

  const draw = () => {
    const used = lines.filter((line) => line.use_price || line.pantry);
    const onList = lines.filter((line) => line.item).length;
    box.innerHTML = `
      <section class="card stack">
        <h2 style="margin:0">Your receipt</h2>
        <label class="field"><span>Shop</span>
          <input id="receiptStore" type="text" list="receiptStores" maxlength="40" value="${esc(choice.store)}"
            placeholder="e.g. FairPrice"></label>
        <datalist id="receiptStores">${found.stores.map((s) => `<option value="${esc(s)}">`).join("")}</datalist>
        <label class="field"><span>Total paid</span>
          <div class="money-input"><input id="receiptTotal" type="number" inputmode="decimal" min="0"
            step="0.01" value="${choice.total}"></div></label>
        ${found.total != null && Math.abs(found.total - found.lines_total) > 0.05
          ? `<p class="muted small" style="margin:0">The lines add up to ${money(found.lines_total)}:
            some may have been missed, or there was a discount on the whole bill.</p>` : ""}
        ${plan && plan.saved ? `<label class="check"><input type="checkbox" id="receiptForPlan"
            ${choice.forPlan ? "checked" : ""}> Count it towards what you paid for your current plan</label>
          ${choice.forPlan && plan.receipt_total != null ? `<select id="receiptMode" aria-label="With what you entered before">
            <option value="add" ${choice.mode === "add" ? "selected" : ""}>Add to the ${money(plan.receipt_total)} entered before</option>
            <option value="replace" ${choice.mode === "replace" ? "selected" : ""}>Replace the ${money(plan.receipt_total)} entered before</option>
          </select>
          <p class="muted small" style="margin:0">Add for another receipt; replace if you scanned this one before.</p>` : ""}` : `<p class="muted small" style="margin:0">${plan
            ? "Save your plan to count this towards what you paid."
            : "No current plan: prices and pantry only."}</p>`}
      </section>
      <section class="card">
        <h2 style="margin:0 0 4px">${plural(lines.length, "line")}${plan ? ` · ${onList} on your list` : ""}</h2>
        <p class="muted small" style="margin:0 0 8px">Fix a name by typing; untick what you don't want used.</p>
        ${lines.map((line) => `<div class="receipt-line ${line.use_price || line.pantry ? "" : "off"}">
          <div class="row between" style="gap:8px"><span class="small"><b>${esc(line.text)}</b>${line.quantity > 1
            ? `<br><span class="muted">${line.quantity} × ${money(line.unit_price)}</span>` : ""}</span>
            <b>${money(line.price)}</b></div>
          <div class="row" style="gap:8px;margin-top:6px">
            <input type="text" data-i="${line.i}" data-field="name" value="${esc(line.name)}" maxlength="40"
              placeholder="Not food" aria-label="Food name for ${esc(line.text)}" style="flex:1;min-height:40px">
            ${listOptions(line)}
          </div>
          <div class="row" style="gap:6px;margin-top:6px">
            <button class="chip" data-action="toggle" data-field="use_price" data-i="${line.i}"
              aria-pressed="${line.use_price}">Use this price</button>
            <button class="chip" data-action="toggle" data-field="pantry" data-i="${line.i}"
              aria-pressed="${line.pantry}">${line.item && !plan.bought.includes(line.item)
                ? "Tick as bought" : "Add to pantry"}</button>
          </div></div>`).join("")}
        <p class="error-text" id="receiptError"></p>
        <button class="button wide" data-action="use" ${used.length || choice.forPlan ? "" : "disabled"}>
          Use this receipt</button>
      </section>`;
  };
  lines.forEach((line, i) => { line.i = i; });
  draw();

  box.oninput = (event) => {
    const target = event.target;
    if (target.id === "receiptStore") choice.store = target.value;
    else if (target.id === "receiptTotal") choice.total = target.value;
    else if (target.dataset.field === "name") lines[Number(target.dataset.i)].name = target.value;
  };
  box.onchange = (event) => {
    const target = event.target;
    if (target.id === "receiptForPlan") { choice.forPlan = target.checked; draw(); }
    else if (target.id === "receiptMode") choice.mode = target.value;
    else if (target.dataset.field === "item") {
      lines[Number(target.dataset.i)].item = target.value || null;
      draw();
    }
  };
  box.onclick = (event) => {
    const target = event.target.closest("[data-action]");
    if (!target) return;
    if (target.dataset.action === "toggle") {
      const line = lines[Number(target.dataset.i)];
      line[target.dataset.field] = !line[target.dataset.field];
      draw();
    } else if (target.dataset.action === "use") {
      busy(target, async () => {
        const total = choice.total === "" ? null : Number(choice.total);
        try {
          const result = await api("/receipt/apply", { method: "POST", body: {
            store: choice.store.trim(), total, for_plan: choice.forPlan, mode: choice.mode,
            lines: lines.map(({ text, name, quantity, price, item, use_price, pantry }) =>
              ({ text, name: name.trim(), quantity, price, item: item || null, use_price, pantry })) } });
          const done = [result.prices.length && plural(result.prices.length, "price") + " saved",
            result.pantry.length && plural(result.pantry.length, "item") + " in the pantry",
            result.counted && "counted towards your plan"].filter(Boolean);
          toast(done.length ? done.join(" · ") : "Nothing was ticked");
          if (result.counted || result.ticked.length) {
            state.planTab = "shop";                // see what was ticked and paid
            location.hash = "#/plan";
          } else location.hash = back;
        } catch (error) {
          $("#receiptError").textContent = error.message;
        }
      });
    }
  };
}
