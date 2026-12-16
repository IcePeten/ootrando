(() => {
  const $ = (id) => document.getElementById(id);
  const T = window.T || ((s, ...args) => s.replace(/\{(\d+)\}/g, (m, i) => (i < args.length ? args[i] : m)));
  let url = null;
  let found = null;

  const most = (it) => it.type === "toggle" ? 1 : it.type === "progressive" ? it.stages.length : it.max_quantity;
  const initial = (it) => it.type === "toggle" ? (it.initial_active_state ? 1 : 0)
    : it.type === "progressive" ? (it.initial_stage_idx || 0) : 0;

  async function offerSync(buffer) {
    $("sync").hidden = true;
    try {
      found = SaveFix.progress(buffer, window.SAVEFIX_DATA);
    } catch {
      return;
    }
    const items = Object.keys(found.items).filter((n) => n !== window.SAVEFIX_DATA.tokens[0]).length;
    const checks = found.done.length === 1 ? T("1 check") : T("{0} checks", found.done.length);
    const things = items === 1 ? T("1 item") : T("{0} items", items);
    $("sync-summary").textContent = T("Your save shows {0} done and {1} found.", checks, things);
    let trackers = [];
    try { trackers = await window.OOT_TRACKERS.list(); } catch {}
    const pick = $("seed");
    pick.innerHTML = "";
    for (const t of trackers) {
      const made = new Date(t.saved).toLocaleDateString(document.documentElement.lang || undefined);
      pick.append(new Option(T("Seed {0} (tracker made {1})", t.seed, made), t.seed));
    }
    $("sync-pick").hidden = !trackers.length;
    $("sync-none").hidden = !!trackers.length;
    $("sync").hidden = false;
  }

  async function sync() {
    const data = await window.OOT_TRACKERS.get($("seed").value);
    if (!data || !found) return;
    const key = "ootrando-tracker:" + data.seed;
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(key) || "null"); } catch {}
    saved = saved || {};
    const got = new Set(found.done);
    const done = new Set(saved.done || []);
    for (const [id, k] of SaveFix.trackerKeys(data, window.SAVEFIX_DATA)) {
      if (got.has(k)) done.add(id);
    }
    const items = {};
    data.items.forEach((it) => {
      const had = saved.items && it.name in saved.items ? saved.items[it.name] : initial(it);
      items[it.name] = Math.min(most(it), Math.max(had, found.items[it.name] || 0));
    });
    localStorage.setItem(key, JSON.stringify({ items, done: [...done], hide: !!saved.hide, view: saved.view || {} }));
    location.href = `tracker.html#seed=${encodeURIComponent(data.seed)}`;
  }

  $("sync-go").addEventListener("click", () => sync().catch((e) => {
    $("error").textContent = T("Couldn't update the tracker: {0}", e.message);
    $("error").hidden = false;
  }));

  function loaded(name) {
    const [before, after = ""] = T("Loaded {0}. Choose another file to check a different save.").split("{0}");
    $("drop-text").innerHTML = "";
    $("drop-text").append(before, Object.assign(document.createElement("b"), { textContent: name }), after);
  }

  function show(name, buffer) {
    $("error").hidden = true;
    $("result").hidden = true;
    let r;
    try {
      r = SaveFix.fix(buffer);
    } catch (e) {
      $("error").textContent = T(e.message);
      $("error").hidden = false;
      return;
    }
    loaded(name);
    const list = $("changes");
    list.innerHTML = "";
    for (const c of r.changes) {
      const li = document.createElement("li");
      li.textContent = c.story ? T("{0} ({1}: {2} to {3})", T(c.why), T(c.story), c.from, c.to) : T(c.why);
      list.append(li);
    }
    const notes = $("notes");
    notes.innerHTML = "";
    for (const text of r.notes) {
      const p = document.createElement("p");
      p.textContent = T(text);
      notes.append(p);
    }
    notes.hidden = !r.notes.length;
    if (url) URL.revokeObjectURL(url);
    if (r.changes.length) {
      $("result-title").textContent = r.changes.length === 1 ? T("Found 1 thing to fix") : T("Found {0} things to fix", r.changes.length);
      url = URL.createObjectURL(new Blob([r.bytes], { type: "application/octet-stream" }));
      $("download").href = url;
      $("download").download = "progress.sav";
      $("download").hidden = false;
    } else {
      $("result-title").textContent = r.notes.length
        ? T("Your save doesn't need fixing, but here's what to do next.")
        : T("Your save looks fine. Nothing needed fixing.");
      $("download").hidden = true;
    }
    $("result").hidden = false;
    offerSync(r.bytes);
  }

  function load(file) {
    if (!file) return;
    file.arrayBuffer().then((b) => show(file.name, b), (e) => {
      $("error").textContent = T("Couldn't read {0}: {1}", file.name, e.message);
      $("error").hidden = false;
    });
  }

  $("file").addEventListener("change", (e) => load(e.target.files[0]));
  const drop = $("drop");
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); load(e.dataTransfer.files[0]); });
})();
