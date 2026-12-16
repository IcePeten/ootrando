(() => {
  const $ = (id) => document.getElementById(id);
  const T = window.T || ((s, ...args) => s.replace(/\{(\d+)\}/g, (m, i) => (i < args.length ? args[i] : m)));
  const ENGINE = window.OOT_ENGINE;
  let plan = null;
  let url = null;
  let booted = null;
  let building = false;

  function say(id, text) {
    $(id).textContent = text;
    $(id).hidden = !text;
  }

  function line(list, text) {
    $(list).append(Object.assign(document.createElement("li"), { textContent: text }));
  }

  // The number sits after the # so it stays in the link when you change the language.
  async function open() {
    const number = decodeURIComponent(location.hash.slice(1)).trim();
    plan = null;
    $("rescue").hidden = $("result").hidden = $("mod-result").hidden = true;
    say("bad", "");
    say("error", "");
    modStatus("");
    if (/^\d{6,12}$/.test(number)) {
      try {
        const r = await fetch(`rescue/${number}.json`, { cache: "no-cache" });
        if (r.ok) plan = await r.json();
        else if (r.status !== 404) throw new Error(r.status);
      } catch (e) {
        say("bad", T("Couldn't load this rescue: {0}", e.message));
        return;
      }
    }
    $("ask").hidden = !!plan;
    if (!plan) {
      if (number) say("bad", T("There's no rescue with that number. Check your link, or type the number again."));
      return;
    }
    $("plan-title").textContent = T("Rescue for seed {0}", plan.seed);
    say("plan-why", plan.why);
    $("plan-list").innerHTML = "";
    for (const text of plan.gives) line("plan-list", T("You get: {0}", text));
    for (const e of plan.empties) line("plan-list", T("Emptied, so you don't get it twice: {0} ({1})", e.spot, e.item));
    $("mod").hidden = $("mod-fixes").hidden = !ENGINE || !plan.settings;
    $("old-rules").hidden = !(plan.settings && (plan.settings.old_crater || plan.settings.old_spots));
    $("rescue").hidden = false;
  }

  function show(name, buffer) {
    say("error", "");
    $("result").hidden = $("download").hidden = true;
    let r;
    try {
      r = SaveFix.rescue(buffer, plan);
    } catch (e) {
      say("error", T(e.message));
      return;
    }
    const [before, after = ""] = T("Loaded {0}. Choose another file to check a different save.").split("{0}");
    $("drop-text").innerHTML = "";
    $("drop-text").append(before, Object.assign(document.createElement("b"), { textContent: name }), after);
    if (r.status === "other-seed") {
      say("error", T("This save isn't from seed {0}, or it hasn't been saved with that mod yet. Check that you picked the right slot.", plan.seed));
      return;
    }
    if (url) URL.revokeObjectURL(url);
    url = null;
    $("changes").innerHTML = "";
    if (r.status === "fixed") for (const text of plan.gives) line("changes", T("You get: {0}", text));
    for (const c of r.changes) line("changes", T(c.why));
    if (r.status === "has-it" && !r.changes.length) {
      $("result-title").textContent = T("This save doesn't need rescuing.");
      $("result-text").textContent = T("You already have this: {0}. Nothing was changed.", plan.gives.join(", "));
    } else {
      $("result-title").textContent = T("Your save is ready");
      $("result-text").textContent = T("Download it and put it back where the old one was, with the same name. Then start the game and check your items.");
      url = URL.createObjectURL(new Blob([r.bytes], { type: "application/octet-stream" }));
      $("download").href = url;
      $("download").download = "progress.sav";
      $("download").hidden = false;
    }
    $("result").hidden = false;
  }

  function load(file) {
    if (!file || !plan) return;
    file.arrayBuffer().then((b) => show(file.name, b), (e) => say("error", T("Couldn't read {0}: {1}", file.name, e.message)));
  }

  function modStatus(text, kind) {
    const el = $("mod-status");
    el.className = "status" + (kind === "error" ? " error" : "");
    el.textContent = "";
    if (kind === "busy") el.append(Object.assign(document.createElement("span"), { className: "spinner" }));
    el.append(text ? T(text) : "");
  }

  function modError(e) {
    if (!e.unsupported) return e.message;
    return [T("This isn't a game format we recognise yet."), T("For now, please use a .nup file or an extracted RomFS folder.")].join(" ");
  }

  // Makes the player's own seed again with today's randomizer. The items have to land in the same places, or the mod
  // wouldn't match the save, so it only hands the mod over when the verification code is still the same.
  async function build(kind, getSource) {
    if (building || !plan) return;
    building = true;
    const { settings, code } = plan;
    $("pick-game").disabled = $("pick-folder").disabled = true;
    $("mod-result").hidden = true;
    const busy = (text) => modStatus(text, "busy");
    busy(kind === "file" ? "Reading your game file" : "Looking through the folder");
    try {
      const source = await getSource(busy);
      ENGINE.onStatus(busy);
      booted = booted || ENGINE.defaults().catch((e) => { booted = null; throw e; });
      await booted;
      await (kind === "file" ? ENGINE.openGame(source) : ENGINE.openFolder(source));
      busy("Placing items, checking the playthrough and building the mod. This takes a minute or two.");
      const made = await ENGINE.generate(settings);
      if (made.code.join() !== code.join()) {
        throw new Error("The randomizer has changed since this seed was made, so it would put your items in different places. Keep the mod you have and let us know.");
      }
      $("mod-download").href = made.download;
      $("mod-download").download = made.download_name;
      $("mod-result").hidden = false;
      modStatus("");
    } catch (e) {
      modStatus(modError(e), "error");
    } finally {
      building = false;
      $("pick-game").disabled = $("pick-folder").disabled = false;
    }
  }

  async function pickFolder() {
    if (!window.showDirectoryPicker) return $("game-folder").click();
    let dir;
    try {
      dir = await window.showDirectoryPicker({ id: "oot-romfs", mode: "read" });
    } catch (e) {
      if (e.name !== "AbortError") modStatus(e.message, "error");
      return;
    }
    build("folder", (busy) => window.OOT_FILES.fromHandle(dir, busy));
  }

  $("file").addEventListener("change", (e) => {
    load(e.target.files[0]);
    e.target.value = "";
  });
  const drop = $("drop");
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); load(e.dataTransfer.files[0]); });
  $("pick-game").addEventListener("click", () => $("game-file").click());
  $("pick-folder").addEventListener("click", pickFolder);
  $("game-file").addEventListener("change", (e) => {
    const file = e.target.files[0];
    if (file) build("file", () => file);
    e.target.value = "";
  });
  $("game-folder").addEventListener("change", (e) => {
    const files = [...e.target.files];
    if (files.length) build("folder", () => window.OOT_FILES.fromList(files));
    e.target.value = "";
  });
  $("ask").addEventListener("submit", (e) => {
    e.preventDefault();
    const number = $("number").value.replace(/\D/g, "");
    if (!number) return;
    if (location.hash === `#${number}`) open();
    else location.hash = number;
  });
  window.addEventListener("hashchange", open);
  open();
})();
