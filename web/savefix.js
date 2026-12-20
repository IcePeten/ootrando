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
    {
      name: "Forest Temple story",
      hash: 2841849034,
      steps: [1471695344, 398436934, 3949112793, 240843480, 1871805950, 670458110, 1558058783, 567736888, 1081691304,
              662633832, 3813177046, 4030607474, 4001791015, 2778000724, 1571736152, 1275749364],
      labels: ["NotReady", "Ready", "Step01", "Step02", "Step03", "Step04", "Step05", "Step06", "Step06_1_0", "Step06_1_1",
               "Step06_1_2", "Step06_2", "Step07", "Step08", "Step09", "Complete"],
      floors: [ // HavePlayedEvent.Dm_Kokiri_0158, the scene where the sprout pops up
        { flag: 1249081019, step: "Complete", why: "You already finished the Forest Temple, so the Deku Tree Sprout is back in Kokiri Forest." },
      ],
    },
  ];

  // Quests that only go wrong when you play them out of order: the steps each one can be stuck on.
  const SAGES = 3577013; // AllSage
  const SAGES_OPEN = [3949112793, 223777310, 2943821963, 1414068128, 735969869, 2481051607, 1439316577]; // Step01 to Step01_02
  const SAGES_LAST = 240843480; // Step02: Zelda waits in the Temple of Time
  const AWAKE_SPIRIT = 4173156483, AWAKE_SHADOW = 3190121437; // HavePlayedEvent.Dm_Awake_...
  const CASTLE = 3683238313; // Goto_HyruleCastle
  const TALON_WOKE = 3117930249; // HavePlayedEvent.Dm_HrlCastle_0020
  const TALON_GONE = 670458110; // Step04: the way to Zelda is free
  const ZELDA = 931730378; // DoorOfTime
  const ZELDA_UNMET = [1471695344, 398436934, 3949112793]; // NotReady, Ready, Step01
  const ZELDA_WAITS = [240843480, 3649348702, 941032022, 3039382493]; // Step02 to Step2_2: she waits for the stones
  const ZELDA_FLEES = 1871805950; // Step03
  const GOT_SONG = 1558058783, DOOR_OPENED = 567736888; // Step05, Step06
  const ZELDA_STEPS = [...ZELDA_UNMET, ...ZELDA_WAITS, ZELDA_FLEES, 670458110, GOT_SONG, DOOR_OPENED, 1275749364]; // with Step04, Complete
  const MET_ZELDA = 3834875150; // HavePlayedEvent.HyruleCastle_Goto_HyruleCastle_MeetZelda: it finishes the castle quest
  const ESCAPED = 3764822180; // HavePlayedEvent.HyruleField_DoorOfTime_Escape
  const STONES = [268612710, 1539965606]; // Get_StoneOfFire, Get_StoneOfWater
  const BRIDGE_SHUT = 1732231306; // IsHyruleFieldBridgeClose
  const TIME_DOOR = 1920740541; // Market_Child_TimeTempleDoor_Opened
  const MIDO_WALL = 1345285354, BRIDGE_WALL = 3856422516; // KokiriForest_Npc_Kokiri_..._Blocker
  const COMPLETE = 1275749364;

  // What a save can be stuck on: when that's so, what to write (flags and quest steps), and why.
  const REPAIRS = [
    {
      // Market_Item_Bottle_TutorialEvent: _Cleared is on, but not the two flags that keep the shop owner calm.
      when: (s) => s.boolValue(1298325109) === true,
      flags: { 1619593462: true, 2432472193: true },
      why: "The potion shop owner in the Market already gave you his item, so he's calm now and you can shop there.",
    },
    {
      // The Forest Temple or the Prelude of Light, done last, set the sages' quest back.
      when: (s) => SAGES_OPEN.includes(s.enumValue(SAGES)) && s.boolValue(AWAKE_SPIRIT) === true && s.boolValue(AWAKE_SHADOW) === true,
      steps: { [SAGES]: SAGES_LAST },
      why: "You've finished the Shadow and Spirit Temples, so Zelda waits in the Temple of Time again to give you her gift.",
    },
    {
      // Skip Zelda marks the meeting as seen and starts the castle quest finished and Zelda's at Step02. Until December
      // 20, 2026 the mod wrote those starting steps as U64s, which the game skips, so the castle quest started over (and
      // could never finish, its scenes being marked as seen) and Zelda's never began (no step at all).
      when: (s) => s.boolValue(MET_ZELDA) === true && s.enums.has(CASTLE) && s.enums.has(ZELDA)
        && (s.enumValue(CASTLE) !== COMPLETE || !ZELDA_STEPS.includes(s.enumValue(ZELDA)))
        && s.boolValue(ESCAPED) !== true,
      steps: (s) => ({
        [CASTLE]: COMPLETE,
        [ZELDA]: ZELDA_STEPS.includes(s.enumValue(ZELDA)) ? s.enumValue(ZELDA)
          : STONES.every((q) => s.enumValue(q) === COMPLETE) ? ZELDA_FLEES : ZELDA_WAITS[0],
      }),
      why: "Skip Child Zelda didn't take in your mod: the castle visit started over from the beginning and Zelda's quest never began, while the scenes that move them on already counted as seen. So her escape could never happen. Both are back in place: once you have the stones, her escape waits for you at the drawbridge in Hyrule Field.",
    },
    {
      // Leaving the Deku Tree after waking Talon set the castle quest back.
      when: (s) => s.boolValue(TALON_WOKE) === true && ![TALON_GONE, COMPLETE].includes(s.enumValue(CASTLE)),
      steps: { [CASTLE]: TALON_GONE },
      why: "Talon already woke up and left the castle, so you can get to Zelda again.",
    },
    {
      // Both stones before meeting Zelda: the drawbridge shut, and only her escape opens it.
      when: (s) => s.boolValue(BRIDGE_SHUT) === true && ZELDA_UNMET.includes(s.enumValue(ZELDA)),
      flags: { [BRIDGE_SHUT]: false },
      why: "The drawbridge to the Market had closed for good because you got the stones before you met Zelda. It's open again. After you've met her, run your save through here once more, so her escape can happen.",
    },
    {
      when: (s) => ZELDA_WAITS.includes(s.enumValue(ZELDA)) && STONES.every((q) => s.enumValue(q) === COMPLETE),
      steps: { [ZELDA]: ZELDA_FLEES },
      why: "You have the stones and you've met Zelda, so her escape now waits for you at the drawbridge in Hyrule Field.",
    },
    {
      // The Door of Time was open from the start, so there was no song to play at it, and the sword waited for that.
      when: (s) => s.enumValue(ZELDA) === GOT_SONG && s.boolValue(TIME_DOOR) === true,
      steps: { [ZELDA]: DOOR_OPENED },
      why: "The Door of Time is already open, so you can pull the Master Sword now.",
    },
    {
      // Mido and the guard leave after Zelda, and only talking to them took their invisible walls away.
      when: (s) => s.enumValue(CASTLE) === COMPLETE,
      flags: { [MIDO_WALL]: false, [BRIDGE_WALL]: false },
      why: "You've already met Zelda, so Mido and the guard at the bridge let you through. The invisible walls in Kokiri Forest are gone.",
    },
  ];

  // Each bag holds so much ammo (PouchContentMaxNum), which the game only sets when you pick the bag up. A bag that a
  // rescue or the starting items put in the save came without it, and the first time the ammo changed, it dropped to 0.
  // bags: IsGet flag and size. ammo: how many you have, and the flag it needs to be filled up again.
  const ROOMS = [
    { max: 3880997003, bags: [[2789154349, 20], [2999220442, 30], [2525649529, 40]], ammo: [[3676032335], [3749466490, 1521785998]] }, // bombs, Bombchus
    { max: 2928461634, bags: [[1217175998, 30], [3872216530, 40], [3060396069, 50]], ammo: [[1605236732]] }, // Deku Seeds
    { max: 1099806609, bags: [[173344049, 30], [2642878978, 40], [563632905, 50]], ammo: [[1368311627]] }, // arrows
    { max: 1165366960, bags: [[3726870996, 10], [3421504640, 20], [2702126543, 30]], ammo: [[3108586513]] }, // Deku Sticks
    { max: 1935343863, bags: [[737007662, 20], [2517115099, 30], [2589831350, 40]], ammo: [[4077756244]] }, // Deku Nuts
  ];
  const ROOM_WHY = "One of your bags had no room in it, so your ammo dropped to 0 as soon as you used any. It holds the normal amount now, and it's full again.";
  const WALLET = { max: 3758164560, bags: [[3509980648, 500], [3036877200, 1000]], ammo: [] };
  const WALLET_WHY = "Your bigger wallet only held as much as the small one. It holds the normal amount now.";

  // The Deku Tree story (Get_StoneOfForest) and Saria's farewell (HavePlayedEvent.Dm_Kokiri_0155).
  const DEKU_STORY = 2104978273;
  const DEKU_WARP_NEXT = 3576369172; // GoToWarpPoint: Gohma is beaten and the blue warp hasn't finished
  const DEKU_DONE = 1275749364; // Complete
  const SARIA_FAREWELL = 3616365303;

  const IS_CHILD = 3466731731; // Sequence_IsChildhood
  const FOREST_STORY = 2841849034; // SageOfForest

  // Things the save can't fix by itself, where the player needs to know what to do next. Nothing gets changed.
  // Each text is one string literal so i18n.py picks it up whole and the page can translate it.
  const NOTES = [
    {
      when: (s) => s.enumValue(DEKU_STORY) === DEKU_WARP_NEXT,
      text: "You've beaten Gohma, but the blue warp out of the Deku Tree hasn't finished. If the game froze when you stepped into it, that was a bug in the mod, fixed on December 12, 2026. Your save doesn't need changing. Make your seed again on the randomizer page with the same seed and settings string, put the new mod in place of the old one, and step into the blue warp in Gohma's room. Making your seed again now also moves items you haven't found, so you could miss one you need. A new seed is safer.",
    },
    {
      when: (s) => s.enumValue(DEKU_STORY) === DEKU_DONE && s.boolValue(SARIA_FAREWELL) === false,
      text: "The Deku Tree is done, but Saria hasn't given you her gift yet. If you play with Skip Saria's Farewell off, that's normal: she's waiting on the bridge to Hyrule Field. If you play with it on and your game froze in the blue warp out of the Deku Tree, the gift never reached you. Make your seed again with the same seed and settings string, but turn Skip Saria's Farewell off. Saria will wait on the bridge and give it to you there. Making your seed again now also moves items you haven't found, so you could miss one you need. A new seed is safer.",
    },
    {
      when: (s) => s.enumValue(ZELDA) === COMPLETE && s.boolValue(ESCAPED) === false,
      text: "You pulled the Master Sword before Zelda fled from the castle, so her escape never came and you can't get the two gifts in the moat. That's fixed in new seeds. If one of those gifts holds something you still need, let us know with your seed and settings string.",
    },
    {
      // The pedestal's sword only came back with the Forest Temple. That's in the game's files, so a save can't change it.
      when: (s) => s.boolValue(IS_CHILD) === false && ![undefined, COMPLETE].includes(s.enumValue(FOREST_STORY)),
      text: "You're an adult and the Forest Temple isn't done yet. If there's no sword in the pedestal in the Temple of Time, you can't go back to being a child, and your seed may need that. This was in the mod and is fixed since December 17, 2026, so your save doesn't need changing. Make your seed again with the same seed and settings string. If the verification code is the same as in your spoiler log, put the new mod in place of the old one and keep your save. If it's different, keep the mod you have and send us your seed and settings string.",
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

  // Everything the fixer knows how to put right, written into an open save. Returns what it changed.
  function repair(save) {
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
    for (const r of REPAIRS) {
      if (!r.when(save)) continue;
      const flags = Object.entries(r.flags || {}).filter(([h, on]) => save.boolValue(Number(h)) === !on);
      const table = typeof r.steps === "function" ? r.steps(save) : r.steps || {};
      const steps = Object.entries(table).filter(([h, step]) => save.enums.has(Number(h)) && save.enumValue(Number(h)) !== step);
      if (!flags.length && !steps.length) continue;
      for (const [h, on] of flags) save.view.setUint32(save.bools.get(Number(h)), on ? 1 : 0, true);
      for (const [h, step] of steps) save.view.setUint32(save.enums.get(Number(h)), step, true);
      changes.push({ why: r.why });
    }
    if (ROOMS.filter((room) => makeRoom(save, room)).length) changes.push({ why: ROOM_WHY });
    if (makeRoom(save, WALLET)) changes.push({ why: WALLET_WHY });
    return changes;
  }

  function makeRoom(save, { max, bags, ammo }) {
    const at = save.ints.get(max);
    const size = Math.max(0, ...bags.filter(([got]) => save.boolValue(got)).map(([, n]) => n));
    if (at === undefined || save.view.getInt32(at, true) >= size) return false;
    save.view.setInt32(at, size, true);
    for (const [count, got] of ammo) {
      if (save.ints.has(count) && (!got || save.boolValue(got))) save.view.setInt32(save.ints.get(count), size, true);
    }
    return true;
  }

  const notesFor = (save) => NOTES.filter((n) => n.when(save)).map((n) => n.text);

  function fix(input) {
    const out = new Uint8Array(input).slice();
    const save = parse(out);
    const changes = repair(save);
    return { bytes: out, changes, notes: notesFor(save) };
  }

  // One player's rescue (rescue.py makes the plan): gives items and marks the spots they were stuck in as taken, with
  // the same values the game writes when you pick them up. Everything the Save Fixer fixes gets fixed along with it.
  // A plan that gives nothing is for a seed whose save was fine and only needed its mod made again. "match" says how
  // much of the plan's proof the save has, so a link with several seeds can pick the one the save is from.
  function rescue(input, plan) {
    const bytes = new Uint8Array(input).slice();
    const save = parse(bytes);
    const numbers = (table) => Object.entries(table || {}).map(([h, n]) => [Number(h), n]);
    const ints = numbers(plan.ints);
    const adds = numbers(plan.adds);
    const match = plan.proof.filter((h) => save.bools.has(h)).length / Math.max(1, plan.proof.length);
    const known = match >= 0.75 && plan.bools.every((h) => save.bools.has(h))
      && [...ints, ...adds].every(([h]) => save.ints.has(h));
    if (!known) return { status: "other-seed", match };
    const changes = repair(save);
    if (!plan.have.length || plan.have.some((h) => save.boolValue(h))) return { status: "has-it", bytes, changes, match };
    for (const [h, n] of ints) {
      const at = save.ints.get(h);
      save.view.setInt32(at, Math.max(n, save.view.getInt32(at, true)), true);
    }
    for (const [h, n] of adds) {
      const at = save.ints.get(h);
      save.view.setInt32(at, save.view.getInt32(at, true) + n, true);
    }
    for (const h of plan.bools) save.view.setUint32(save.bools.get(h), 1, true);
    return { status: "fixed", bytes, changes, match };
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

  const api = { fix, parse, progress, rescue, trackerKeys };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.SaveFix = api;
})(this);
