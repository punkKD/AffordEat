"use strict";
// Installing AffordEat as an app (a home-screen icon that opens full screen).
// Android Chrome offers it itself (the "Install" button below); an iPhone needs
// Share > Add to Home Screen in Safari. Either way the page must be opened over https
// (the Tailscale link the server prints), or the phone treats it as a plain website.

let installPrompt = null;              // Android's install offer, kept until tapped
const INSTALL_HIDDEN = "installHidden";

const isInstalled = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
const isIPhone = () => /iPhone|iPad|iPod/.test(navigator.userAgent)
  || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("/sw.js").catch(() => { /* still works as a website */ });
}

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
  const slot = $("#installSlot");
  if (slot) drawInstallCard(slot);
});

window.addEventListener("appinstalled", () => {
  installPrompt = null;
  const slot = $("#installSlot");
  if (slot) slot.innerHTML = "";
  toast("AffordEat is on your home screen");
});

// fills the Home screen's <div id="installSlot"> with what this phone needs, if anything
function drawInstallCard(slot) {
  let body = "";
  if (isInstalled() || localStorage.getItem(INSTALL_HIDDEN)) {
    body = "";
  } else if (installPrompt) {
    body = `<p class="muted small">Put AffordEat on your home screen. It opens full screen, like any other app.</p>
      <div class="actions"><button class="button secondary small" data-install="hide">Not now</button>
      <button class="button small" data-install="install">Install</button></div>`;
  } else if (!window.isSecureContext) {
    body = `<p class="muted small">To install AffordEat as an app, open it with the <b>https://</b> link
      shown when the server starts (the Tailscale one). This Wi-Fi link works as a website only.</p>
      <div class="actions"><button class="button secondary small" data-install="hide">Got it</button></div>`;
  } else if (isIPhone()) {
    body = `<p class="muted small">In Safari, tap <b>Share</b> <span aria-hidden="true">⎙</span>, then
      <b>Add to Home Screen</b>. It then opens full screen, like any other app.</p>
      <div class="actions"><button class="button secondary small" data-install="hide">Got it</button></div>`;
  }
  slot.innerHTML = body ? `<section class="card"><h3>Install AffordEat</h3>${body}</section>` : "";
  slot.onclick = async (event) => {
    const button = event.target.closest("[data-install]");
    if (!button) return;
    if (button.dataset.install === "install" && installPrompt) {
      installPrompt.prompt();
      const choice = await installPrompt.userChoice.catch(() => null);
      installPrompt = null;
      if (choice && choice.outcome === "accepted") return;
    } else {
      localStorage.setItem(INSTALL_HIDDEN, "1");
    }
    slot.innerHTML = "";
  };
}
