const el = id => document.getElementById(id);
async function check() {
  let ok = false;
  try {
    const origins = chrome.runtime.getManifest().host_permissions;
    ok = await chrome.permissions.contains({ origins }) &&
      (await chrome.runtime.sendMessage({ type: "somtoday-ready" })) === true;
  } catch {
    // A disabled or restarting worker cannot confirm readiness.
  }
  el("ready").hidden = !ok;
  el("retry").hidden = ok;
  el("status").textContent = ok ? "De inloghulp staat aan" : "Controleer je extensie";
  el("message").textContent = ok
    ? "Je hoeft hier niets te doen. Inloggen begint in Home Assistant. Al verbonden? Dan ben je klaar."
    : "Gebruik een gewoon browservenster. Geef deze extensie bij Extensies beheren toegang tot inloggen.somtoday.nl en leerling.somtoday.nl. Controleer daarna opnieuw.";
}
el("retry").addEventListener("click", check);
check();
