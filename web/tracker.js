(() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const standalone = !!window.TRACKER_DATA;
  const VERSION = 2;

  let D = null;
  let rules = [];
  let events = [];
  let byCode = {};
  let mapArea = {};
  let state = null;
  let key = "";
  let open = null;
  let S = {};

  function compile(text) {
    const toks = String(text || "").match(/[A-Za-z_][A-Za-z0-9_]*|[&|()]/g) || [];
    let i = 0;
    const factor = () => {
      const t = toks[i++];
      if (t === "(") {
        const f = expr();
        i++;
        return f;
      }
      if (t === undefined || t === "true") return () => true;
      if (t === "false") return () => false;
      return s => !!s[t];
    };
    const term = () => {
      const parts = [factor()];
      while (toks[i] === "&") { i++; parts.push(factor()); }
      return parts.length === 1 ? parts[0] : s => parts.every(f => f(s));
    };
    const expr = () => {
      const parts = [term()];
      while (toks[i] === "|") { i++; parts.push(term()); }
      return parts.length === 1 ? parts[0] : s => parts.some(f => f(s));
    };
    return toks.length ? expr() : () => true;
  }

  const codesOf = it => it.type === "progressive" ? it.stages.flatMap(s => s.codes.split(",")) : it.codes.split(",");
  const most = it => it.type === "toggle" ? 1 : it.type === "progressive" ? it.stages.length : it.max_quantity;
  const initial = it => it.type === "toggle" ? (it.initial_active_state ? 1 : 0)
    : it.type === "progressive" ? (it.initial_stage_idx || 0) : 0;

  function setup(data) {
    D = data;
    rules = D.rules.map(compile);
    events = D.events.map(([name, r]) => [name, rules[r]]);
    byCode = {};
    D.items.forEach(it => codesOf(it).forEach(c => { if (!(c in byCode)) byCode[c] = it; }));
    mapArea = {};
    Object.entries(D.areas).forEach(([area, a]) => a.views.forEach(([, m]) => { mapArea[m] = area; }));
    D.locations.forEach(loc => { loc.areas = [...new Set(loc.spots.map(([m]) => mapArea[m]))]; });
    key = "ootrando-tracker:" + D.seed;
    load();
    $("seed-title").textContent = `Seed ${D.seed}`;
    document.title = `Seed ${D.seed} Tracker - Ocarina of Time Randomizer`;
    $("stale").hidden = standalone || (D.version || 1) >= VERSION;
    $("save-html").hidden = standalone;
    $("reset").hidden = false;
    $("hide-done").checked = state.hide;
    $("app").hidden = false;
    $("empty").hidden = true;
    render();
  }

  function load() {
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(key) || "null"); } catch {}
    state = {
      items: D.items.map(it => saved && saved.items && it.name in saved.items ? saved.items[it.name] : initial(it)),
      done: new Set(saved && saved.done || []),
      hide: !!(saved && saved.hide),
      view: saved && saved.view || {},
    };
  }

  function persist() {
    const items = {};
    D.items.forEach((it, n) => { items[it.name] = state.items[n]; });
    try {
      localStorage.setItem(key, JSON.stringify({ items, done: [...state.done], hide: state.hide, view: state.view }));
    } catch {}
  }

  function tokens() {
    const s = {};
    const counts = {};
    D.base.forEach(t => { s[t] = true; });
    D.items.forEach((it, n) => {
      const v = state.items[n];
      if (!v) return;
      const codes = it.type === "progressive" ? it.stages.slice(0, v).flatMap(st => st.codes.split(",")) : it.codes.split(",");
      codes.forEach(c => { s[c] = true; counts[c] = Math.max(counts[c] || 0, v); });
    });
    D.counted.forEach(([code, toks]) => {
      for (let k = 0; k < Math.min(counts[code] || 0, toks.length); k++) s[toks[k]] = true;
    });
    let changed = true;
    while (changed) {
      changed = false;
      for (const [name, rule] of events) {
        if (!s[name] && rule(s)) { s[name] = true; changed = true; }
      }
    }
    return s;
  }

  const checkState = c => state.done.has(c.id) ? "done" : rules[c.rule](S) ? "go" : "no";

  function locState(loc) {
    const left = loc.checks.filter(c => !state.done.has(c.id));
    if (!left.length) return { cls: "done", left: 0, reach: 0 };
    const reach = left.filter(c => rules[c.rule](S)).length;
    return { cls: reach === left.length ? "go" : reach ? "some" : "no", left: left.length, reach };
  }

  function areaCount(area) {
    let n = 0;
    D.locations.forEach(loc => {
      if (loc.areas.includes(area)) n += loc.checks.filter(c => !state.done.has(c.id) && rules[c.rule](S)).length;
    });
    return n;
  }

  function itemImage(it, v) {
    if (it.type === "progressive") return D.images[it.stages[Math.max(v - 1, 0)].img];
    return D.images[it.img];
  }

  function renderSide() {
    $("side").innerHTML = D.grids.map(g => `<div class="group"><h3>${esc(g.title)}</h3><div class="grid">${
      g.rows.map(row => `<div class="row">${row.map(code => {
        const it = byCode[code];
        if (!it) return "";
        const n = D.items.indexOf(it);
        const v = state.items[n];
        const count = it.type === "consumable" && v > 0 ? `<span class="count">${v}</span>` : "";
        const stage = it.type === "progressive" && it.stages[Math.max(v - 1, 0)];
        const title = stage && stage.name && v ? stage.name : it.name;
        return `<button type="button" class="item${v ? "" : " off"}" data-n="${n}" title="${esc(title)}" aria-label="${esc(title)}">` +
          `<img src="${itemImage(it, v)}" alt="">${count}</button>`;
      }).join("")}</div>`).join("")
    }</div></div>`).join("");
  }

  function pick(list, want) {
    return list.includes(want) ? want : list[0];
  }

  function renderTabs() {
    const v = state.view;
    v.region = pick(D.regions.map(r => r.title), v.region);
    const region = D.regions.find(r => r.title === v.region);
    v.area = pick(region.areas, v.area);
    const views = D.areas[v.area].views;
    v.age = pick(views.map(x => x[0]), v.age);
    const badge = n => n ? ` <span class="badge">${n}</span>` : "";
    $("regions").innerHTML = D.regions.map(r =>
      `<button type="button" data-region="${esc(r.title)}"${r.title === v.region ? ' class="on"' : ""}>${esc(r.title)}${
        badge(r.areas.reduce((t, a) => t + areaCount(a), 0))}</button>`).join("");
    $("areas").innerHTML = region.areas.map(a =>
      `<button type="button" data-area="${esc(a)}"${a === v.area ? ' class="on"' : ""}>${esc(D.areas[a].title)}${badge(areaCount(a))}</button>`).join("");
    $("ages").hidden = views.length < 2;
    $("ages").innerHTML = views.length < 2 ? "" : views.map(([age]) =>
      `<button type="button" data-age="${esc(age)}"${age === v.age ? ' class="on"' : ""}>${esc(age)}</button>`).join("");
  }

  function currentMap() {
    const views = D.areas[state.view.area].views;
    return (views.find(x => x[0] === state.view.age) || views[0])[1];
  }

  function renderMap() {
    const stage = $("stage");
    const id = currentMap();
    const m = D.maps[id];
    const scale = Math.min((stage.clientWidth - 8) / m.w, (stage.clientHeight - 8) / m.h, 1.8);
    const size = Math.max(14, Math.round(D.location_size * scale));
    const marks = [];
    D.locations.forEach((loc, n) => {
      const st = locState(loc);
      if (st.cls === "done" && state.hide) return;
      loc.spots.forEach(([map, x, y]) => {
        if (map !== id) return;
        const label = loc.checks.length > 1 && st.left ? `<span>${st.left}</span>` : "";
        marks.push(`<button type="button" class="mark ${st.cls}" data-loc="${n}" title="${esc(loc.name)}" style="left:${
          Math.round(x * scale - size / 2)}px;top:${Math.round(y * scale - size / 2)}px;width:${size}px;height:${size}px">${label}</button>`);
      });
    });
    stage.innerHTML = `<div class="map" style="width:${Math.round(m.w * scale)}px;height:${Math.round(m.h * scale)}px">` +
      `<img src="${D.images[m.img]}" alt="" draggable="false">${marks.join("")}<div class="pop" id="pop" hidden></div></div>`;
    if (open) renderPop();
  }

  function renderPop() {
    const pop = $("pop");
    if (!pop) return;
    const loc = D.locations[open.loc];
    const st = locState(loc);
    pop.className = `pop ${st.cls}`;
    pop.innerHTML = `<h4>${esc(loc.name)}</h4><ul>${loc.checks.map((c, i) => {
      const cs = checkState(c);
      const [img, doneImg] = D.kinds[c.kind];
      return `<li><button type="button" class="check ${cs}" data-check="${i}"><img src="${D.images[cs === "done" ? doneImg : img]}" alt="">` +
        `<span>${esc(c.label)}</span></button></li>`;
    }).join("")}</ul>${loc.checks.length > 1 ? `<div class="pop-actions"><button type="button" data-all="1">Mark all done</button>` +
      `<button type="button" data-all="0">Clear all</button></div>` : ""}`;
    pop.hidden = false;
    const map = pop.parentElement;
    const mark = map.querySelector(`.mark[data-loc="${open.loc}"]`);
    if (!mark) { pop.hidden = true; return; }
    const mx = mark.offsetLeft + mark.offsetWidth / 2;
    const my = mark.offsetTop + mark.offsetHeight / 2;
    const w = pop.offsetWidth;
    const h = pop.offsetHeight;
    const left = mx + 16 + w > map.offsetWidth ? Math.max(4, mx - 16 - w) : mx + 16;
    const top = Math.min(Math.max(4, my - h / 2), Math.max(4, map.offsetHeight - h - 4));
    pop.style.left = `${left}px`;
    pop.style.top = `${top}px`;
  }

  function renderCounts() {
    const all = D.locations.flatMap(l => l.checks);
    const done = all.filter(c => state.done.has(c.id)).length;
    const reach = all.filter(c => !state.done.has(c.id) && rules[c.rule](S)).length;
    $("counts").innerHTML = `<b>${done}</b> of ${all.length} checks done <span class="sep">&middot;</span> <b class="go">${reach}</b> you can get now`;
  }

  function render() {
    S = tokens();
    renderSide();
    renderTabs();
    renderCounts();
    renderMap();
  }

  function changed() {
    persist();
    render();
  }

  function bump(n, step) {
    const it = D.items[n];
    const v = state.items[n];
    const top = most(it);
    if (it.type === "toggle") state.items[n] = step > 0 ? 1 - v : 0;
    else if (it.type === "progressive") state.items[n] = step > 0 ? (v + 1) % (top + 1) : Math.max(0, v - 1);
    else state.items[n] = Math.min(top, Math.max(0, v + step));
    changed();
  }

  document.addEventListener("click", e => {
    const t = e.target.closest("button");
    if (!D) return;
    if (!t) {
      if (open && !e.target.closest(".pop")) { open = null; renderMap(); }
      return;
    }
    if (t.dataset.n !== undefined) return bump(+t.dataset.n, 1);
    if (t.dataset.region !== undefined) { state.view.region = t.dataset.region; state.view.area = null; open = null; return changed(); }
    if (t.dataset.area !== undefined) { state.view.area = t.dataset.area; open = null; return changed(); }
    if (t.dataset.age !== undefined) { state.view.age = t.dataset.age; open = null; return changed(); }
    if (t.dataset.loc !== undefined) {
      const n = +t.dataset.loc;
      if (e.shiftKey) {
        const loc = D.locations[n];
        const all = loc.checks.every(c => state.done.has(c.id));
        loc.checks.forEach(c => all ? state.done.delete(c.id) : state.done.add(c.id));
        return changed();
      }
      open = open && open.loc === n ? null : { loc: n };
      return renderMap();
    }
    if (t.dataset.check !== undefined && open) {
      const c = D.locations[open.loc].checks[+t.dataset.check];
      state.done.has(c.id) ? state.done.delete(c.id) : state.done.add(c.id);
      return changed();
    }
    if (t.dataset.all !== undefined && open) {
      D.locations[open.loc].checks.forEach(c => t.dataset.all === "1" ? state.done.add(c.id) : state.done.delete(c.id));
      return changed();
    }
  });

  document.addEventListener("contextmenu", e => {
    const t = e.target.closest("button");
    if (!D || !t) return;
    if (t.dataset.n !== undefined) {
      e.preventDefault();
      bump(+t.dataset.n, -1);
    } else if (t.dataset.loc !== undefined) {
      e.preventDefault();
      const loc = D.locations[+t.dataset.loc];
      const all = loc.checks.every(c => state.done.has(c.id));
      loc.checks.forEach(c => all ? state.done.delete(c.id) : state.done.add(c.id));
      changed();
    }
  });

  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && open) { open = null; renderMap(); }
  });

  $("hide-done").addEventListener("change", e => { state.hide = e.target.checked; changed(); });

  $("reset").addEventListener("click", () => {
    if (!confirm("Clear every item and check you've marked for this seed?")) return;
    state.items = D.items.map(initial);
    state.done.clear();
    open = null;
    changed();
  });

  $("save-html").addEventListener("click", async () => {
    const btn = $("save-html");
    btn.disabled = true;
    try {
      const html = await window.OOT_TRACKERS.html(D);
      const url = URL.createObjectURL(new Blob([html], { type: "text/html;charset=utf-8" }));
      const a = Object.assign(document.createElement("a"), { href: url, download: `OoT-Randomizer-${D.seed}-tracker.html` });
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) {
      alert(e.message);
    } finally {
      btn.disabled = false;
    }
  });

  let resizing = 0;
  window.addEventListener("resize", () => {
    cancelAnimationFrame(resizing);
    resizing = requestAnimationFrame(() => D && renderMap());
  });

  function showEmpty(html) {
    $("app").hidden = true;
    $("empty").hidden = false;
    $("empty").innerHTML = html;
  }

  async function boot() {
    if (standalone) return setup(window.TRACKER_DATA);
    const seed = new URLSearchParams(location.hash.slice(1)).get("seed");
    let saved = [];
    try {
      if (seed) {
        const data = await window.OOT_TRACKERS.get(seed);
        if (data) return setup(data);
      }
      saved = await window.OOT_TRACKERS.list();
    } catch {}
    if (!seed && saved.length) {
      location.hash = `seed=${encodeURIComponent(saved[0].seed)}`;
      return;
    }
    const others = saved.length ? `<p>Trackers saved in this browser:</p><ul>${saved.map(r =>
      `<li><a href="#seed=${encodeURIComponent(r.seed)}">Seed ${esc(r.seed)}</a> <span>${esc(new Date(r.saved).toLocaleString())}</span></li>`).join("")}</ul>` : "";
    showEmpty(`<h2>${seed ? `No tracker for seed ${esc(seed)} in this browser` : "No tracker yet"}</h2>` +
      `<p>Trackers are made on the <a href="./">randomizer page</a>. Load your game there, then make a seed, or put in the seed and settings string you used and pick Tracker only.</p>${others}`);
  }

  window.addEventListener("hashchange", () => { open = null; boot(); });
  boot();
})();
