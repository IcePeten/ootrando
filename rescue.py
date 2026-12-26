"""Makes a rescue link: a page that fixes one player's save when their seed can't be finished because of our mistake.

    py rescue.py --settings settings.txt --seed 491041409 --give bombs --empty Rando_Prog_Bombs_3 --why "..."

--settings is the player's settings string, or a file holding it. --give is an item from starting.ITEMS, or a small key as
the randomizer names it, like Rando_SmallKey_ShadowTemple_2. --empty is the item the player can't get to, as the randomizer names it; its spot is marked as taken, so it can't be had twice. The
values to write are saved in web/rescue/<random number>.json. After the next deploy_site.py the link works.
--number <n> writes a link you already gave out again, under the same number.
--add, with --number, puts this seed on that link next to the seeds already there, for a player with more than one. The
page picks the one their save is from. A seed only the mod is wrong for can leave out --give, and its save is left as it is.
--old-cavern is for seeds made before the Dodongo's Cavern rules were corrected, on December 26, 2026.
--old-pool is for seeds made before the Hookshot, the Song of Time, the floor keys and the Business Scrub Seeds joined the
item pool, on December 20, 2026.
--old-roof is for seeds made before the roof of Impa's house got its rule, on December 17, 2026.
--old-ledges is for seeds made before the Magic Bean, scarecrow and Gerudo Valley rules, fixed late on December 16, 2026.
--old-spots is for seeds made before the spots and rules fixed on December 16, 2026, which moved items in every seed.
--old-crater is for seeds made before the Death Mountain Crater fix of the day before, and takes the old spots with it.
Compare the verification code it prints with the one in the player's log.

The plan also holds the settings and the verification code, so the page can make the player's mod again from their own
game file. It only hands the mod over while the code still matches: after a change that moves items, it says so instead."""
import argparse
import base64
import json
import secrets
import sys
from pathlib import Path

import mmh3

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "web" / "rescue"
LINK = "https://ootrando.com/rescue.html#{0}"
AMMO = {"Item_Bomb": "bombs", "Item_DekuStick": "Deku Sticks", "Item_DekuNut": "Deku Nuts", "Item_DekuSeed": "Deku Seeds",
        "Item_Arrow_Normal": "arrows"}
PROOF = 24
OLD_SWITCHES = ("old_crater", "old_spots", "old_ledges", "old_roof", "old_pool", "old_cavern")


def _h(name):
    return mmh3.hash(name, signed=False)


def read_settings(text):
    path = Path(text)
    if len(text) < 240 and path.exists():
        text = path.read_text(encoding="utf-8")
    text = text.strip().replace("-", "+").replace("_", "/")
    return json.loads(base64.b64decode(text + "=" * (-len(text) % 4)))


def gift(key):
    """What a starting item puts in the save: its counts and its "you have this" flags, as the game itself writes them."""
    import keys
    import starting
    if keys.is_key(key):
        small, area = keys.parse(key)
        if not small:
            raise SystemExit("only small keys can be given, not boss keys")
        return {"text": keys.name(key), "ints": {}, "bools": [], "logic": [keys.token(key)],
                "adds": {_h(f"DungeonInfo.{area}.SmallKeyNum"): 1}}
    item = starting.ITEMS[key]
    ammo = [f"{n} {AMMO[name]}" for name, n in item["pouch"].items() if name in AMMO]
    return {"text": " and ".join([item["label"], *ammo]),
            "ints": {_h(name): n for name, n in starting.pouch_ints(item["pouch"]).items()},
            "bools": [_h(f"IsGet.{name}") for name in item["pouch"]],
            "logic": item["logic"]}


def saved_flags(builder):
    import randomizer
    return {int(e["Hash"]) for e in builder.placement(randomizer.GAMEDATA)["Data"]["Bool"]}


def proof_flags(result, known):
    """Flags this seed's mod adds to a save, spread over the world, so the page can tell a save from another seed. A save
    made with an older version of the mod can miss a few, so the page asks for most of them, not all."""
    import logic
    import pickups
    flags = sorted({h for l in result.locations if l.item in logic.PROGRESSION and l.data["kind"] != "npc"
                    for h in [_h(pickups.spot_flag(l.data["hash"]))] if h in known})
    step = max(1, len(flags) // PROOF)
    return flags[::step][:PROOF]


def judge_by_today(result):
    """An old seed keeps its items, but whether it can be finished is asked of today's rules, and of what the game really
    puts in its shops: every copy of a shelf sells what the one with the lowest hash holds."""
    import logic
    import randomizer
    old_pool = result.settings.pool_before_fix
    if old_pool:
        logic.set_events({name: logic.BASE_EVENTS[name] for name in logic.OLD_EVENTS})
    beaten, _, done = logic.DUNGEONS["DodongoCavern"]
    logic.set_events({beaten: f"({logic.dungeon_entry('DodongoCavern')}) & {done}"})
    spots = {l.data["hash"]: l for l in result.locations if l.data["kind"] != "npc"}
    for l in spots.values():
        l.rule = logic.location_rule(l.data, result.settings.logic, hookshot=not old_pool)
        if logic.check_key(l.data) in logic.GONE_SPOTS:
            l.item = None
    for group in randomizer.ONE_SPOT:
        shelves = [spots[h] for h in sorted(group, key=int) if h in spots and spots[h].data["kind"] == "shop"]
        for l in shelves[1:]:
            l.item = shelves[0].item


def make(options, seed, gives, empties, why=""):
    import options as opts
    import places
    import randomizer
    import savefix_data
    from game import Game

    result = randomizer.generate(opts.settings_from({**options, "seed": str(seed)}))
    code = randomizer.verification_code(result)
    known = saved_flags(randomizer.build_mod(Game(), result))
    spots = [l for l in result.locations if l.item in empties]
    missing = set(empties) - {l.item for l in spots}
    if missing:
        raise SystemExit(f"not in this seed: {', '.join(sorted(missing))}")
    gifts = [gift(k) for k in gives]
    bools = [h for g in gifts for h in g["bools"]]
    if (gives or empties) and not bools:
        raise SystemExit("give at least one item that isn't a key, so the page can tell whether a save has been rescued")
    adds = {}
    for g in gifts:
        for h, n in g.get("adds", {}).items():
            adds[h] = adds.get(h, 0) + n
    emptied = []
    for l in spots:
        flags = [h for h in savefix_data._flags(l.data) if h in known]
        if not flags:
            raise SystemExit(f"{l.name} has no flag in the save, so it can't be emptied")
        bools += flags
        emptied.append({"item": places.item_name(l.item), "spot": l.name})
    plan = {"seed": str(seed), "why": why, "gives": [g["text"] for g in gifts], "empties": emptied,
            "proof": proof_flags(result, known),
            "have": [g["bools"][0] for g in gifts if g["bools"]], "settings": {**options, "seed": str(seed)}, "code": code,
            "ints": {str(h): n for g in gifts for h, n in g["ints"].items()}, "bools": list(dict.fromkeys(bools))}
    if adds:
        plan["adds"] = {str(h): n for h, n in adds.items()}

    start = result.settings.start_state() | {t for g in gifts for t in g["logic"]}
    if result.settings.cavern_before_fix:
        judge_by_today(result)
    for l in spots:
        l.item = None
    state, _ = randomizer.collect(result.locations, start)
    return plan, "Ganon" in state, code


def save(plan, number=None, add=False):
    OUT.mkdir(exist_ok=True)
    while not number:
        number = str(secrets.randbelow(9 * 10 ** 9) + 10 ** 9)
        if (OUT / f"{number}.json").exists():
            number = None
    path = OUT / f"{number}.json"
    if add and path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        plan = {"plans": [*[p for p in old.get("plans", [old]) if p["seed"] != plan["seed"]], plan]}
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    return number


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--settings", required=True)
    p.add_argument("--seed", required=True)
    p.add_argument("--give", nargs="*", default=[])
    p.add_argument("--empty", nargs="*", default=[])
    p.add_argument("--why", default="")
    p.add_argument("--number")
    p.add_argument("--add", action="store_true")
    p.add_argument("--old-crater", action="store_true")
    p.add_argument("--old-spots", action="store_true")
    p.add_argument("--old-ledges", action="store_true")
    p.add_argument("--old-roof", action="store_true")
    p.add_argument("--old-pool", action="store_true")
    p.add_argument("--old-cavern", action="store_true")
    a = p.parse_args()
    if a.add and not a.number:
        p.error("--add needs --number, the link to add this seed to")
    sys.stdout.reconfigure(encoding="utf-8")
    options = {**read_settings(a.settings), **{name: True for name in OLD_SWITCHES if getattr(a, name)}}
    plan, finishable, code = make(options, a.seed, a.give, a.empty, a.why)
    print(f"seed {a.seed}, verification code: {', '.join(code)}")
    print("gives:", "; ".join(plan["gives"]) or "nothing, the save stays as it is")
    for e in plan["empties"]:
        print(f"empties: {e['spot']} ({e['item']})")
    print("can be finished after the rescue:", "yes" if finishable else "NO, the player would still be stuck")
    if not finishable:
        raise SystemExit(1)
    print(LINK.format(save(plan, a.number, a.add)))


if __name__ == "__main__":
    main()
