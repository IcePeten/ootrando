"""Builds whole mods with random settings and reads them back. Needs the game's .nup next to this folder.

    py buildtest.py         3 mods (a few minutes)
    py buildtest.py 10      more mods
    py buildtest.py 10 --part=1/4   a quarter of them, to run the four parts side by side

selftest.py checks where items go. This one checks what ends up in the mod: that every shelf sells what the spoiler log
says, that every formula asks about flags that exist and is well formed, that every GameData value has a type the
game reads there, that no map has more markers than it can show and the mod carries the code patch for their floors,
that every event lists the flows it calls (the game freezes when
one is missing), that nobody walks away from an invisible wall only they can open, that adult Link can always go back to his
childhood, that every Great Fairy wakes without Din's Fire, asks for no more than the first wallet holds and gives the
item of the spot at her fountain, that bombs open Dodongo's Cavern, that the running man is there, that a Gold Skulltula
or a cracked rock goes away with its item and not before, that the night's Gold Skulltulas are out by day too when they
should be, that shops sell bombs to anyone with a bomb bag and the Kokiri shop opens whatever shield you wear, that
nothing leaves an invisible wall behind, that the website's folder route asks for every game file the mod is made from, and that the mod puts back
every file an older seed could have left behind (mod_files.py). Mods after the first get random cosmetics and models.
Exits with 1 if anything is wrong."""
import json
import random
import struct
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor"))
sys.path.insert(0, str(ROOT))

import evfl
import zstandard
from evfl.event import ForkEvent, SubFlowEvent

import build_site
import byml
import codepatch
import game
import hints
import keys
import mod
import mod_files
import options as opts
import progressive
import randomizer
import sarc
import selftest
import story
import stuckhelp
from msbt import Msbt

# What a formula's step does with its number, when that number is a flag's name.
NAMES_A_FLAG = (0, 1, 8, 10, 11, 12, 15, 18, 19)


class Recorder(game.Game):
    """The game, remembering which files were read."""

    def __init__(self):
        super().__init__()
        self.seen = set()

    def raw(self, path):
        self.seen.add(path)
        return super().raw(path)


def flowchart(data):
    f = evfl.EventFlow()
    f.read(bytes(data))
    return f.flowchart


def following(event):
    d = event.data
    out = [getattr(d, "nxt", None), getattr(d, "join", None), *getattr(d, "forks", []), *getattr(d, "cases", {}).values()]
    return [x.v for x in out if x is not None and x.v is not None]


def calls(fc, entry, done=None):
    """The other flows an entry point can end up calling."""
    done = set() if done is None else done
    if entry in done:
        return set()
    done.add(entry)
    start = next((e.main_event.v for e in fc.entry_points if e.name == entry), None)
    out, seen, stack = set(), set(), [start] if start else []
    while stack:
        ev = stack.pop()
        if ev.name in seen:
            continue
        seen.add(ev.name)
        name = getattr(ev.data, "res_flowchart_name", None)
        if name:
            out.add(name)
        elif name is not None:
            out |= calls(fc, ev.data.entry_point_name, done)
        stack += following(ev)
    return out


def shelf_problems(g, plain, result):
    if result.settings.spots_before_fix:
        return []  # a rescue link's rebuild from before December 16 keeps the shops as they were, wrong shelves and all
    sells = {int(h): l.item for l in result.locations if l.data["kind"] == "shop" and not l.fixed
             for h in l.data.get("hashes", [l.data["hash"]])}
    found = {int(a["Hash"]): a["Gyaml"] for p in plain if p.endswith(".bcett.byml.zs")
             for a in byml.loads(bytes(plain[p]))[0].get("Actors", []) if int(a.get("Hash", 0)) in sells}
    return [f"shelf {h} holds {found.get(h)} and the log says {item}" for h, item in sells.items() if found.get(h) != item]


def formula_problems(plain):
    data = byml.loads(bytes(plain[randomizer.GAMEDATA]))[0]["Data"]
    known = {int(e["Hash"]) for rows in data.values() for e in rows}
    return [f"formula {int(e['Hash'])} asks about {int(v[1])}, which isn't a flag" for e in data["BoolExp"]
            for v in e["Values"] if int(v[0]) in NAMES_A_FLAG and int(v[1]) not in known]


def _kinds(data):
    def kind(v):
        return "list[" + ",".join(sorted({kind(x) for x in v})) + "]" if isinstance(v, list) else type(v).__name__
    seen = {}
    for section, rows in data.items():
        for e in rows if isinstance(rows, list) else []:
            for field, v in e.items() if isinstance(e, dict) else []:
                seen.setdefault((section, field), set()).add(kind(v))
    return seen


def type_problems(g, plain):
    """A GameData value stored as a number type the game never uses there is skipped without a word: an enum default
    written as a U64 left every quest a setting starts (Skip Child Zelda, Open Zora's Fountain...) at nothing."""
    vanilla = _kinds(byml.loads(g.read(randomizer.GAMEDATA))[0]["Data"])
    return [f"GameData {section}.{field} holds a {k}, which the game never uses there"
            for (section, field), kinds in _kinds(byml.loads(bytes(plain[randomizer.GAMEDATA]))[0]["Data"]).items()
            for k in sorted(kinds - vanilla.get((section, field), set()))]


# How many answers each formula step takes off the stack and puts back. The steps 2 and 16 are the number the step
# before them compares with.
TAKES = {3: 2, 4: 2, 5: 1}
COMPARES_WITH = {1: 2, 11: 2, 12: 2, 15: 16, 18: 16, 19: 16}


HOLDS = 32  # answers the game can hold while it works out a formula; it drops any more (sub_3E29E0)


def shape_problems(g, plain):
    """A formula that doesn't end with exactly one answer fails, and the game reads a failed formula as false."""
    vanilla = {int(e["Hash"]) for e in byml.loads(g.read(randomizer.GAMEDATA))[0]["Data"]["BoolExp"]}
    out = []
    for e in byml.loads(bytes(plain[randomizer.GAMEDATA]))[0]["Data"]["BoolExp"]:
        if int(e["Hash"]) in vanilla:
            continue
        steps = [[int(x) for x in v] for v in e["Values"]]
        depth, most, bad = 0, 0, False
        for i, v in enumerate(steps):
            if v[0] in COMPARES_WITH:
                bad |= i + 1 == len(steps) or steps[i + 1][0] != COMPARES_WITH[v[0]]
            if v[0] in (2, 16):
                continue
            bad |= depth < TAKES.get(v[0], 0)
            depth += 1 - TAKES.get(v[0], 0)
            most = max(most, depth)
        consts = [v for v in e["Values"] if int(v[0]) == 16 and any(isinstance(x, byml.U64) for x in v[1:])]
        if bad or depth != 1 or consts or most > HOLDS:
            out.append(f"formula {int(e['Hash'])} is malformed: {steps}")
    return out


def marker_problems(builder):
    """The map has room for 10 shop-like icons in an area, all floors together; past that they hide each other. And
    without the code patch a dungeon's markers show on all of its floors."""
    params = byml.loads(bytes(builder.plain[randomizer.MAP_PARAM]))[0] if randomizer.MAP_PARAM in builder.plain else {}
    out = [f"the map of {area} has {n} markers and shop icons, more than its {randomizer.MAP_ICON_ROOM}"
           for area, a in params.items() if isinstance(a, dict)
           for n in [randomizer._own_icons(a)] if n > randomizer.MAP_ICON_ROOM]
    if builder.outside.get(codepatch.PATH) != codepatch.ips():
        out.append(f"the mod has no {codepatch.PATH}")
    return out


def fairy_problems(g, result, plain):
    """Every Great Fairy wakes without Din's Fire, asks for no more than the first wallet holds, and gives the item of
    the spot at her own fountain (the castle and summit scenes are the other way round from their names)."""
    from evfl.event import SwitchEvent

    def read(path):
        return plain.get(path) or g.read(path)

    out = []
    for ev in flowchart(read(randomizer.TRIFORCE_FLOW)).events:
        d = ev.data
        if isinstance(d, SwitchEvent) and d.actor_query.v.v == "EventQueryFairyFountainSelectSpecialAbility":
            for case in d.cases.values():
                params = dict(case.v.data.params.data) if getattr(case.v.data, "params", None) else {}
                waits = "a Great Fairy still waits for Din's Fire"
                if str(params.get("GameDataName")) == "IsGet.Item_DinFire" and waits not in out:
                    out.append(waits)
    given = {}
    for name in randomizer.FAIRY_FLOWS:
        given[name] = set()
        for ev in flowchart(read(f"Event/EventFlow/{name}.bfevfl.zs")).events:
            d = ev.data
            params = dict(d.params.data) if getattr(d, "params", None) else {}
            value = params.get("Value")
            value = getattr(value, "v", value)
            if isinstance(d, SwitchEvent) and d.actor_query.v.v == "EventQueryHasRuppe" and value > randomizer.FIRST_WALLET:
                out.append(f"{name} asks for {value} rupees")
            item = getattr(params.get("ActorName"), "v", params.get("ActorName"))
            if isinstance(d, SubFlowEvent) and item:
                given[name].add(str(item))
    for loc in result.locations:
        npc = loc.data.get("npc") or {}
        if npc.get("flow") in given and not progressive.chain_of(loc.item) and loc.item not in given[npc["flow"]]:
            out.append(f"{npc['flow']} doesn't give {npc['id']}'s {loc.item} (it gives {sorted(given[npc['flow']])})")
    return out


def event_problems(g, plain):
    def read(path):
        return plain.get(path) or g.read(path)

    listed = {r["__RowId"]: set(map(str, r.get("SubFlowList") or [])) for r in byml.loads(bytes(read(keys.ANALYZED_TABLE)))[0]}
    flows = {p.rsplit("/", 1)[1].removesuffix(".bfevfl.zs"): flowchart(d) for p, d in plain.items()
             if p.startswith("Event/EventFlow/")}
    out = []
    for r in byml.loads(bytes(read(keys.EVENT_TABLE)))[0]:
        name = (r.get("FlowchartFileName") or "").rsplit("/", 1)[-1].removesuffix(".evfc")
        fc = flows.get(name)
        if fc is None or not r.get("EntryPointName") or r["__RowId"] not in listed:
            continue
        missing = calls(fc, r["EntryPointName"]) - listed[r["__RowId"]]
        if missing:
            out.append(f"event {r['__RowId']} doesn't list {', '.join(sorted(missing))}")
    return out


def guard_problems(plain):
    data = byml.loads(bytes(plain[randomizer.GAMEDATA]))[0]["Data"]
    formulas = {int(e["Hash"]) for e in data["BoolExp"]}
    out = []
    for who, (name, _) in story.GUARDS.items():
        leaves = [str(p["ConditionFlag"]) for p in byml.loads(bytes(plain[story.guard_schedule(who)]))[0]["ConditionalSchedule"]]
        if story.MET_ZELDA in leaves or name not in leaves or story.h(name) not in formulas:
            out.append(f"{who} leaves while the wall is still there")
    return out


def pedestal_problems(plain):
    data = byml.loads(bytes(plain[randomizer.GAMEDATA]))[0]["Data"]
    logic_file = bytes(plain[story.PEDESTAL_LOGIC])
    ready = story.PEDESTAL_READY.encode() in logic_file and story.PEDESTAL_WAITS.encode() not in logic_file
    out = []
    if not ready or story.h(story.PEDESTAL_READY) not in {int(e["Hash"]) for e in data["BoolExp"]}:
        out.append("adult Link can't go back to his childhood before the Forest Temple")
    fc = flowchart(plain[f"Event/EventFlow/{story.RETURN_FLOW}.bfevfl.zs"])
    swap = next(ev for ev in fc.events if getattr(ev.data, "entry_point_name", None) == story.ERA_SWAP)
    if not swap.data.nxt.v.name.startswith("Rando_ChildsSword"):
        out.append("child Link can come back with a sword that isn't his")
    return out


def opened_problems(g, builder):
    """Bombs hurt the boulder in front of Dodongo's Cavern, and the running man doesn't wait for a step of the story."""
    import pickups
    from ainb import AINB
    out = []
    files = pickups._pack_files(g, builder, story.CAVERN_BOULDER)
    comps = byml.loads(files[f"Actor/{story.CAVERN_BOULDER}.engine__actor__ActorParam.bgyml"])[0]["Components"]
    row = next(r for r in byml.loads(bytes(builder.plain[pickups.TABLES["GameActorInfo"]]))[0]
               if r["__RowId"] == story.CAVERN_BOULDER)
    if not row.get("MaxLife") or any(pickups._work_to_file(comps.get(k, "")) not in files for k in story.BREAKABLE_PARTS):
        out.append("bombs don't hurt the boulder in front of Dodongo's Cavern")
    nodes = AINB.from_binary(bytes(builder.plain[story.RUNNER_LOGIC])).nodes
    both = next(n for n in nodes if n.name == "OperateAND").params.bool_inputs
    if len({(s.src_node_index, s.src_output_index) for p in both if p.name == "BoolMulti" for s in p.source}) != 1:
        out.append("the running man still waits for the Spiritual Stones")
    return out


def night_problems(plain, result):
    """With Gold Skulltulas Any Time on, no spider crawls away at dawn and nothing deletes one by day."""
    from ainb import AINB
    if not result.settings.skulltulas_anytime:
        return []
    out = [f"a Gold Skulltula in {p} still leaves at dawn" for p in plain if p.endswith(".bcett.byml.zs")
           and any(randomizer.NIGHT_SKULLTULA in (a.get("Dynamic") or {}) for a in byml.loads(bytes(plain[p]))[0].get("Actors", []))]
    spider = next(n for n in AINB.from_binary(bytes(plain[randomizer.NIGHT_LOGIC])).nodes if n.name == randomizer.SPIDER_NODE)
    delete = next(p for p in spider.params.bool_inputs if p.name == "Logic_Delete")
    if isinstance(delete.source, list) or delete.source.src_node_index != -1 or delete.default_value \
            or not delete.source.flags.is_use_default() or spider.queries or spider.generic_plugs:
        out.append("the night Gold Skulltulas are still deleted by day")
    return out


def shop_problems(plain, result):
    """With Shop Bombs With the Bag on, only the bag decides if a shop sells bombs. And the Kokiri shopkeeper opens his
    shop to anyone who has a Deku Shield, on their back or not, and replaces a lost one."""
    out = []
    if result.settings.shop_bombs_with_bag:
        events = {ev.name: ev.data for ev in flowchart(plain[f"Event/EventFlow/{story.SHOP_FLOW}.bfevfl.zs"]).events}
        if any(str(events[e].params.data["GameDataName"]) != story.HAS_BOMB_BAG for e in story.BOMB_CHECKS):
            out.append("shops still keep their bombs until the Goron's Ruby")
    fc = flowchart(plain[f"Event/EventFlow/{story.KEEPER}.bfevfl.zs"])
    check = next(ev for ev in fc.events if ev.name == story.KEEPER_CHECK).data
    entry = next(e.name for e in fc.entry_points if e.main_event.v.name == story.KEEPER_CHECK)
    after = next(ev for ev in fc.events if getattr(ev.data, "entry_point_name", None) == entry).data.cases

    def reached(start):
        seen, stack = {}, [start]
        while stack:
            ev = stack.pop()
            if ev.name not in seen:
                seen[ev.name] = ev
                stack += following(ev)
                if type(ev.data).__name__ == "ReturnEvent" and ev.data.value in after:
                    stack.append(after[ev.data.value].v)
        return [getattr(ev.data, "entry_point_name", None) for ev in seen.values()]
    asks = check.actor_query.v.v == progressive.POUCH_QUERY and str(check.params.data["Actor"]) == story.DEKU_SHIELD
    if not asks or "Choices" not in reached(check.cases[0].v) or "GetInEvent_Mask" in reached(check.cases[0].v) \
            or "GetInEvent_Mask" not in reached(check.cases[1].v):
        out.append("the Kokiri shopkeeper keeps his shop shut unless a Deku Shield is on your back")
    return out


def return_problems(plain, result):
    """What's inside a Gold Skulltula or a cracked rock can't be lost: it comes back until its item is taken."""
    import logic
    import pickups
    if not result.settings.spot_flags:
        return []
    known = {int(e["Hash"]) for rows in byml.loads(bytes(plain[randomizer.GAMEDATA]))[0]["Data"].values() for e in rows}
    placed = {}
    for p in plain:
        if p.endswith(".bcett.byml.zs"):
            for a in byml.loads(bytes(plain[p]))[0].get("Actors", []):
                drop = str((a.get("Dynamic") or {}).get("Drop__DropActor", ""))
                if drop.startswith(pickups.SPOT_PREFIX):
                    placed.setdefault(int(drop[len(pickups.SPOT_PREFIX):], 16), []).append((p, a))
    out = []
    for loc in result.locations:
        if loc.fixed or loc.data["kind"] == "npc":
            continue
        key = logic.check_key(loc.data)
        found = placed.get(int(loc.data["hash"]), [])
        if loc.data["kind"] == "skulltula" and loc.item != randomizer.TOKEN and not loc.item.startswith("Enemy_") \
                and loc.item != pickups.RUPOOR:
            if not found or any(story.h(str((a.get("Presence") or {}).get("FlagName"))) not in known for _, a in found):
                out.append(f"the Gold Skulltula at {key} doesn't go away with its {loc.item}")
        for p, a in found:
            if "_BrokenRock_A_0" in a["Gyaml"] and "_Static" not in p \
                    and (not a["Gyaml"].startswith("Obj_Rando_") or "Presence" not in a):
                out.append(f"the cracked rock at {key} can lose its {loc.item}")
        if key in logic.WIRED_ROCKS and not result.settings.cavern_before_fix \
                and (loc.item in randomizer.TRACKED or not randomizer.recoverable(loc.item)):
            out.append(f"the cracked rock at {key} can lose its {loc.item}")
    return out


def wall_problems(g, plain):
    """Every object with a shape in its area's baked collision is still there under its own number. The game takes the
    shape away with the object it belongs to, so without one it stays as an invisible wall.

    A row of the collision's list: the object's number, its SRTHash, 12 empty bytes, its first and last shape (-1: none)."""
    out, baked = [], {}
    for p in sorted(plain):
        if not p.endswith(".bcett.byml.zs"):
            continue
        _, area, name = p.split("/")
        world = name.split(".")[0].rsplit("_", 1)[0]  # GoronCity_Child_Dynamic: GoronCity_Child
        now = {int(a["Hash"]) for a in byml.loads(bytes(plain[p]))[0].get("Actors", [])}
        gone = [a for a in byml.loads(g.read(p))[0].get("Actors", []) if int(a["Hash"]) not in now]
        if gone and world not in baked:
            baked[world] = [bytes(g.read(f)) for f in g.glob(f"Phive/StaticCompoundBody/{area}/{world}_X*.bphsc.zs")]
        for a in gone:
            row = struct.pack("<QI12x", int(a["Hash"]), int(a.get("SRTHash", 0)))
            for data in baked[world]:
                at = data.find(row)
                if at >= 0 and struct.unpack_from("<i", data, at + len(row))[0] >= 0:
                    out.append(f"{a['Gyaml']} {int(a['Hash'])} in {name} leaves an invisible wall")
    return out


def pot_problems(g, plain, result):
    """Dungeon Pot Traps puts each of its traps in the pot it's meant for, and leaves every other pot outside the item
    pool as the game has it. A pot it uses is never one with ammo, magic or a fairy, nor one a puzzle knows."""
    out, traps = [], randomizer.pot_traps(result.settings)
    if traps if result.settings.pot_traps == "off" else not traps and result.settings.pot_traps != "5":  # 5% can miss
        out.append(f"Dungeon Pot Traps is {result.settings.pot_traps} and makes {len(traps)} traps")
    pool = {int(h) for d in randomizer.load_locations() if d["kind"] != "npc" for h in d.get("hashes", [d["hash"]])}
    if pool & {h for pots in randomizer.TRAP_POTS.values() for h in pots["dry"] + pots["wet"]}:
        out.append("a pot in data/trap_pots.json is an item spot too: run py research/trap_pots.py")
    drops = lambda a: {k: v for k, v in (a.get("Dynamic") or {}).items() if k.startswith("Drop")}
    placed = {}
    for p in g.glob("Banc/*/*.bcett.byml.zs"):
        if p not in plain:
            continue
        root = byml.loads(g.read(p))[0]
        before = {int(a["Hash"]): a for a in root.get("Actors", []) if a["Gyaml"].startswith("Obj_Pot")}
        if not before:
            continue
        puzzles = {int(r.get("Reference", 0)) for group in root.get("AiGroups", []) for r in group.get("References", [])}
        for a in byml.loads(bytes(plain[p]))[0]["Actors"]:
            key = int(a["Hash"])
            if key not in before or key in pool:
                continue
            old, now = drops(before[key]), drops(a)
            if key in traps:
                placed[key] = now
                if key in puzzles or old not in ({}, {"Drop__DropTable": "DropTable_Obj_Heart"}):
                    out.append(f"the pot {key} in {p} shouldn't take a trap")
            elif now != old:
                out.append(f"the pot {key} in {p} holds {now} instead of {old}")
    out += [f"the pot {key} holds {placed.get(key)} instead of {trap}" for key, trap in traps.items()
            if placed.get(key) != {"Drop__DropActor": trap}]
    return out


def help_problems(g, builder, result):
    """Every message and answer Item Help's flowchart names is in the mod's text."""
    if not result.settings.help_button:
        return []
    have = {}
    for path in randomizer.text_archives(g):
        m = Msbt(bytes(sarc.Sarc(bytes(builder.plain[path])).get_file(keys.MSBT).data))
        have[path] = set(m.labels)
    named = set()
    unpack = zstandard.ZstdDecompressor(dict_data=g.dictionary_for(stuckhelp.FLOW)).decompressobj()
    for ev in flowchart(unpack.decompress(builder.files[stuckhelp.FLOW])).events:
        params = getattr(ev.data, "params", None)
        if params and "MessageId" in params.data:
            named.add(params.data["MessageId"].rpartition(":")[2])
            named |= {f"{params.data[f'ChoiceLabel{k}']:04d}" for k in range(1, 5) if params.data[f"ChoiceLabel{k}"]}
    return [f"Item Help's message {label} isn't in {path}" for path, labels in have.items()
            for label in sorted(named - labels)]


def folder_problems(g):
    needed = set(json.loads((ROOT / "data" / "romfs_needed.json").read_text())["files"])
    dirs = {*build_site.FOLDER_DIRS}
    return [f"the folder route doesn't ask for {p}" for p in sorted(g.seen)
            if p not in needed and p.rsplit("/", 1)[0] not in dirs]


def cover_problems(g, builder):
    """A file this mod replaces that a later seed couldn't put back, or one an older seed could leave that this one
    doesn't put back."""
    listed = set(mod.covered())
    out = [f"{p} isn't in data/mod_files.json, so run py mod_files.py" for p in builder.replaced if p not in listed]
    out += [f"{p} is missing, so an older seed's copy would stay" for p in sorted(listed)
            if p in g.files and p not in builder.files]
    return out


def main():
    count = int(next((a for a in sys.argv[1:] if a.isdigit()), 3))
    rng = random.Random(20261216)
    g = Recorder()
    failures = 0
    mine = selftest.part()
    for n in range(count):
        o = opts.defaults() if n == 0 else selftest.random_options(rng)
        o["seed"] = o.get("seed") or "1"
        if n:
            o["cosmetics"] = mod_files.random_looks(rng)
        if not mine(n):
            continue
        try:
            result = randomizer.generate(opts.settings_from(o))
            builder = randomizer.build_mod(g, result, lambda text: None)
            builder.finish()
            wrong = folder_problems(g)  # before the checks below read files of their own
            wrong += cover_problems(g, builder)
            wrong += shelf_problems(g, builder.plain, result) + formula_problems(builder.plain)
            wrong += type_problems(g, builder.plain) + shape_problems(g, builder.plain) + marker_problems(builder)
            wrong += event_problems(g, builder.plain) + guard_problems(builder.plain) + pedestal_problems(builder.plain)
            wrong += fairy_problems(g, result, builder.plain)
            wrong += opened_problems(g, builder) + return_problems(builder.plain, result)
            wrong += night_problems(builder.plain, result) + shop_problems(builder.plain, result)
            wrong += wall_problems(g, builder.plain) + pot_problems(g, builder.plain, result)
            wrong += help_problems(g, builder, result)
            if n == 0 and hints.stones(g) != hints.stones(None):
                # The Spoiler Log page places hints from the saved list: it must be the game's.
                wrong.append("data/gossip_stones.json doesn't match the game's Gossip Stones: run py hints.py")
            g.seen.clear()
        except Exception:
            wrong = ["crashed: " + traceback.format_exc(limit=-3)]
        failures += bool(wrong)
        print(f"mod {n + 1}/{count}, seed {o['seed']}: {'fine' if not wrong else f'{len(wrong)} problem(s)'}", flush=True)
        for text in wrong[:10]:
            print(f"  {text}")
    print("All good." if not failures else f"{failures} mod(s) with problems.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())