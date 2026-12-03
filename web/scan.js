"use strict";
// Scan Items (#/scan): take or choose a photo, the vision AI names what's in it (one AI
// call), then tick what goes into the pantry. Big photos are shrunk on the phone first,
// so the upload is quick even away from home

const SCAN_MESSAGES = ["Looking at your photo…", "Spotting the ingredients…",
  "Reading labels and expiry dates…", "Almost there…"];
const SCAN_SIDE = 1600;          // the server shrinks to this anyway (IngredientImageScanner)

async function showScan() {
  const info = await api("/scan");
  const root = view(`
    <a class="button quiet back" href="#/pantry">‹ Pantry</a>
    <h1>Scan items</h1>
    <p class="muted">Take a photo of your groceries. AffordEat names what it sees, and you
    choose what goes into your pantry.</p>
    ${info.available ? `
      <section class="card stack">
        <label class="button wide">📷 Take a photo
          <input id="scanCamera" type="file" accept="image/*" capture="environment" hidden></label>
        <label class="button secondary wide">Choose from your photos
          <input id="scanPick" type="file" accept="image/jpeg,image/png,image/webp" hidden></label>
        <p class="muted small" style="margin:0">Lay the items out so each one can be seen.
        Each photo uses one AI call.</p>
      </section>`
      : `<section class="card"><p class="error-text" style="margin:0">Scanning needs a vision AI
         key on the server (e.g. GEMINI_API_KEY in .env).</p></section>`}
    <div id="scanResult"></div>
  `);
  root.querySelectorAll("input[type=file]").forEach((input) =>
    input.addEventListener("change", () => input.files[0] && scanPhoto(input.files[0])));
}

// a JPEG no bigger than SCAN_SIDE, turned the right way up; the original if that fails
async function shrink(file) {
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, SCAN_SIDE / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.9));
    return blob || file;
  } catch (error) {
    return file;
  }
}

async function scanPhoto(file) {
  const box = $("#scanResult");
  box.innerHTML = `<section class="loading" style="padding:30px 10px">
    <div class="pan" aria-hidden="true">🔍</div><h2 id="scanMessage">${SCAN_MESSAGES[0]}</h2></section>`;
  document.querySelectorAll("#view label.button").forEach((b) => b.setAttribute("disabled", ""));
  box.scrollIntoView({ behavior: "smooth" });
  let index = 0;
  later(() => {
    index = Math.min(index + 1, SCAN_MESSAGES.length - 1);
    const message = $("#scanMessage");
    if (message) message.textContent = SCAN_MESSAGES[index];
  }, 3000, true);

  let found;
  try {
    const photo = await shrink(file);
    const response = await fetch("/api/scan", { method: "POST", body: photo,
      headers: { "Content-Type": photo.type || "image/jpeg" } });
    found = await response.json().catch(() => ({}));
    if (response.status === 401) { showLocked(); return; }
    if (!response.ok) throw new Error(found.detail || `Scan failed (${response.status}).`);
  } catch (error) {
    stopTimers();
    box.innerHTML = `<section class="card"><p class="error-text">${esc(error.message)}</p>
      <p class="muted small" style="margin:0">Try another photo.</p></section>`;
    document.querySelectorAll("#view label.button").forEach((b) => b.removeAttribute("disabled"));
    return;
  }
  stopTimers();
  document.querySelectorAll("#view label.button").forEach((b) => b.removeAttribute("disabled"));
  showScanResult(found);
}

function showScanResult(found) {
  const box = $("#scanResult");
  if (!found.items.length) {
    box.innerHTML = `<section class="card"><h2>No food found</h2>
      <p class="muted" style="margin:0">Try again with the items spread out and in good light.</p></section>`;
    return;
  }
  const items = found.items.map((item) => ({ ...item, keep: true, quantity: item.count }));
  const draw = () => {
    const kept = items.filter((item) => item.keep && item.name.trim());
    box.innerHTML = `
      ${found.picture ? `<img src="${found.picture}" alt="Your photo with a numbered box round each item"
        style="width:100%;border-radius:14px;margin-bottom:12px">` : ""}
      <section class="card">
        <h2>Found ${plural(items.length, "item")}</h2>
        <p class="muted small">Untick anything that's wrong. You can fix a name by typing.</p>
        ${items.map((item, i) => `<div class="list-row" style="align-items:center">
          <input type="checkbox" data-action="keep" data-i="${i}" ${item.keep ? "checked" : ""}
            style="width:22px;height:22px;accent-color:var(--green)" aria-label="Add ${esc(item.name)}">
          <span class="swatch" style="background:${esc(item.colour)}">${item.number}</span>
          <input type="text" data-i="${i}" class="scan-name" value="${esc(item.name)}" maxlength="60"
            style="flex:1;min-height:40px" aria-label="Name of item ${item.number}">
          <div class="stepper small-stepper"><button data-action="qty" data-i="${i}" data-d="-1" aria-label="Fewer">−</button>
            <output>${amount(item.quantity)}</output>
            <button data-action="qty" data-i="${i}" data-d="1" aria-label="More">+</button></div>
        </div>
        ${item.boxed ? "" : `<p class="muted small" style="margin:-4px 0 6px 34px">Not boxed on the photo</p>`}`).join("")}
        <button class="button wide" data-action="add" style="margin-top:12px" ${kept.length ? "" : "disabled"}>
          Add ${plural(kept.length, "item")} to pantry</button>
      </section>`;
    box.querySelectorAll(".scan-name").forEach((input) => input.addEventListener("input", () => {
      items[Number(input.dataset.i)].name = input.value;
    }));
  };
  draw();
  box.onclick = (event) => {
    const target = event.target.closest("[data-action]");
    if (!target) return;
    const item = items[Number(target.dataset.i)];
    if (target.dataset.action === "keep") {
      item.keep = target.checked;
      draw();
    } else if (target.dataset.action === "qty") {
      item.quantity = Math.max(1, item.quantity + Number(target.dataset.d));
      draw();
    } else if (target.dataset.action === "add") {
      busy(target, async () => {
        const chosen = items.filter((i) => i.keep && i.name.trim())
          .map((i) => ({ name: i.name.trim(), quantity: i.quantity }));
        const result = await api("/pantry/scanned", { method: "POST", body: { items: chosen } });
        toast(`Added ${result.added.map(titleCase).join(", ")} to your pantry`);
        location.hash = "#/pantry";
      });
    }
  };
}
