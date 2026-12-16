(function (root) {
  const HEADER = 0x20;
  const TYPE_COUNT = 33;
  const BOOL = 0;
  const INT = 2;
  const ENUM = 6;

  const STORIES = [
    {
      name: "Zora's Domain story",
      hash: 1539965606,
      steps: [1471695344, 398436934, 3949112793, 240843480, 1871805950, 2336975330, 670458110, 1558058783, 3964422692,
              567736888, 4001791015, 2778000724, 1571736152, 199661577, 37915698, 3260688856, 789500482, 2789504084,
              2227073009, 1275749364],
      labels: ["NotReady", "Ready", "Step01", "Step02", "Step03", "Step03_Impa", "Step04", "Step05", "Step05_01", "Step06",
               "Step07", "Step08", "Step09", "Step10", "Step11", "Step12", "Step13", "Step13_01", "Step14", "Complete"],
      floors: [
        { flag: 3214802046, step: "Step07", why: "You already showed King Zora Ruto's Letter, so he moves aside from Jabu-Jabu again." },
        { flag: 1691584383, step: "Step10", why: "You already met Ruto inside Jabu-Jabu's Belly." },
        { flag: 1743589190, step: "Step12", why: "Ruto already has the Spiritual Stone of Water." },
        { flag: 3270603608, step: "Complete", why: "You already finished Jabu-Jabu's Belly." },
      ],
    },
  ];

  // The Deku Tree story (Get_StoneOfForest) and Saria's farewell (HavePlayedEvent.Dm_Kokiri_0155).
  const DEKU_STORY = 2104978273;
  const DEKU_WARP_NEXT = 3576369172; // GoToWarpPoint: Gohma is beaten and the blue warp hasn't finished
  const DEKU_DONE = 1275749364; // Complete
  const SARIA_FAREWELL = 3616365303;

  // Things the save can't fix by itself, where the player needs to know what to do next. Nothing gets changed.
  // Each text is one string literal so i18n.py picks it up whole and the page can translate it.
  const NOTES = [
    {
      when: (s) => s.enumValue(DEKU_STORY) === DEKU_WARP_NEXT,
      text: "You've beaten Gohma, but the blue warp out of the Deku Tree hasn't finished. If the game froze when you stepped into it, that was a bug in the mod, fixed on December 12, 2026. Your save doesn't need changing. Make your seed again on the randomizer page with the same seed and settings string, put the new mod in place of the old one, and step into the blue warp in Gohma's room. Your items stay in the same places.",
    },
    {
      when: (s) => s.enumValue(DEKU_STORY) === DEKU_DONE && s.boolValue(SARIA_FAREWELL) === false,
      text: "The Deku Tree is done, but Saria hasn't given you her gift yet. If you play with Skip Saria's Farewell off, that's normal: she's waiting on the bridge to Hyrule Field. If you play with it on and your game froze in the blue warp out of the Deku Tree, the gift never reached you. Make your seed again with the same seed and settings string, but turn Skip Saria's Farewell off. Saria will wait on the bridge and give it to you there, and everything else stays in the same place.",
    },
  ];

  function parse(bytes) {
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    if (bytes.byteLength < HEADER || view.getUint32(0, true) !== 0x01020304) {
      throw new Error("This doesn't look like a progress.sav file.");
    }
    const sections = [];
    let cur = -1;
    for (let o = HEADER; o + 8 <= bytes.byteLength; o += 8) {
      const h = view.getUint32(o, true);
      const v = view.getUint32(o + 4, true);
      if (h === 0 && v === cur + 1 && v < TYPE_COUNT) {
        cur = v;
        sections[cur] = new Map();
        if (cur === TYPE_COUNT - 1) break;
        continue;
      }
      if (cur < 0) throw new Error("This save file is damaged or from a different game.");
      sections[cur].set(h, o + 4);
    }
    if (!sections[BOOL] || !sections[ENUM]) throw new Error("This save file is missing its story data.");
    const save = { view, bools: sections[BOOL], ints: sections[INT] || new Map(), enums: sections[ENUM] };
    const read = (map, h) => {
      const at = map.get(h);
      return at === undefined ? undefined : view.getUint32(at, true);
    };
    save.enumValue = (h) => read(save.enums, h);
    save.boolValue = (h) => {
      const v = read(save.bools, h);
      return v === undefined ? undefined : v === 1;
    };
    return save;
  }

  function progress(input, data) {
    const save = parse(new Uint8Array(input));
    const on = (h) => {
      const at = save.bools.get(h);
      return at !== undefined && save.view.getUint32(at, true) === 1;
    };
    const done = [];
    for (const [id, flags] of Object.entries(data.checks)) {
      if (flags.some(on)) done.push(id);
    }
    const items = {};
    for (const [name, value, flag] of data.items) {
      if (on(flag)) items[name] = Math.max(items[name] || 0, value);
    }
    const [tokenName, tokenHash] = data.tokens;
    const tokenAt = save.ints.get(tokenHash);
    if (tokenAt !== undefined) {
      const count = save.view.getInt32(tokenAt, true);
      if (count > 0) items[tokenName] = count;
    }
    return { done, items };
  }

  function fix(input) {
    const bytes = new Uint8Array(input);
    const out = bytes.slice();
    const save = parse(out);
    const changes = [];
    for (const story of STORIES) {
      const at = save.enums.get(story.hash);
      if (at === undefined) continue;
      const now = story.steps.indexOf(save.view.getUint32(at, true));
      let best = null;
      for (const floor of story.floors) {
        const flagAt = save.bools.get(floor.flag);
        if (flagAt === undefined || save.view.getUint32(flagAt, true) !== 1) continue;
        const idx = story.labels.indexOf(floor.step);
        if (!best || idx > best.idx) best = { idx, floor };
      }
      if (best && now >= 0 && now < best.idx) {
        save.view.setUint32(at, story.steps[best.idx], true);
        changes.push({ story: story.name, from: story.labels[now], to: story.labels[best.idx], why: best.floor.why });
      }
    }
    const notes = NOTES.filter((n) => n.when(save)).map((n) => n.text);
    return { bytes: out, changes, notes };
  }

  function trackerKeys(tracker, data) {
    const all = tracker.locations.flatMap((loc) => loc.checks);
    const split = (id) => {
      const m = /^(.*) #(\d+)$/.exec(id);
      return m ? [m[1], Number(m[2])] : [id, 1];
    };
    const counts = {};
    for (const c of all) {
      if (!c.key) {
        const [base] = split(c.id);
        counts[base] = (counts[base] || 0) + 1;
      }
    }
    const out = new Map();
    for (const c of all) {
      if (c.key) {
        out.set(c.id, c.key);
        continue;
      }
      const [base, n] = split(c.id);
      for (const table of data.names) {
        const list = table[base];
        if (list && list.length === counts[base]) {
          out.set(c.id, list[n - 1]);
          break;
        }
      }
    }
    return out;
  }

  const api = { fix, parse, progress, trackerKeys };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.SaveFix = api;
})(this);
