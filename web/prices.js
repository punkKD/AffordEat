"use strict";
// correcting a price from the shopping list (POST /api/prices). The user's price is
// used for that ingredient in every plan from now on, and in the open plan straight away.
// The last store and in store/online are remembered: handy while going down the list

async function priceSheet(item, onDone) {
  const info = await api(`/prices/${encodeURIComponent(item.name)}`).catch((error) => {
    toast(error.message, true);
    return null;
  });
  if (!info) return;
  const mine = info.mine;
  const last = JSON.parse(localStorage.getItem("lastStore") || "{}");
  let store = mine?.store || last.store || info.stores[0];
  let channel = mine?.channel || last.channel || "in_store";
  const stores = info.stores.includes(store) ? info.stores : [...info.stores, store];

  const panel = sheet(`
    <h2>What did ${esc(titleCase(item.name))} cost you?</h2>
    <p class="muted small">${mine ? `Your price now: ${money(mine.price)} (${esc(mine.where)}).`
      : item.shared_price ? `Your plan uses the shared price, ${money(item.estimated_price_sgd)}.`
      : `The AI estimated ${money(item.estimated_price_sgd)}.`} Your price is used in every plan from now on.</p>
    ${info.shared.length ? `<div class="shared-prices"><p class="small" style="margin:0 0 4px"><b>What others here paid</b></p>
      ${info.shared.map((s) => `<p class="small" style="margin:0">${money(s.price)} at ${esc(s.where)}
        <span class="muted">· ${s.people} people${s.high > s.low ? `, ${money(s.low)}–${money(s.high)}` : ""}${s.origin === "catalogue" ? " · shared catalogue" : ""}</span></p>`).join("")}
      <p class="muted small" style="margin:4px 0 0">${mine ? "Your own price is used instead."
        : "Plans use the cheapest of these until you enter your own."}</p></div>` : ""}
    <div class="row">
      <label class="field" style="flex:1"><span>Price</span>
        <div class="money-input"><input id="prPrice" type="number" inputmode="decimal" min="0.01" max="500" step="0.01"
          value="${mine ? mine.price : ""}" placeholder="${Number(item.estimated_price_sgd || 0).toFixed(2)}"></div></label>
      <label class="field" style="flex:1"><span>Pack size</span>
        <input id="prPack" type="text" maxlength="30" placeholder="Optional, e.g. 5 kg" value="${esc(mine?.pack_size || "")}"></label>
    </div>
    <label class="field"><span>Product</span>
      <input id="prProduct" type="text" maxlength="80" value="${esc(mine?.product || item.product || "")}"></label>
    <div class="field"><span style="font-weight:600;display:block;margin-bottom:6px">Store</span>
      <div class="chips" id="prStores">${stores.map((s) =>
        `<button class="chip" data-action="store" data-store="${esc(s)}" aria-pressed="${s === store}">${esc(s)}</button>`).join("")}
        <button class="chip add" data-action="otherStore">+ Other</button></div>
      <input id="prOther" type="text" maxlength="40" placeholder="Store name" style="margin-top:8px" hidden></div>
    <div class="segmented" style="margin-top:0">${Object.entries(info.channels).map(([key, label]) =>
      `<button data-action="channel" data-channel="${key}" aria-pressed="${key === channel}">${esc(label)}</button>`).join("")}</div>
    <label class="check"><input id="prPromo" type="checkbox" ${mine?.on_promotion ? "checked" : ""}> It was on promotion</label>
    <p class="error-text" id="prError"></p>
    <div class="actions">
      <button class="button" data-action="save">Save price</button>
      <button class="button quiet" data-action="cancel">Cancel</button>
    </div>
    ${mine ? `<button class="button quiet small" data-action="reset">Use the AI's estimate again</button>` : ""}
  `);
  setTimeout(() => $("#prPrice", panel).focus(), 50);
  const other = $("#prOther", panel);
  const press = (selector, test) => panel.querySelectorAll(selector).forEach((b) => b.setAttribute("aria-pressed", test(b)));

  bind(panel, {
    store: (button) => {
      store = button.dataset.store;
      other.hidden = true;
      press("[data-action=store]", (b) => b === button);
    },
    otherStore: () => {
      other.hidden = false;
      other.focus();
      press("[data-action=store]", () => false);
    },
    channel: (button) => {
      channel = button.dataset.channel;
      press("[data-action=channel]", (b) => b === button);
    },
    save: (button) => busy(button, async () => {
      const chosen = other.hidden ? store : other.value.trim();
      try {
        const saved = await api("/prices", { method: "POST", body: {
          ingredient: item.name, price: Number($("#prPrice", panel).value), store: chosen, channel,
          product: $("#prProduct", panel).value, pack_size: $("#prPack", panel).value,
          on_promotion: $("#prPromo", panel).checked } });
        localStorage.setItem("lastStore", JSON.stringify({ store: chosen, channel }));
        panel.close();
        toast(`Saved: ${titleCase(item.name)} at ${money(saved.mine.price)}`);
        await onDone();
      } catch (error) {
        $("#prError", panel).textContent = error.message;
      }
    }),
    reset: (button) => busy(button, async () => {
      await api(`/prices/${encodeURIComponent(item.name)}`, { method: "DELETE" });
      panel.close();
      toast(`${titleCase(item.name)} goes back to the AI's estimate from your next plan`);
      await onDone();
    }),
    cancel: () => panel.close(),
  });
}
