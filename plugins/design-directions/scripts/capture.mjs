#!/usr/bin/env node
// Save a live page as one static, editable HTML file plus a screenshot.
//
//   node capture.mjs <url> <out-dir> --viewport 1440x900 [--wait ms] [--dark]
//   node capture.mjs <file-url> <out.png> --viewport 1440x900 --full   only a picture of the whole page
//   node capture.mjs <url> --login        opens a browser to sign in; quit it when done
//
// Writes <out-dir>/ui.html, <out-dir>/assets/*, <out-dir>/live.png and, for a page
// longer than the window, <out-dir>/full.png. The copy keeps
// only the CSS that matches something on the page, and has no scripts.
// Signing in uses a browser profile of its own, not yours. Session cookies, which
// Chrome forgets when it quits, are kept in that profile's directory. Needs Node 22+.

import { spawn } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";

const args = process.argv.slice(2);
const flag = (name, fallback) => {
  const i = args.indexOf(name);
  return i < 0 ? fallback : args.splice(i, 2)[1];
};
const bool = (name) => {
  const i = args.indexOf(name);
  return i >= 0 && args.splice(i, 1).length > 0;
};
const die = (msg) => {
  console.error("capture: " + msg);
  process.exit(1);
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const viewport = flag("--viewport", "1440x900");
const wait = Number(flag("--wait", "2500"));
const login = bool("--login");
const dark = bool("--dark");
const fullOnly = bool("--full");
const [url, out] = args;
if (!url || (!login && !out)) die("usage: capture.mjs <url> <out-dir> --viewport WxH | <url> --login");
if (!(fullOnly ? /^file:\/\// : /^https?:\/\//).test(url)) die("the address must start with http:// or https://");
const [width, height] = viewport.split("x").map(Number);
if (!width || !height) die("--viewport looks like 1440x900");
if (typeof WebSocket === "undefined") die("needs Node 22 or newer");
const scale = width < 800 ? 2 : 1;

const data = process.env.XDG_DATA_HOME || join(homedir(), ".local/share");
const profile = join(data, "oligarchy/design-directions/browser-profile");
const jar = join(profile, "session-cookies.json");
// studio.py and audit.py look the browser up and pass it in CHROME_PATH.
const chrome = [
  process.env.CHROME_PATH,
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/Applications/Chromium.app/Contents/MacOS/Chromium",
  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
  "/usr/bin/google-chrome",
  "/usr/bin/google-chrome-stable",
  "/usr/bin/chromium",
  "/usr/bin/chromium-browser",
  "/snap/bin/chromium",
  "/usr/bin/microsoft-edge",
].find((p) => p && existsSync(p));
if (!chrome) die("no Chrome, Chromium or Edge found; set CHROME_PATH");

// --- talking to the browser ---

async function connect(address) {
  const ws = new WebSocket(address);
  await new Promise((ok, no) => {
    ws.onopen = ok;
    ws.onerror = () => no(new Error("could not connect to the browser"));
  });
  let id = 0;
  const waiting = new Map();
  const events = new Map();
  ws.onmessage = (m) => {
    const msg = JSON.parse(m.data);
    events.get(msg.method)?.(msg.params);
    waiting.get(msg.id)?.(msg);
    waiting.delete(msg.id);
  };
  return {
    on: (event, fn) => events.set(event, fn),
    send: (method, params = {}) =>
      new Promise((ok, no) => {
        waiting.set(++id, (m) => (m.error ? no(new Error(`${method}: ${m.error.message}`)) : ok(m.result)));
        ws.send(JSON.stringify({ id, method, params }));
      }),
  };
}
const ask = async (port, path) => (await fetch(`http://127.0.0.1:${port}/json${path}`)).json();
const wholeBrowser = async (port) => connect((await ask(port, "/version")).webSocketDebuggerUrl);

async function saveSession(browser) {
  const { cookies } = await browser.send("Storage.getCookies");
  writeFileSync(jar, JSON.stringify(cookies.filter((c) => c.session)), { mode: 0o600 });
  chmodSync(jar, 0o600);
}
async function restoreSession(browser) {
  if (!existsSync(jar)) return;
  const cookies = JSON.parse(readFileSync(jar, "utf8")).map(({ name, value, domain, path, secure, httpOnly, sameSite, partitionKey }) => ({
    name, value, path, secure, httpOnly, sameSite, partitionKey,
    // Without a leading dot the cookie belongs to that host only, which a url expresses and a domain does not.
    ...(domain.startsWith(".") ? { domain } : { url: `http${secure ? "s" : ""}://${domain}${path}` }),
  }));
  await browser.send("Storage.setCookies", { cookies });
}

if (login) {
  mkdirSync(profile, { recursive: true });
  console.log("Sign in in the window that opens, then quit that browser.");
  // A fixed port: with port 0 Chrome tells sites that it is automated, and some refuse the sign-in.
  const port = await new Promise((ok) => {
    const s = createServer().listen(0, "127.0.0.1", () => {
      const free = s.address().port;
      s.close(() => ok(free));
    });
  });
  const p = spawn(chrome, [`--user-data-dir=${profile}`, `--remote-debugging-port=${port}`, "--no-first-run", "--new-window", url],
    { stdio: "ignore" });
  let open = true;
  p.on("exit", () => (open = false));
  let browser;
  while (open) {
    await sleep(1000);
    try {
      browser ??= await wholeBrowser(port);
      await Promise.race([saveSession(browser), sleep(3000)]);
    } catch {}
  }
  process.exit(0);
}

// --- runs in the page ---

// Returns the HTML, with a placeholder for every file it refers to.
async function serialize() {
  const files = new Map();
  const missing = new Set();
  const file = (raw, base) => {
    if (!raw || /^(data:|blob:|#)/.test(raw)) return raw;
    const [, abs, hash] = new URL(raw, base || document.baseURI).href.match(/^([^#]*)(.*)$/s);
    if (!files.has(abs)) files.set(abs, `@@file-${files.size + 1}@@`);
    return files.get(abs) + hash;
  };
  const urls = (css, base) =>
    css.replace(/url\(\s*(["']?)(.*?)\1\s*\)/g, (_, q, u) => `url("${file(u, base)}")`);

  // State and pseudo-element selectors count as used when their element is there.
  const plain = (selector) =>
    selector
      .replace(/::?(before|after|placeholder|selection|marker|backdrop|file-selector-button|-webkit-[\w-]+|-moz-[\w-]+)(?![\w-])(\([^)]*\))?/g, "")
      .replace(/:(hover|focus-visible|focus-within|focus|active|visited|disabled|checked|target|placeholder-shown)(?![\w-])/g, "");
  const used = (selector, scope) => {
    if (selector.includes(":not(:defined)")) return false; // nothing is defined in a copy without scripts
    if (/:host|::slotted|::part/.test(selector)) return true;
    try {
      return plain(selector).split(",").some((s) => !s.trim() || scope.querySelector(s));
    } catch {
      return true;
    }
  };
  // Chrome prints "border-top-width: ;" for a shorthand that uses a variable and
  // is partly overridden. Fill those in from an element the rule applies to.
  const text = (r, scope) => {
    if (!/: ;/.test(r.cssText) || r.selectorText.includes("::")) return r.cssText;
    let el = null;
    try {
      el = scope.querySelector(plain(r.selectorText));
    } catch {}
    const now = el && getComputedStyle(el);
    return r.cssText.replace(/([\w-]+): ;/g, (_, name) =>
      now && !name.startsWith("animation") ? `${name}: ${now.getPropertyValue(name)};` : "");
  };
  const rules = (list, base, scope, links) => {
    let css = "";
    for (const r of list) {
      if (r instanceof CSSStyleRule) {
        if (used(r.selectorText, scope)) css += urls(text(r, scope), base) + "\n";
      } else if (r instanceof CSSImportRule) {
        if (!r.styleSheet) continue;
        let inner;
        try {
          inner = rules(r.styleSheet.cssRules, r.styleSheet.href || base, scope, links);
        } catch {
          // Another origin. An @import in the middle of a style sheet is ignored, a link is not.
          links.push([new URL(r.href, base).href, r.media.mediaText]);
          continue;
        }
        if (r.layerName != null) inner = `@layer ${r.layerName} {\n${inner}}\n`;
        if (r.supportsText) inner = `@supports (${r.supportsText}) {\n${inner}}\n`;
        if (r.media.length) inner = `@media ${r.media.mediaText} {\n${inner}}\n`;
        css += inner;
      } else if (r.cssRules && !(r instanceof CSSKeyframesRule)) {
        const inner = rules(r.cssRules, base, scope, links);
        if (inner) css += r.cssText.slice(0, r.cssText.indexOf("{")) + "{\n" + inner + "}\n";
      } else css += urls(r.cssText, base) + "\n";
    }
    return css;
  };
  const styles = (scope) => {
    let css = "";
    const links = [];
    for (const sheet of [...scope.styleSheets, ...scope.adoptedStyleSheets]) {
      if (sheet.disabled) continue;
      const media = sheet.media?.mediaText || "";
      try {
        const body = rules(sheet.cssRules, sheet.href || document.baseURI, scope, links);
        css += media ? `@media ${media} {\n${body}}\n` : body;
      } catch {
        if (sheet.href) links.push([sheet.href, media]);
      }
    }
    const nodes = links.map(([href, media]) => {
      const l = document.createElement("link");
      l.rel = "stylesheet";
      l.href = href;
      if (media) l.media = media;
      return l;
    });
    const style = document.createElement("style");
    style.textContent = css;
    return [...nodes, style];
  };

  const sprites = new Map();
  const symbol = async (href) => {
    const [address, name] = new URL(href, document.baseURI).href.split("#");
    if (!sprites.has(address)) {
      const body = await fetch(address).then((r) => (r.ok ? r.text() : ""), () => "");
      sprites.set(address, new DOMParser().parseFromString(body || "<svg/>", "image/svg+xml"));
    }
    return sprites.get(address).getElementById(name || "");
  };

  let hidden = 0;
  let symbols = 0;
  // Makes `copy`, a clone of everything in `live`, independent of the page.
  const settle = async (live, copy) => {
    const from = [...live.querySelectorAll("*")];
    const to = [...copy.querySelectorAll("*")];
    copy
      .querySelectorAll("script,noscript,template,iframe,picture>source,link,style,base,meta[http-equiv],meta[name*=token i],meta[name*=csrf i]")
      .forEach((n) => n.remove());
    let holder;
    for (const [i, el] of from.entries()) {
      const c = to[i];
      if (el instanceof HTMLInputElement) {
        if (el.type === "password" || el.type === "hidden") c.removeAttribute("value");
        else if (el.type === "checkbox" || el.type === "radio") c.toggleAttribute("checked", el.checked);
        else if (el.type === "image") c.setAttribute("src", file(el.src));
        else if (el.type !== "file") c.setAttribute("value", el.value);
      } else if (el instanceof HTMLTextAreaElement) c.textContent = el.value;
      else if (el instanceof HTMLOptionElement) c.toggleAttribute("selected", el.selected);
      else if (el instanceof HTMLImageElement) {
        if (el.currentSrc || el.src) c.setAttribute("src", file(el.currentSrc || el.src));
        for (const a of ["srcset", "sizes", "loading"]) c.removeAttribute(a);
      } else if (el instanceof HTMLMediaElement) {
        c.removeAttribute("src");
        c.querySelectorAll("source").forEach((n) => n.remove());
        if (el.poster) c.setAttribute("poster", file(el.poster));
      } else if (el instanceof SVGImageElement) {
        c.setAttribute("href", file(el.href.baseVal));
        c.removeAttribute("xlink:href");
      } else if (el instanceof SVGUseElement && !el.href.baseVal.startsWith("#")) {
        const found = await symbol(el.href.baseVal);
        if (!found) missing.add(el.href.baseVal);
        else {
          if (!holder) {
            holder = document.createElementNS("http://www.w3.org/2000/svg", "svg");
            holder.setAttribute("style", "position:absolute;width:0;height:0");
            holder.setAttribute("aria-hidden", "true");
          }
          const s = document.importNode(found, true);
          s.id = `symbol-${++symbols}`;
          holder.append(s);
          c.setAttribute("href", "#" + s.id);
          c.removeAttribute("xlink:href");
        }
      } else if (el instanceof HTMLCanvasElement) {
        try {
          const img = document.createElement("img");
          img.src = el.toDataURL();
          img.className = el.className;
          img.style.cssText = `${el.style.cssText};width:${el.clientWidth}px;height:${el.clientHeight}px`;
          c.replaceWith(img);
        } catch {}
      }
      if (c.style?.cssText.includes("url(")) c.setAttribute("style", urls(c.getAttribute("style")));
      for (const a of [...c.attributes]) if (/^on/i.test(a.name)) c.removeAttribute(a.name);
      if (el.shadowRoot) {
        const t = document.createElement("template");
        t.setAttribute("shadowrootmode", "open");
        const inside = document.createDocumentFragment();
        for (const n of el.shadowRoot.childNodes) inside.append(n.cloneNode(true));
        await settle(el.shadowRoot, inside);
        t.content.append(inside);
        c.prepend(t);
      } else if (el.localName.includes("-") && !el.childNodes.length && el.offsetHeight) hidden++;
    }
    const place = copy.querySelector("head") || copy;
    place.append(...styles(live instanceof ShadowRoot ? live : document));
    if (holder) (copy.querySelector("body") || copy).append(holder);
  };

  const root = document.documentElement.cloneNode(true);
  await settle(document.documentElement, root);
  // A line break inside each opening tag keeps the file editable without
  // adding whitespace to the page.
  const body = root.outerHTML
    .split(/(<style>[\s\S]*?<\/style>)/)
    .map((part) => (part.startsWith("<style>") ? part : part.replace(/<([a-z][\w-]*)(?=[\s>])/gi, "<$1\n")))
    .join("");
  return {
    html: "<!doctype html>\n" + body, files: [...files], missing: [...missing], hidden,
    title: document.title, url: location.href,
  };
}

// --- one capture ---

const EXTENSIONS = {
  "image/svg+xml": ".svg", "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif",
  "image/avif": ".avif", "font/woff2": ".woff2", "font/woff": ".woff",
};
const own = !fullOnly && existsSync(profile); // the signed-in profile
const dir = own ? profile : mkdtempSync(join(tmpdir(), "capture-"));
rmSync(join(dir, "DevToolsActivePort"), { force: true });
const child = spawn(
  chrome,
  ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${dir}`, "--no-first-run",
    "--hide-scrollbars", `--window-size=${width},${height}`, "about:blank"],
  { stdio: "ignore" },
);
const gone = new Promise((r) => child.on("exit", r));
let browser;
const stop = async () => {
  if (own && browser) {
    // A killed Chrome loses the cookies it was given during this visit.
    try {
      await Promise.race([saveSession(browser), sleep(3000)]);
      browser.send("Browser.close").catch(() => {});
      await Promise.race([gone, sleep(5000)]);
    } catch {}
  }
  child.kill("SIGKILL");
  if (!own) rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
};
const timer = setTimeout(async () => {
  await stop();
  die("timed out after 60s");
}, 60000);

async function capture() {
  let port;
  for (let i = 0; i < 100 && !port; i++) {
    await sleep(100);
    try {
      port = readFileSync(join(dir, "DevToolsActivePort"), "utf8").split("\n")[0];
    } catch {}
  }
  if (!port) throw new Error("the browser did not start; is the sign-in window still open?");
  browser = await wholeBrowser(port);
  if (own) await restoreSession(browser);
  const page = await connect((await ask(port, "")).find((t) => t.type === "page").webSocketDebuggerUrl);
  const evaluate = async (expression) => {
    const r = await page.send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  const load = new Promise((r) => page.on("Page.loadEventFired", r));
  const requests = new Map(); // address -> request, which keeps its id through redirects
  const responses = new Map();
  page.on("Network.requestWillBeSent", (e) => requests.has(e.request.url) || requests.set(e.request.url, e.requestId));
  page.on("Network.responseReceived", (e) => responses.set(e.requestId, e.response));

  await page.send("Page.enable");
  await page.send("Network.enable", { maxTotalBufferSize: 300e6, maxResourceBufferSize: 50e6 });
  await page.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: scale, mobile: width < 800 });
  // Without motion, pages show their finished state instead of waiting for a scroll.
  await page.send("Emulation.setEmulatedMedia", { features: [
    { name: "prefers-reduced-motion", value: "reduce" },
    { name: "prefers-color-scheme", value: dark ? "dark" : "light" },
  ] });
  const nav = await page.send("Page.navigate", { url });
  if (nav.errorText) throw new Error(`${url}: ${nav.errorText}`);
  await Promise.race([load, sleep(20000)]);
  // Scroll through once so lazy images and reveal animations have run.
  await evaluate(`(async () => {
    for (const i of document.images) i.loading = "eager";
    for (let y = 0; y < Math.min(document.documentElement.scrollHeight, 12000); y += innerHeight / 2) {
      scrollTo(0, y); await new Promise(r => setTimeout(r, 60));
    }
    scrollTo(0, 0); await document.fonts.ready;
    await Promise.race([Promise.allSettled([...document.images].map(i => i.decode())), new Promise(r => setTimeout(r, 5000))]);
  })()`);
  await sleep(wait);

  // Chrome's pictures start again from the top after 16384 real pixels.
  const tall = Math.min(await evaluate("document.documentElement.scrollHeight"), 9000, Math.floor(16384 / scale));
  const whole = async (path) => {
    const full = await page.send("Page.captureScreenshot", {
      format: "png", captureBeyondViewport: true, clip: { x: 0, y: 0, width, height: tall, scale: 1 },
    });
    writeFileSync(path, Buffer.from(full.data, "base64"));
  };
  if (fullOnly) return whole(out);

  mkdirSync(join(out, "assets"), { recursive: true });
  const shot = await page.send("Page.captureScreenshot", { format: "png" });
  writeFileSync(join(out, "live.png"), Buffer.from(shot.data, "base64"));
  if (tall > height * 1.2) await whole(join(out, "full.png"));

  const copy = await evaluate(`(${serialize})()`);
  // What the browser already received comes first: a page may not fetch images of another origin itself.
  const download = async (src) => {
    const id = requests.get(src);
    const response = responses.get(id);
    if (response?.status >= 400) return null;
    try {
      const r = await page.send("Network.getResponseBody", { requestId: id });
      if (r.body) return { bytes: Buffer.from(r.body, r.base64Encoded ? "base64" : "utf8"), type: response?.mimeType };
    } catch {}
    const got = await evaluate(`fetch(${JSON.stringify(src)}).then(r => r.ok ? r.blob() : Promise.reject())
      .then(b => new Promise(ok => { const f = new FileReader(); f.onload = () => ok([f.result.split(",")[1] || "", b.type]); f.readAsDataURL(b); }))
      .catch(() => null)`);
    return got && { bytes: Buffer.from(got[0], "base64"), type: got[1] };
  };
  const names = new Map();
  let n = 0;
  for (const [src, placeholder] of copy.files) {
    const got = await download(src);
    if (!got) {
      copy.missing.push(src);
      names.set(placeholder, src);
      continue;
    }
    const ending = EXTENSIONS[got.type?.split(";")[0]] || (src.split("?")[0].match(/\.[a-z0-9]{2,5}$/i) || [""])[0];
    const name = `assets/${++n}${ending}`;
    names.set(placeholder, name);
    writeFileSync(join(out, name), got.bytes);
  }
  const html = copy.html.replace(/@@file-\d+@@/g, (x) => names.get(x) ?? x);
  writeFileSync(join(out, "ui.html"), html);
  console.log(`${copy.title} | ${copy.url}`);
  console.log(`${join(out, "ui.html")} (${Math.round(html.length / 1024)} KB, ${n} files)`);
  if (new URL(copy.url).pathname !== new URL(url).pathname) console.log("note: redirected; a sign-in may be needed (--login)");
  if (copy.hidden) console.log(`note: ${copy.hidden} closed web components are empty in the copy; if that matters, use a screenshot instead`);
  for (const m of copy.missing) console.log(`missing: ${m.slice(0, 150)}`);
}

let problem;
try {
  await capture();
} catch (e) {
  problem = e.message;
}
clearTimeout(timer);
await stop();
if (problem) die(problem);
process.exit(0);
