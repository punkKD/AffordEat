"use strict";
// Lets AffordEat be installed as an app and open without a connection. Only the screens
// (HTML, CSS, JS, icons) are kept; everything under /api and /login always goes to the
// server, so plans, prices and the pantry are never out of date. The screens are fetched
// fresh when the server answers within a few seconds, and taken from the cache when it
// doesn't (a phone away from Wi-Fi with Tailscale off can wait a long time otherwise).

const CACHE = "affordeat-screens";
const WAIT_MS = 3000;
const SCREENS = ["/", "/app.css", "/app.js", "/profile.js", "/prices.js", "/scan.js", "/receipt.js",
  "/history.js", "/recipe_editor.js", "/household.js", "/welcome.js", "/install.js", "/manifest.webmanifest",
  "/icons/icon-192.png", "/icons/icon-rounded.svg"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SCREENS)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== location.origin
      || url.pathname.startsWith("/api/") || url.pathname === "/login") return;
  const key = url.pathname === "/index.html" ? "/" : url.pathname;
  const fresh = fetch(event.request).then((response) => {
    if (response.ok) {
      const copy = response.clone();
      caches.open(CACHE).then((cache) => cache.put(key, copy));
    }
    return response;
  });
  const cached = () => caches.match(key);
  const slow = new Promise((resolve) => { setTimeout(resolve, WAIT_MS); }).then(cached);
  event.respondWith(
    Promise.race([fresh, slow.then((hit) => hit || fresh)])
      .catch(() => cached().then((hit) => hit || Response.error())),
  );
});
