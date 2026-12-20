import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const read = file => readFileSync(new URL("../oauth_rewriter/" + file, import.meta.url), "utf8");
const manifest = JSON.parse(read("manifest.json"));
const native = "somtoday://nl.topicus.somtoday.leerling/oauth/callback";
const state = "ha-somtoday-v1.header.payload.signature";
const callback = native + "?code=a%2Bb%26c%3D&state=" + state;
const details = { tabId: 23, frameId: 0, requestId: "a" };

function worker() {
  const updates = [];
  const listeners = {};
  const register = key => ({ addListener(handler, filter) {
    assert.equal(JSON.stringify(filter.types), '["main_frame"]');
    assert.equal(JSON.stringify(filter.urls), JSON.stringify(manifest.host_permissions));
    listeners[key] = handler;
  }});
  vm.runInNewContext(read(manifest.background.service_worker), {
    URL, URLSearchParams, setTimeout() {},
    chrome: {
      runtime: { id: "local", onMessage: { addListener(fn) { listeners.message = fn; } } },
      tabs: { update: async (id, opts) => updates.push([id, opts.url]) },
      webRequest: {
        onBeforeRedirect: register("redirect"), onHeadersReceived: register("headers"),
      },
    },
  });
  return { ...listeners, updates };
}

test("no scripting, storage, HA or general tab permissions", () => {
  assert.deepEqual(manifest.permissions, ["webRequest"]);
  assert.deepEqual(manifest.host_permissions, [
    "https://inloggen.somtoday.nl/*", "https://leerling.somtoday.nl/*",
  ]);
  assert.equal(manifest.content_scripts, undefined);
});

test("only the original tab redirects once, even with both browser events", () => {
  const w = worker();
  w.headers({ ...details, statusCode: 302, responseHeaders: [
    { name: "Location", value: callback.replace("/oauth/", ":443/oauth/") + "&extra=ignore" },
  ] });
  w.redirect({ ...details, redirectUrl: callback });
  assert.deepEqual(w.updates, [[23,
    "https://my.home-assistant.io/redirect/oauth?state=header.payload.signature&code=a%2Bb%26c%3D",
  ]]);
});

test("onBeforeRedirect alone handles parallel logins and denial", () => {
  const w = worker();
  w.redirect({ ...details, redirectUrl: callback });
  w.redirect({ ...details, tabId: 44, requestId: "b",
    redirectUrl: native + "?state=" + state + "&error=denied&error_description=private" });
  assert.deepEqual(w.updates.map(([id]) => id), [23, 44]);
  assert.equal(w.updates[1][1],
    "https://my.home-assistant.io/redirect/oauth?state=header.payload.signature&error=access_denied");
});

test("normal app, manual flow, ambiguous and unrelated redirects are ignored", () => {
  const w = worker();
  for (const redirectUrl of [
    callback.replace(state, "manual"), callback.replace(state, "header.payload.signature"),
    callback.replace("leerling/", "leerling.evil/"), callback.replace("somtoday:", "https:"),
    callback + "#fragment", callback + "&state=other", callback + "&code=other",
    callback + "&error=denied", native + "?state=" + state, "somtoday:", null,
  ]) w.redirect({ ...details, redirectUrl });
  w.redirect({ ...details, frameId: 2, redirectUrl: callback });
  w.redirect({ ...details, tabId: -1, redirectUrl: callback });
  w.headers({ ...details, statusCode: 200, responseHeaders: [{ name: "location", value: callback }] });
  assert.deepEqual(w.updates, []);
});

test("ready signal only answers the extension's own panel", () => {
  const w = worker();
  const answers = [];
  const reply = answer => answers.push(answer);
  w.message({type: "somtoday-ready"}, {id: "other"}, reply);
  w.message({type: "unknown"}, {id: "local"}, reply);
  assert.deepEqual(answers, []);
  w.message({type: "somtoday-ready"}, {id: "local"}, reply);
  assert.deepEqual(answers, [true]);
  assert.deepEqual(w.updates, []);
});

test("help panel checks both permissions and the live worker", async () => {
  for (const [granted, running] of [[false, true], [true, false], [true, true]]) {
    const ids = [...read(manifest.action.default_popup).matchAll(/id="(\w+)"/g)];
    const ui = Object.fromEntries(ids.map(([, id]) => [id, {addEventListener() {}}]));
    await vm.runInNewContext(read("help.js"), {
      document: {getElementById: id => ui[id]},
      chrome: {
        permissions: {contains: async ({origins}) => granted && origins === manifest.host_permissions},
        runtime: {getManifest: () => manifest, sendMessage: async () => running},
      },
    });
    assert.equal(ui.ready.hidden, !(granted && running));
    assert.equal(ui.retry.hidden, granted && running);
  }
});
