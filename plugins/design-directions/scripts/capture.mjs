#!/usr/bin/env node
// Save a live page as one static, editable HTML file plus a screenshot.
//
//   node capture.mjs <url> <out-dir> --viewport 1440x900 [--wait ms] [--dark]
//   node capture.mjs <file-url> <out.png> --viewport 1440x900 --full   only a picture of the whole page
//   node capture.mjs <url> --login        opens a window to sign in; close it when done
//
// Writes <out-dir>/ui.html, <out-dir>/assets/*, <out-dir>/live.png and, for a page
// longer than the window, <out-dir>/full.png. The copy keeps only the CSS that matches something on the page and has no scripts.
// Signing in uses a browser profile of its own, not yours. Needs Node 22+.

import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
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

const data = process.env.XDG_DATA_HOME || join(homedir(), ".local/share");
const profile = join(data, "oligarchy/design-directions/browser-profile");
const chrome = [
  process.env.CHROME_PATH,
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "/Applications/Chromium.app/Contents/MacOS/Chromium",
  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
  "/usr/bin/chromium-browser",
  "/usr/bin/microsoft-edge",
].find((p) => p && existsSync(p));
if (!chrome) die("no Chrome, Chromium or Edge found; set CHROME_PATH");

if (login) {
  mkdirSync(profile, { recursive: true });
  console.log("Sign in in the window that opens, then quit that browser.");
  const p = spawn(chrome, [`--user-data-dir=${profile}`, "--no-first-run", "--new-window", url], { stdio: "ignore" });
  await new Promise((r) => p.on("exit", r));
  process.exit(0);
}

// Runs in the page. Returns the HTML and the list of files it refers to.
function serialize() {
  const files = new Map();
  const file = (raw, base) => {
    if (!raw || /^(data:|blob:|#)/.test(raw)) return raw;
    const abs = new URL(raw, base || document.baseURI).href;
    if (!files.has(abs)) {
      const ext = (abs.split(/[?#]/)[0].match(/\.[a-z0-9]{2,5}$/i) || [""])[0];
      files.set(abs, `assets/${files.size + 1}${ext}`);
    }
    return files.get(abs);
  };
  const urls = (css, base) =>
    css.replace(/url\(\s*(["']?)(.*?)\1\s*\)/g, (_, q, u) => `url("${file(u, base)}")`);

  // State and pseudo-element selectors count as used when their element is there.
  const plain = (selector) =>
    selector
      .replace(/::?(before|after|placeholder|selection|marker|backdrop|file-selector-button|-webkit-[\w-]+|-moz-[\w-]+)(\([^)]*\))?/g, "")
      .replace(/:(hover|focus|focus-visible|focus-within|active|visited|disabled|checked|target)\b/g, "");
  const used = (selector) => {
    try {
      return plain(selector).split(",").some((s) => !s.trim() || document.querySelector(s));
    } catch {
      return true;
    }
  };
  // Chrome prints "border-top-width: ;" for a shorthand that uses a variable and
  // is partly overridden. Fill those in from an element the rule applies to.
  const text = (r) => {
    if (!/: ;/.test(r.cssText) || r.selectorText.includes("::")) return r.cssText;
    let el = null;
    try {
      el = document.querySelector(plain(r.selectorText));
    } catch {}
    const now = el && getComputedStyle(el);
    return r.cssText.replace(/([\w-]+): ;/g, (_, name) =>
      now && !name.startsWith("animation") ? `${name}: ${now.getPropertyValue(name)};` : "");
  };
  const rules = (list, base) => {
    let css = "";
    for (const r of list) {
      if (r instanceof CSSStyleRule) {
        if (used(r.selectorText)) css += urls(text(r), base) + "\n";
      } else if (r instanceof CSSImportRule) {
        try {
          css += rules(r.styleSheet.cssRules, r.styleSheet.href || base);
        } catch {
          css += r.cssText + "\n";
        }
      } else if (r.cssRules && !(r instanceof CSSKeyframesRule)) {
        const inner = rules(r.cssRules, base);
        if (inner) css += r.cssText.slice(0, r.cssText.indexOf("{")) + "{\n" + inner + "}\n";
      } else css += urls(r.cssText, base) + "\n";
    }
    return css;
  };

  let css = "";
  const links = [];
  for (const sheet of [...document.styleSheets, ...document.adoptedStyleSheets]) {
    if (sheet.disabled) continue;
    try {
      const body = rules(sheet.cssRules, sheet.href || document.baseURI);
      css += sheet.media?.length ? `@media ${sheet.media.mediaText} {\n${body}}\n` : body;
    } catch {
      if (sheet.href) links.push(sheet.href); // another origin: keep the link
    }
  }

  const root = document.documentElement.cloneNode(true);
  const live = [...document.documentElement.querySelectorAll("*")];
  const copy = [...root.querySelectorAll("*")];
  live.forEach((el, i) => {
    const c = copy[i];
    if (el instanceof HTMLInputElement) {
      if (el.type === "password" || el.type === "hidden") c.removeAttribute("value");
      else if (el.type === "checkbox" || el.type === "radio") c.toggleAttribute("checked", el.checked);
      else if (el.type !== "file") c.setAttribute("value", el.value);
    } else if (el instanceof HTMLTextAreaElement) c.textContent = el.value;
    else if (el instanceof HTMLOptionElement) c.toggleAttribute("selected", el.selected);
    else if (el instanceof HTMLImageElement) {
      if (el.currentSrc || el.src) c.setAttribute("src", file(el.currentSrc || el.src));
      for (const a of ["srcset", "sizes", "loading"]) c.removeAttribute(a);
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
  });
  root
    .querySelectorAll("script,noscript,template,iframe,picture>source,link,style,base,meta[http-equiv],meta[name*=token i],meta[name*=csrf i]")
    .forEach((n) => n.remove());
  root.querySelectorAll("video,audio").forEach((n) => n.removeAttribute("src"));
  const head = root.querySelector("head");
  for (const href of links) {
    const l = document.createElement("link");
    l.rel = "stylesheet";
    l.href = href;
    head.append(l);
  }
  const style = document.createElement("style");
  style.textContent = css;
  head.append(style);
  // A line break inside each opening tag keeps the file editable without
  // adding whitespace to the page.
  const body = root.outerHTML
    .split(/(<style>[\s\S]*?<\/style>)/)
    .map((part) => (part.startsWith("<style>") ? part : part.replace(/<([a-z][\w-]*)(?=[\s>])/gi, "<$1\n")))
    .join("");
  return { html: "<!doctype html>\n" + body, files: [...files], title: document.title, url: location.href };
}

const temporary = fullOnly || !existsSync(profile);
const dir = temporary ? mkdtempSync(join(tmpdir(), "capture-")) : profile;
rmSync(join(dir, "DevToolsActivePort"), { force: true });
const browser = spawn(
  chrome,
  ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${dir}`, "--no-first-run",
    "--hide-scrollbars", `--window-size=${width},${height}`, "about:blank"],
  { stdio: "ignore" },
);
const stop = () => {
  browser.kill("SIGKILL");
  if (temporary) rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const timer = setTimeout(() => {
  stop();
  die("timed out after 60s");
}, 60000);

try {
  let port;
  for (let i = 0; i < 100 && !port; i++) {
    await sleep(100);
    try {
      port = readFileSync(join(dir, "DevToolsActivePort"), "utf8").split("\n")[0];
    } catch {}
  }
  if (!port) throw new Error("the browser did not start; is the sign-in window still open?");
  const tabs = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
  const ws = new WebSocket(tabs.find((t) => t.type === "page").webSocketDebuggerUrl);
  await new Promise((ok, no) => {
    ws.onopen = ok;
    ws.onerror = () => no(new Error("could not connect to the browser"));
  });
  let id = 0;
  const waiting = new Map();
  let loaded;
  const load = new Promise((r) => (loaded = r));
  ws.onmessage = (m) => {
    const msg = JSON.parse(m.data);
    if (msg.method === "Page.loadEventFired") loaded();
    waiting.get(msg.id)?.(msg);
    waiting.delete(msg.id);
  };
  const send = (method, params = {}) =>
    new Promise((ok, no) => {
      waiting.set(++id, (m) => (m.error ? no(new Error(`${method}: ${m.error.message}`)) : ok(m.result)));
      ws.send(JSON.stringify({ id, method, params }));
    });
  const evaluate = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };

  await send("Page.enable");
  await send("Emulation.setDeviceMetricsOverride", {
    width, height, deviceScaleFactor: width < 800 ? 2 : 1, mobile: width < 800,
  });
  // Without motion, pages show their finished state instead of waiting for a scroll.
  const features = [{ name: "prefers-reduced-motion", value: "reduce" }];
  if (dark) features.push({ name: "prefers-color-scheme", value: "dark" });
  await send("Emulation.setEmulatedMedia", { features });
  const nav = await send("Page.navigate", { url });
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

  const tall = Math.min(await evaluate("document.documentElement.scrollHeight"), 9000);
  const whole = async (path) => {
    const full = await send("Page.captureScreenshot", {
      format: "png", captureBeyondViewport: true, clip: { x: 0, y: 0, width, height: tall, scale: 1 },
    });
    writeFileSync(path, Buffer.from(full.data, "base64"));
  };
  if (fullOnly) {
    await whole(out);
    clearTimeout(timer);
    stop();
    process.exit(0);
  }
  mkdirSync(join(out, "assets"), { recursive: true });
  const shot = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(join(out, "live.png"), Buffer.from(shot.data, "base64"));
  if (tall > height * 1.2) await whole(join(out, "full.png"));
  const page = await evaluate(`(${serialize})()`);
  writeFileSync(join(out, "ui.html"), page.html);
  const missing = [];
  for (const [src, name] of page.files) {
    // Fetched in the page, so images behind the sign-in work too.
    const b64 = await evaluate(`fetch(${JSON.stringify(src)}).then(r => r.ok ? r.blob() : Promise.reject())
      .then(b => new Promise(ok => { const f = new FileReader(); f.onload = () => ok(f.result.split(",")[1] || ""); f.readAsDataURL(b); }))
      .catch(() => null)`);
    if (b64 === null) missing.push(src);
    else writeFileSync(join(out, name), Buffer.from(b64, "base64"));
  }
  console.log(`${page.title} | ${page.url}`);
  console.log(`${join(out, "ui.html")} (${Math.round(page.html.length / 1024)} KB, ${page.files.length - missing.length} files)`);
  if (new URL(page.url).pathname !== new URL(url).pathname) console.log("note: redirected; a sign-in may be needed (--login)");
  for (const m of missing) console.log(`missing: ${m.slice(0, 150)}`);
} catch (e) {
  clearTimeout(timer);
  stop();
  die(e.message);
}
clearTimeout(timer);
stop();
process.exit(0);
