(() => {
  const $ = (id) => document.getElementById(id);
  const T = window.T || ((s, ...args) => s.replace(/\{(\d+)\}/g, (m, i) => (i < args.length ? args[i] : m)));
  const ENGINE = window.OOT_ENGINE;
  // A link holds one plan, or {"plans": [...]} for a player with several seeds (rescue.py --add).
  let plans = null;
  let url = null;
  let booted = null;
  let building = false;

  function say(id, text) {
    $(id).textContent = text;
    $(id).hidden = !text;
  }

  function line(list, text) {
    list.append(Object.assign(document.createElement("li"), { textContent: text }));
  }

  function add(parent, tag, props) {
    return parent.appendChild(Object.assign(document.createElement(tag), props));
  }

  const seedList = () => plans.map((p) => p.seed).join(", ");
  const buildable = () => plans.filter((p) => p.settings);
  const chosen = () => buildable().find((p) => p.seed === $("mod-seed").value) || buildable()[0];

  function showPlan(box, plan) {
    if (plans.length > 1) add(box, "h3", { textContent: T("Seed {0}", plan.seed) });
    if (plan.why) add(box, "p", { textContent: plan.why, translate: false });
    const list = add(box, "ul", {});
    for (const text of plan.gives) line(list, T("You get: {0}", text));
    for (const e of plan.empties) line(list, T("Emptied, so you don't get it twice: {0} ({1})", e.spot, e.item));
    if (!plan.gives.length) line(list, T("Your save stays as it is. Only the mod needs making again."));
  }

  function pickSeed(seed) {
    if (buildable().some((p) => p.seed === seed)) $("mod-seed").value = seed;
    const plan = chosen();
    $("old-rules").hidden = !(plan && (plan.settings.old_crater || plan.settings.old_spots));
  }

  // The number sits after the # so it stays in the link when you change the language.
  async function open() {
    const number = decodeURIComponent(location.hash.slice(1)).trim();
    let data = null;
    plans = null;
    $("rescue").hidden = $("result").hidden = $("mod-result").hidden = true;
    say("bad", "");
    say("error", "");
    modStatus("");
    if (/^\d{6,12}$/.test(number)) {
      try {
        const r = await fetch(`rescue/${number}.json`, { cache: "no-cache" });
        if (r.ok) data = await r.json();
        else if (r.status !== 404) throw new Error(r.status);
      } catch (e) {
        say("bad", T("Couldn't load this rescue: {0}", e.message));
        return;
      }
    }
    $("ask").hidden = !!data;
    if (!data) {
      if (number) say("bad", T("There's no rescue with that number. Check your link, or type the number again."));
      return;
    }
    plans = data.plans || [data];
    $("plan-title").textContent = plans.length > 1 ? T("Rescue for seeds {0}", seedList())
      : T("Rescue for seed {0}", plans[0].seed);
    $("plans").innerHTML = "";
    for (const plan of plans) showPlan($("plans"), plan);
    $("mod-seed").innerHTML = "";
    for (const plan of buildable()) add($("mod-seed"), "option", { value: plan.seed, textContent: plan.seed });
    $("mod-seed-row").hidden = buildable().length < 2;
    $("mod").hidden = $("mod-fixes").hidden = !ENGINE || !buildable().length;
    // The newest seed is the likeliest one to be played, until a save says otherwise.
    if (buildable().length) pickSeed(buildable()[buildable().length - 1].seed);
    $("rescue").hidden = false;
  }

  // With several seeds, the save goes to the plan it matches best.
  function match(buffer) {
    let best = null;
    for (const plan of plans) {
      const r = SaveFix.rescue(buffer, plan);
      if (r.status !== "other-seed" && (!best || r.match > best.r.match)) best = { plan, r };
    }
    return best;
  }

  function show(name, buffer) {
    say("error", "");
    $("result").hidden = $("download").hidden = true;
    let best;
    try {
      best = match(buffer);
    } catch (e) {
      say("error", T(e.message));
      return;
    }
    const [before, after = ""] = T("Loaded {0}. Choose another file to check a different save.").split("{0}");
    $("drop-text").innerHTML = "";
    $("drop-text").append(before, Object.assign(document.createElement("b"), { textContent: name }), after);
    if (!best) {
      say("error", plans.length > 1
        ? T("This save isn't from any of the seeds {0}, or it hasn't been saved with that mod yet. Check that you picked the right slot.", seedList())
        : T("This save isn't from seed {0}, or it hasn't been saved with that mod yet. Check that you picked the right slot.", plans[0].seed));
      return;
    }
    const { plan, r } = best;
    pickSeed(plan.seed);
    say("result-seed", plans.length > 1 ? T("This save is from seed {0}.", plan.seed) : "");
    if (url) URL.revokeObjectURL(url);
    url = null;
    $("changes").innerHTML = "";
    if (r.status === "fixed") for (const text of plan.gives) line($("changes"), T("You get: {0}", text));
    for (const c of r.changes) line($("changes"), T(c.why));
    if (r.status === "has-it" && !r.changes.length) {
      $("result-title").textContent = T("This save doesn't need rescuing.");
      $("result-text").textContent = plan.gives.length
        ? T("You already have this: {0}. Nothing was changed.", plan.gives.join(", "))
        : T("Nothing in it needs changing. Update your mod below and keep playing.");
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
    if (!file || !plans) return;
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
    if (building || !plans || !chosen()) return;
    building = true;
    const { settings, code } = chosen();
    $("pick-game").disabled = $("pick-folder").disabled = $("mod-seed").disabled = true;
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
      $("pick-game").disabled = $("pick-folder").disabled = $("mod-seed").disabled = false;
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
  $("mod-seed").addEventListener("change", () => {
    pickSeed($("mod-seed").value);
    $("mod-result").hidden = true;
  });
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
