(() => {
  const $ = (id) => document.getElementById(id);
  const T = window.T || ((s, ...args) => s.replace(/\{(\d+)\}/g, (m, i) => (i < args.length ? args[i] : m)));
  const ENGINE = window.OOT_ENGINE;
  const ZIP = window.OOT_ZIP;
  // The randomizer page keeps the last 60 seeds this browser made here, each with the settings string it was made with
  // and, since spoiler links came in, its verification code. It only does once the player has said yes to it, and their
  // answer is kept too: "yes", "no", or nothing yet.
  const SEEDS_KEY = "ootrando-seed-settings";
  const REMEMBER_KEY = "ootrando-remember-seeds";
  let booted = null;
  let busy = false;
  let url = null;
  let shown = null;

  const CHANGED = "The randomizer has changed since this seed was made, so it would put the items in other places than in your game. Send me your seed with Send feedback on the randomizer page, and I'll make you its spoiler log.";
  // Written out inside T(), so i18n.py takes it whole: it skips loose strings that name a .json file.
  const notMod = () => new Error(T("That file isn't a mod from this randomizer. Choose the .zip you downloaded for your seed, or the tracker.json in the mod's folder."));

  function say(id, text) {
    $(id).textContent = text;
    $(id).hidden = !text;
  }

  function status(text, kind) {
    const el = $("status");
    el.className = "status" + (kind === "error" ? " error" : "");
    el.textContent = "";
    if (kind === "busy") el.append(Object.assign(document.createElement("span"), { className: "spinner" }));
    el.append(text ? T(text) : "");
  }

  // A settings string is base64 JSON, as the randomizer page makes it. A "+" can come back from a link as a space.
  const tidy = (string) => String(string || "").trim().replace(/ /g, "+");
  const isNumber = (seed) => /^\d{1,20}$/.test(seed);

  function readString(string) {
    try {
      const data = JSON.parse(decodeURIComponent(escape(atob(string))));
      if (data && typeof data === "object" && !Array.isArray(data)) return data;
    } catch {}
    throw new Error(T("That settings string couldn't be read. Copy it again from where you got it."));
  }

  function link(seed, string, code) {
    const u = new URL(location.href);
    const params = { seed: String(seed), s: string };
    if (code) params.code = code;
    u.hash = new URLSearchParams(params).toString();
    return u.toString();
  }

  function choice() {
    try { return localStorage.getItem(REMEMBER_KEY) || ""; } catch { return ""; }
  }

  function book() {
    try { return JSON.parse(localStorage.getItem(SEEDS_KEY) || "{}") || {}; } catch { return {}; }
  }

  // Each seed is also kept under the word it was typed as. The number is enough for the list.
  const mine = () => Object.entries(book()).filter(([seed, e]) => isNumber(seed) && e && e.string)
    .sort((a, b) => (b[1].saved || 0) - (a[1].saved || 0));

  function showMine() {
    const list = $("mine-list");
    list.innerHTML = "";
    for (const [seed, e] of mine()) {
      const li = list.appendChild(document.createElement("li"));
      li.append(Object.assign(document.createElement("a"), { href: link(seed, e.string, e.code), textContent: T("Seed {0}", seed) }));
      if (e.saved) li.append(" · " + new Date(e.saved).toLocaleDateString(document.documentElement.lang || undefined));
    }
    $("mine").hidden = !list.children.length;
    // What the browser does now, and the button that changes it.
    const now = choice();
    const has = list.children.length > 0;
    const [text, yes, no] = now === "yes"
      ? ["This browser remembers the seeds you make on the randomizer page, so they're listed here.", "", has ? "Forget them, and stop remembering" : "Stop remembering"]
      : now === "no"
        ? ["This browser doesn't remember the seeds you make.", "Remember them from now on", ""]
        : ["Should this browser remember the seeds you make on the randomizer page, so they're listed here? The list stays in this browser.", "Remember my seeds", has ? "No, and forget these" : "No thanks"];
    $("remember-text").textContent = T(text);
    for (const [id, label] of [["remember-yes", yes], ["remember-no", no]]) {
      $(id).textContent = label ? T(label) : "";
      $(id).hidden = !label;
    }
    $("remember").hidden = false;
  }

  function answer(yes) {
    try {
      localStorage.setItem(REMEMBER_KEY, yes ? "yes" : "no");
      if (!yes) localStorage.removeItem(SEEDS_KEY);
    } catch {}
    showMine();
  }

  function show(made, string, code) {
    $("result-title").textContent = T("Spoiler log for seed {0}", made.seed);
    $("result-code").textContent = T("Verification code: {0}", made.code.join(" · "));
    $("result-check").hidden = !!code;
    if (url) URL.revokeObjectURL(url);
    url = URL.createObjectURL(new Blob([made.spoiler], { type: "text/plain;charset=utf-8" }));
    $("download").href = url;
    $("download").download = `OoT-Randomizer-${made.seed}-spoiler.txt`;
    $("text").textContent = made.spoiler;
    $("copied").hidden = true;
    // The address bar gets the whole link, code and all, so a bookmark makes this same log again.
    shown = link(made.seed, string, made.code_key);
    history.replaceState(null, "", shown);
    $("seed").value = made.seed;
    $("string").value = string;
    $("choose").hidden = true;
    $("result").hidden = false;
    $("result").scrollIntoView({ behavior: "smooth" });
  }

  async function engineReady() {
    if (!ENGINE) throw new Error(T("This page needs the randomizer engine, which only runs on ootrando.com."));
    status("Loading the randomizer engine", "busy");
    ENGINE.onStatus((text) => status(text, "busy"));
    booted = booted || ENGINE.defaults().catch((e) => { booted = null; throw e; });
    await booted;
  }

  // Makes the seed again with today's randomizer, without the game. When the seed's verification code is known, a log
  // that no longer matches it is never shown: it would send the player to the wrong places.
  async function remake(seed, string, code) {
    const options = readString(string);
    options.seed = seed;
    const made = await ENGINE.spoiler(options);
    if (code && made.code_key !== code) throw new Error(T(CHANGED));
    return made;
  }

  // One job at a time, with the form locked while it runs.
  async function run(job) {
    if (busy) return;
    busy = true;
    $("go").disabled = true;
    $("file").disabled = true;
    $("result").hidden = true;
    $("choose").hidden = true;
    say("error", "");
    try {
      await job();
    } catch (e) {
      say("error", T(e.message));
    } finally {
      status("");
      busy = false;
      $("go").disabled = false;
      $("file").disabled = false;
    }
  }

  async function fromString(seed, string, code) {
    await engineReady();
    show(await remake(seed, string, code), string, code);
  }

  // ootrando.com keeps the settings string of every seed made there, and since Dec 20, 2026 its verification code.
  // The lookup sends only the seed number, and gets back only those.
  async function lookUp(seed) {
    status(T("Looking up seed {0}", seed), "busy");
    let r;
    try {
      r = await fetch(`seed.php?seed=${encodeURIComponent(seed)}`, { cache: "no-store" });
    } catch {
      r = null;
    }
    if (r && r.status === 429) throw new Error(T("That's a lot of lookups in a row. Wait a few minutes, then try again."));
    if (!r || !r.ok) throw new Error(T("The site couldn't look your seed up just now. Try again in a minute."));
    const data = await r.json();
    return { found: Array.isArray(data.found) ? data.found : [], old: Number(data.old) || 0 };
  }

  async function fromNumber(seed) {
    const { found, old } = await lookUp(seed);
    if (!found.length && old) {
      throw new Error(T("Seed {0} was made before December 18, 2026, and the randomizer has placed items differently since, so this page can't make its log again. Send me your seed with Send feedback on the randomizer page, and I'll make you its spoiler log.", seed));
    }
    if (!found.length) {
      throw new Error(T("ootrando.com has no record of seed {0}. Check the number, or put in the settings string as well.", seed));
    }
    await engineReady();
    // The same number can have been made with other settings too, by someone else or by you on another day.
    const made = [];
    let last = null;
    for (const [i, f] of found.entries()) {
      if (found.length > 1) status(T("Making log {0} of {1}", i + 1, found.length), "busy");
      try {
        made.push({ made: await remake(seed, String(f.s), f.code || ""), string: String(f.s), code: f.code || "" });
      } catch (e) {
        last = e;
      }
    }
    if (!made.length) throw last || new Error(T(CHANGED));
    const codes = [...new Map(made.map((m) => [m.made.code_key, m])).values()];
    if (codes.length === 1) {
      show(codes[0].made, codes[0].string, codes[0].code);
      return;
    }
    $("choose-text").textContent = T("Seed {0} has been made with different settings. Pick yours by the verification code the randomizer page showed when you made it.", seed);
    const list = $("choose-list");
    list.innerHTML = "";
    for (const m of codes) {
      const button = Object.assign(document.createElement("button"), { type: "button", className: "ghost", textContent: m.made.code.join(" · ") });
      button.addEventListener("click", () => show(m.made, m.string, m.code));
      list.appendChild(document.createElement("li")).appendChild(button);
    }
    $("choose").hidden = false;
    $("choose").scrollIntoView({ behavior: "smooth" });
  }

  // A mod made from Dec 20, 2026 on has its settings string and code in tracker.json. Older ones there have only the
  // seed number, and mods from before Dec 2, 2026 have no tracker.json, so their seed comes from the file's name.
  function fromTracker(text) {
    let data = null;
    try { data = JSON.parse(text); } catch {}
    const seed = data && data.tracker && data.tracker.seed;
    if (seed === undefined || seed === null || !isNumber(String(seed))) throw notMod();
    return { seed: String(seed), string: typeof data.settings === "string" ? data.settings : "", code: typeof data.code === "string" ? data.code : "" };
  }

  async function readMod(file) {
    if (/\.json$/i.test(file.name)) return fromTracker(await file.text());
    let text;
    try {
      text = await ZIP.entry(file, "tracker.json");
    } catch (e) {
      if (e.code === "no-inflate") throw new Error(T("Your browser can't open this .zip. Choose the tracker.json in the mod's folder instead, or put in your seed number."));
      throw notMod();
    }
    if (text !== null) return fromTracker(text);
    const named = /OoT-Randomizer-(\d{1,20})/i.exec(file.name);
    if (named) return { seed: named[1], string: "", code: "" };
    throw new Error(T("That .zip doesn't say which seed it is. Put in your seed number instead."));
  }

  const fromFile = (file) => run(async () => {
    const mod = await readMod(file);
    $("seed").value = mod.seed;
    $("string").value = mod.string;
    if (mod.string) await fromString(mod.seed, mod.string, mod.code);
    else await fromNumber(mod.seed);
  });

  function open() {
    const params = new URLSearchParams(location.hash.slice(1));
    const seed = (params.get("seed") || "").trim().slice(0, 100);
    const string = tidy(params.get("s"));
    if (!seed) return;
    $("seed").value = seed;
    $("string").value = string;
    if (string) run(() => fromString(seed, string, (params.get("code") || "").trim()));
    else if (isNumber(seed)) run(() => fromNumber(seed));
  }

  $("ask").addEventListener("submit", (e) => {
    e.preventDefault();
    const seed = $("seed").value.trim();
    let string = tidy($("string").value);
    let code = "";
    const saved = book()[seed.toLowerCase()];
    if (saved && saved.string && (!string || string === saved.string)) {
      string = saved.string;
      code = saved.code || "";
    }
    if (!seed) {
      say("error", T("Put in your seed number."));
    } else if (string) {
      run(() => fromString(seed, string, code));
    } else if (!isNumber(seed)) {
      say("error", T("Seeds are looked up by their number. Put in the number the randomizer page showed for your seed, or its settings string as well."));
    } else {
      run(() => fromNumber(seed));
    }
  });
  $("file").addEventListener("change", () => {
    const file = $("file").files[0];
    $("file").value = "";
    if (file) fromFile(file);
  });
  const drop = $("drop");
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => {
    e.preventDefault();
    drop.classList.remove("over");
    const file = e.dataTransfer.files[0];
    if (file && !busy) fromFile(file);
  });
  $("remember-yes").addEventListener("click", () => answer(true));
  $("remember-no").addEventListener("click", () => answer(false));
  $("copy-link").addEventListener("click", async () => {
    if (!shown) return;
    try {
      await navigator.clipboard.writeText(shown);
      $("copied").hidden = false;
    } catch {
      say("error", T("Your browser wouldn't let the page copy. Copy the link from the address bar instead."));
    }
  });
  window.addEventListener("hashchange", open);
  showMine();
  open();
})();
