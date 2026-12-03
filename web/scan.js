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
    <p class="muted">Scan a product's barcode, or take a photo of your groceries.</p>
    <section class="card stack">
      <h2 style="margin:0">Scan a barcode</h2>
      ${liveBarcodes() ? `<button class="button wide" data-action="live">▦ Scan a barcode</button>`
        : info.barcode_photos ? `<label class="button wide">▦ Photo of a barcode
          <input id="barcodePhoto" type="file" accept="image/*" capture="environment" hidden></label>` : ""}
      <form id="barcodeForm" class="row" style="gap:8px;margin:0">
        <input id="barcodeNumber" type="text" inputmode="numeric" maxlength="20" autocomplete="off"
          placeholder="Or type the number under the stripes" aria-label="Barcode number" style="flex:1">
        <button class="button secondary" type="submit">Look up</button>
      </form>
      <p class="muted small" style="margin:0">Looked up in Open Food Facts, a free food database. No AI.
        Products it doesn't know are remembered once you name them.</p>
      <div id="barcodeResult"></div>
    </section>
    ${info.available ? `
      <section class="card stack">
        <h2 style="margin:0">Photo of your groceries</h2>
        <label class="button wide">📷 Take a photo
          <input id="scanCamera" type="file" accept="image/*" capture="environment" hidden></label>
        <label class="button secondary wide">Choose from your photos
          <input id="scanPick" type="file" accept="image/jpeg,image/png,image/webp" hidden></label>
        <p class="muted small" style="margin:0">Lay the items out so each one can be seen.
        Each photo uses one AI call.</p>
      </section>
      <section class="card stack">
        <h2 style="margin:0">Scan a receipt</h2>
        <a class="button secondary wide" href="#/receipt">🧾 Scan a receipt</a>
        <p class="muted small" style="margin:0">Its prices become yours, what you bought goes into
        the pantry, and it counts towards what you paid for your plan. 1 AI call.</p>
      </section>`
      : `<section class="card"><p class="error-text" style="margin:0">Scanning needs a vision AI
         key on the server (e.g. GEMINI_API_KEY in .env).</p></section>`}
    <div id="scanResult"></div>
  `);
  ["#scanCamera", "#scanPick"].forEach((id) => {
    const input = $(id, root);
    if (input) input.addEventListener("change", () => input.files[0] && scanPhoto(input.files[0]));
  });
  const photo = $("#barcodePhoto", root);
  if (photo) photo.addEventListener("change", () => photo.files[0] && barcodeFromPhoto(photo.files[0]));
  $("#barcodeForm", root).onsubmit = (event) => {
    event.preventDefault();
    lookUpBarcode($("#barcodeNumber").value);
  };
  const live = $("[data-action=live]", root);
  if (live) live.onclick = scanLive;
}

// ---------- barcodes (server: Pantry/barcodes.py, Open Food Facts) ----------

const BARCODE_FORMATS = ["ean_13", "ean_8", "upc_a", "upc_e"];

// Android's Chrome can read barcodes from the camera itself; iPhones can't (yet)
function liveBarcodes() {
  return "BarcodeDetector" in window && !!navigator.mediaDevices?.getUserMedia;
}

// the camera in a sheet until a barcode is seen
async function scanLive() {
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
  } catch (error) {
    toast("The camera isn't available here. Type the number instead.", true);
    return;
  }
  const panel = sheet(`<h2>Point at the barcode</h2>
    <video playsinline muted style="width:100%;border-radius:14px;background:#000"></video>
    <p class="muted small">Hold it steady, about a hand's length away.</p>
    <button class="button quiet wide" data-close>Cancel</button>`);
  const video = $("video", panel);
  video.srcObject = stream;
  await video.play().catch(() => {});
  const detector = new BarcodeDetector({ formats: BARCODE_FORMATS });
  let done = false;
  const stop = () => {
    done = true;
    stream.getTracks().forEach((track) => track.stop());
  };
  const close = panel.close;
  panel.close = () => { stop(); close(); };
  $("[data-close]", panel).onclick = panel.close;
  const look = async () => {
    if (done) return;
    try {
      const found = await detector.detect(video);
      if (found.length) {
        panel.close();
        lookUpBarcode(found[0].rawValue);
        return;
      }
    } catch (error) { /* not ready yet */ }
    setTimeout(look, 250);
  };
  look();
}

async function barcodeFromPhoto(file) {
  const box = $("#barcodeResult");
  box.innerHTML = `<p class="muted">Reading the barcode…</p>`;
  try {
    const picture = await shrink(file);
    const response = await fetch("/api/barcode/photo", { method: "POST", body: picture,
      headers: { "Content-Type": picture.type || "image/jpeg" } });
    const data = await response.json().catch(() => ({}));
    if (response.status === 401) { showLocked(); return; }
    if (!response.ok) throw new Error(data.detail || "That photo couldn't be read.");
    if (!data.codes.length) throw new Error("No barcode found. Get closer, in good light, or type the number.");
    lookUpBarcode(data.codes[0]);
  } catch (error) {
    box.innerHTML = `<p class="error-text">${esc(error.message)}</p>`;
  }
}

async function lookUpBarcode(text) {
  const code = String(text || "").replace(/[\s-]/g, "");
  const box = $("#barcodeResult");
  if (!box) return;
  if (!code) { box.innerHTML = `<p class="error-text">Type the number under the stripes.</p>`; return; }
  box.innerHTML = `<p class="muted">Looking it up…</p>`;
  let product;
  try {
    product = await api(`/barcode/${encodeURIComponent(code)}`);
  } catch (error) {
    // unknown here and Open Food Facts can't be reached: it can still be named by hand
    if (!/barcode/i.test(error.message)) product = { code, name: "", found: false, offline: error.message };
    else { box.innerHTML = `<p class="error-text">${esc(error.message)}</p>`; return; }
  }
  showBarcodeProduct(product);
}

function showBarcodeProduct(product) {
  const box = $("#barcodeResult");
  let count = 1;
  const about = [product.brand, product.pack_size].filter(Boolean).join(" · ");
  box.innerHTML = `<div class="barcode-product">
    ${product.found ? `<p style="margin:0"><b>${esc(product.product || titleCase(product.name))}</b></p>
      ${about ? `<p class="muted small" style="margin:2px 0 0">${esc(about)}</p>` : ""}
      <p class="muted small" style="margin:2px 0 8px">${product.source === "yours"
        ? "Your name for it" : "From Open Food Facts"} · ${esc(product.code)}</p>`
    : `<p style="margin:0 0 8px">${product.offline ? esc(product.offline)
        : `Open Food Facts doesn't know <b>${esc(product.code)}</b> yet.`}
        Type what it is and it's remembered for next time.</p>`}
    <label class="field"><span>Name in your pantry</span>
      <input id="barcodeName" type="text" maxlength="60" value="${esc(product.name)}"
        placeholder="e.g. jasmine rice"></label>
    <div class="row between">
      <span class="small">How many?</span>
      <div class="stepper"><button data-d="-1" aria-label="Fewer">−</button><output>1</output>
        <button data-d="1" aria-label="More">+</button></div>
    </div>
    <button class="button wide" data-add style="margin-top:12px">Add to pantry</button>
  </div>`;
  box.querySelectorAll(".stepper button").forEach((button) => button.onclick = () => {
    count = Math.min(99, Math.max(1, count + Number(button.dataset.d)));
    $("output", box).textContent = count;
  });
  $("[data-add]", box).onclick = (event) => busy(event.target, async () => {
    const name = $("#barcodeName").value.trim();
    if (!name) { toast("Type what it is first", true); return; }
    const result = await api("/pantry/barcode", { method: "POST",
      body: { code: product.code, name, count, suggested: product.name || "" } });
    toast(`Added ${titleCase(result.added[0])} to your pantry`);
    box.innerHTML = `<p class="small">✓ ${esc(titleCase(result.added[0]))} added. Scan the next one.</p>`;
    $("#barcodeNumber").value = "";
  });
  if (!product.found) $("#barcodeName").focus();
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
            style="width:22px;height:22px;accent-color:var(--brand)" aria-label="Add ${esc(item.name)}">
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
