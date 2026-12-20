(() => {
  const $ = (id) => document.getElementById(id);
  const T = window.T || ((s, ...args) => s.replace(/\{(\d+)\}/g, (m, i) => (i < args.length ? args[i] : m)));
  const ENGINE = window.OOT_ENGINE;
  // The randomizer page keeps the last 60 seeds this browser made here, each with the settings string it was made with
  // and, since spoiler links came in, its verification code.
  const SEEDS_KEY = "ootrando-seed-settings";
  let booted = null;
  let busy = false;
  let url = null;
  let shown = null;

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

  function book() {
    try { return JSON.parse(localStorage.getItem(SEEDS_KEY) || "{}") || {}; } catch { return {}; }
  }

  // Each seed is also kept under the word it was typed as. The number is enough for the list.
  const mine = () => Object.entries(book()).filter(([seed, e]) => /^\d+$/.test(seed) && e && e.string)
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
    $("result").hidden = false;
    $("result").scrollIntoView({ behavior: "smooth" });
  }

  // Makes the seed again with today's randomizer, without the game. When the link carries the seed's verification code,
  // a log that no longer matches it is never shown: it would send the player to the wrong places.
  async function make(seed, string, code) {
    if (busy) return;
    busy = true;
    $("go").disabled = true;
    $("result").hidden = true;
    say("error", "");
    try {
      if (!ENGINE) throw new Error(T("This page needs the randomizer engine, which only runs on ootrando.com."));
      const options = readString(string);
      options.seed = seed;
      const working = (text) => status(text, "busy");
      working("Loading the randomizer engine");
      ENGINE.onStatus(working);
      booted = booted || ENGINE.defaults().catch((e) => { booted = null; throw e; });
      await booted;
      const made = await ENGINE.spoiler(options);
      if (code && made.code_key !== code) {
        throw new Error(T("The randomizer has changed since this seed was made, so it would put the items in other places than in your game. Send me your seed with Send feedback on the randomizer page, and I'll make you its spoiler log."));
      }
      status("");
      show(made, string, code);
    } catch (e) {
      status("");
      say("error", T(e.message));
    } finally {
      busy = false;
      $("go").disabled = false;
    }
  }

  function open() {
    const params = new URLSearchParams(location.hash.slice(1));
    const seed = (params.get("seed") || "").trim().slice(0, 100);
    const string = tidy(params.get("s"));
    if (!seed || !string) return;
    $("seed").value = seed;
    $("string").value = string;
    make(seed, string, (params.get("code") || "").trim());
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
    if (!seed || !string) {
      say("error", T("Put in the seed and its settings string."));
      return;
    }
    make(seed, string, code);
  });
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
