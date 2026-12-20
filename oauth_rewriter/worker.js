// The integration explicitly marks HA sign-ins. HA verifies its own signed
// state and exchanges the one-time code with the original PKCE verifier.
const MY_CALLBACK = "https://my.home-assistant.io/redirect/oauth";
const NATIVE = /^somtoday:\/\/nl\.topicus\.somtoday\.leerling(?::443)?\/oauth\/callback\?([^#]+)$/i;
const HA_STATE = /^ha-somtoday-v1\.([A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)$/;
const filter = {
  urls: ["https://inloggen.somtoday.nl/*", "https://leerling.somtoday.nl/*"],
  types: ["main_frame"],
};

function destination(location) {
  const match = typeof location === "string" && NATIVE.exec(location.trim());
  if (!match) return null;
  const query = new URLSearchParams(match[1]);
  const states = query.getAll("state");
  const signed = states.length === 1 && HA_STATE.exec(states[0]);
  if (!signed) return null;
  const codes = query.getAll("code");
  const errors = query.getAll("error");
  if (codes.length + errors.length !== 1 || !(codes[0] || errors[0])) return null;
  const target = new URL(MY_CALLBACK);
  target.searchParams.set("state", signed[1]);
  if (codes.length) target.searchParams.set("code", codes[0]);
  else target.searchParams.set("error", "access_denied");
  return target.href;
}

// Some Chromium builds expose a non-HTTP Location only in response headers.
// Deduplicate by request ID alone. Never save callback URLs or login details.
const handled = new Set();
function route(details, location) {
  const { tabId, requestId, frameId } = details;
  if (frameId !== 0 || tabId < 0 || handled.has(requestId)) return;
  const url = destination(location);
  if (!url) return;
  handled.add(requestId);
  setTimeout(() => handled.delete(requestId), 15000);
  // Only navigate the actual login tab, even if the user has switched tabs.
  chrome.tabs.update(tabId, { url }).catch(() => handled.delete(requestId));
}

chrome.webRequest.onBeforeRedirect.addListener(
  details => route(details, details.redirectUrl), filter
);
chrome.webRequest.onHeadersReceived.addListener(details => {
  if (![301, 302, 303, 307, 308].includes(details.statusCode)) return;
  const locations = (details.responseHeaders || []).filter(
    header => header.name.toLowerCase() === "location"
  );
  if (locations.length === 1) route(details, locations[0].value);
}, filter, ["responseHeaders"]);

// A local readiness check for the optional help panel. No tab or login data.
chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (sender.id === chrome.runtime.id && message?.type === "somtoday-ready") {
    respond(true);
  }
});
