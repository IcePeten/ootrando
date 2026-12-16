(() => {
  const LANGS = { "fr": "Français", "es": "Español", "de": "Deutsch", "it": "Italiano", "pt": "Português", "nl": "Nederlands",
    "ru": "Русский", "pl": "Polski", "ja": "日本語", "ko": "한국어", "zh-hans": "简体中文", "zh-hant": "繁體中文" };
  const AVAILABLE = window.OOT_LANGS || Object.keys(LANGS);
  const STORE = "oot-lang";
  const D = window.OOT_I18N || null;
  const lang = D ? D.lang : "en";
  const table = (D && D.ui) || {};
  const norm = s => s.replace(/\s+/g, " ").trim();
  const fill = (s, args) => s.replace(/\{(\d+)\}/g, (m, i) => (i < args.length ? args[i] : m));
  // Pages other than the main one (the Save Fixer) keep their own page when the language changes.
  const here = location.pathname.split("/").pop();
  const page = here && !/^index(\.[\w-]+)?\.html$/.test(here) ? here : "";
  const urlFor = code => (code === "en" ? "/" : `/${code}/`) + page + location.hash;

  function detect() {
    for (const raw of navigator.languages || [navigator.language || ""]) {
      const l = String(raw).toLowerCase();
      if (l.startsWith("en")) return "en";
      if (l.startsWith("zh")) return /hant|tw|hk|mo/.test(l) ? "zh-hant" : "zh-hans";
      const base = l.split("-")[0];
      if (AVAILABLE.includes(base)) return base;
    }
    return "en";
  }

  let saved = null;
  try { saved = localStorage.getItem(STORE); } catch {}
  if (lang === "en" && !saved && /^https?:$/.test(location.protocol) && location.pathname === "/") {
    const want = detect();
    if (want !== "en" && AVAILABLE.includes(want)) {
      location.replace(urlFor(want));
      return;
    }
  }

  const patterns = Object.keys(table).filter(k => /\{\d+\}/.test(k)).map(k => {
    const order = [];
    const body = k.split(/(\{\d+\})/).map(part => {
      const m = /^\{(\d+)\}$/.exec(part);
      if (m) { order.push(+m[1]); return "([\\s\\S]+?)"; }
      return part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    }).join("");
    const letters = k.replace(/\{\d+\}/g, "").replace(/[^\p{L}]/gu, "").length;
    return { re: new RegExp(`^${body}$`), order, out: table[k], loose: letters >= 8, len: k.length };
  }).sort((a, b) => b.len - a.len);

  const cache = new Map();
  const produced = new Set();
  function lookup(text) {
    if (!D || !text) return null;
    if (cache.has(text)) return cache.get(text);
    let out = Object.prototype.hasOwnProperty.call(table, text) ? table[text] : null;
    if (out === null) {
      for (const p of patterns) {
        const m = p.re.exec(text);
        if (!m) continue;
        const caps = m.slice(1);
        if (!p.loose && !caps.every(c => /^[\d.,%\s:/-]+$/.test(c))) continue;
        const args = [];
        p.order.forEach((n, i) => { args[n] = lookup(norm(caps[i])) ?? caps[i]; });
        out = fill(p.out, args);
        break;
      }
    }
    cache.set(text, out);
    if (out !== null) produced.add(out);
    return out;
  }

  window.T = (key, ...args) => {
    if (!args.length) return lookup(norm(key)) ?? key;
    const out = D && Object.prototype.hasOwnProperty.call(table, key) ? table[key] : key;
    return fill(out, args.map(a => (typeof a === "string" ? lookup(norm(a)) ?? a : a)));
  };

  const SKIP = new Set(["SCRIPT", "STYLE", "CODE", "PRE", "KBD", "SAMP", "TEXTAREA", "NOSCRIPT", "svg"]);
  const ATTRS = ["placeholder", "title", "aria-label", "alt"];
  const blocked = el => SKIP.has(el.tagName) || el.getAttribute("translate") === "no";
  function inBlocked(el) {
    for (; el; el = el.parentElement) if (blocked(el)) return true;
    return false;
  }

  function doText(node) {
    const v = node.nodeValue;
    if (!v || !/\p{L}/u.test(v) || produced.has(v.trim())) return;
    const core = norm(v);
    const tr = lookup(core);
    if (tr === null || tr === core) return;
    const lead = v.match(/^\s*/)[0], trail = v.match(/\s*$/)[0];
    node.nodeValue = lead + tr + trail;
  }

  function doAttrs(el) {
    for (const a of ATTRS) {
      const v = el.getAttribute(a);
      if (!v || produced.has(v)) continue;
      const tr = lookup(norm(v));
      if (tr !== null && tr !== v) el.setAttribute(a, tr);
    }
  }

  function walk(root) {
    if (root.nodeType === 3) {
      if (!inBlocked(root.parentElement)) doText(root);
      return;
    }
    if (root.nodeType !== 1 || inBlocked(root)) return;
    doAttrs(root);
    const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
      acceptNode: n => (n.nodeType === 1 && blocked(n) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
    });
    for (let n = w.nextNode(); n; n = w.nextNode()) n.nodeType === 3 ? doText(n) : doAttrs(n);
  }

  if (D) {
    new MutationObserver(list => {
      for (const m of list) {
        if (m.type === "childList") m.addedNodes.forEach(walk);
        else if (m.type === "characterData") { if (!inBlocked(m.target.parentElement)) doText(m.target); }
        else if (m.type === "attributes" && !inBlocked(m.target)) doAttrs(m.target);
      }
    }).observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }

  function localTimes() {
    if (!D) return;
    document.querySelectorAll("time[datetime][data-local]").forEach(t => {
      const when = new Date(t.getAttribute("datetime"));
      if (isNaN(when)) return;
      try {
        t.textContent = new Intl.DateTimeFormat(document.documentElement.lang, { dateStyle: "long", timeStyle: "short", timeZone: "America/New_York" }).format(when) + " ET";
      } catch {}
    });
  }

  function picker() {
    const bar = document.querySelector(".topbar");
    if (!bar || document.getElementById("lang-picker")) return;
    const wrap = document.createElement("span");
    wrap.className = "lang-pick";
    wrap.setAttribute("translate", "no");
    const sel = document.createElement("select");
    sel.id = "lang-picker";
    sel.setAttribute("aria-label", "Language");
    sel.innerHTML = [["en", "English"], ...AVAILABLE.map(c => [c, LANGS[c] || c])]
      .map(([c, name]) => `<option value="${c}"${c === lang ? " selected" : ""}>${name}</option>`).join("");
    sel.onchange = () => {
      try { localStorage.setItem(STORE, sel.value); } catch {}
      location.href = urlFor(sel.value);
    };
    const dot = document.createElement("span");
    dot.setAttribute("aria-hidden", "true");
    dot.innerHTML = "&middot;";
    wrap.append(sel);
    bar.append(dot, wrap);
  }

  function ready() {
    picker();
    localTimes();
    if (D) {
      const part = lookup("Part");
      if (part) {
        const [before, after = ""] = part.includes("{0}") ? part.split("{0}") : [part + " "];
        document.documentElement.style.setProperty("--part-label", JSON.stringify(before));
        document.documentElement.style.setProperty("--part-after", JSON.stringify(after));
      }
      walk(document.body);
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ready);
  else ready();
})();
