"""Quick checks to run before building the site. Needs no game files.

    py selftest.py          60 random setting combos (about a minute)
    py selftest.py 300      more combos

For each combo it checks that the seed generates, can be beaten (unless No Logic), comes out the same twice, has
working hints, a spoiler log with its verification code, no starting item also lying around the world, and no spot that
the game holds twice or takes away. It also feeds in damaged settings strings, and compares seeds made under two
different Python hash seeds, because players on different machines must get the same game from the same seed. Exits
with 1 if anything is wrong.

research/fuzz_settings.py goes wider on generation alone. This one covers what happens after it. buildtest.py makes whole
mods and reads them back, which needs the game.
"""
import hashlib
import json
import os
import random
import subprocess
import sys
import traceback
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor"))
sys.path.insert(0, str(ROOT))

import gametext
import hints
import howto
import logic
import options as opts
import randomizer
import starting

CHOICES = {
    "logic": ["safe", "relaxed", "none"], "open_forest": ["open", "closed_deku", "closed"],
    "kakariko_gate": ["closed", "open"], "door_of_time": ["closed", "open"], "zora_fountain": ["closed", "open"],
    "gerudo_fortress": ["vanilla", "fast", "open"], "bridge": ["vanilla", "open"], "ganon_boss_key": ["vanilla", "start"],
    "trials": ["0", "1", "2", "3", "4", "5", "6"], "tokens": ["off", "dungeons", "overworld", "all"],
    "small_keys": ["vanilla", "anywhere", "keysy"], "boss_keys": ["vanilla", "dungeon", "anywhere", "start"],
    "traps": ["off", "5", "10", "20", "30", "40", "50"], "item_pool": ["balanced", "plentiful", "scarce"],
    "chest_size": ["match", "small", "vanilla"], "hints": ["balanced", "strong", "very_strong", "off"],
    "pot_traps": ["off", "5", "10", "20", "30", "40", "50"],
}
DAMAGED = [
    {"trials": "abc", "starting_items": None, "logic": ["x"], "hints": [1], "seed": "12"},
    {"open_forest": ["x"], "cosmetics": "red", "traps": {"a": 1}, "seed": "²³"},
    {"starting_items": [1, None, {"a": 1}, "hammer"], "trials": 99, "seed": "１２３"},
    {"bridge": None, "pot_traps": 50, "small_keys": 5, "boss_keys": [], "item_pool": "huge", "seed": None},
]


# How rescue links make an older seed again.
OLD_SEEDS = ("old_crater", "old_spots", "old_ledges", "old_roof", "old_pool", "old_cavern")
TOGGLES = sorted(k for k, v in opts.defaults().items() if isinstance(v, bool) and k not in OLD_SEEDS)


def random_options(rng):
    o = {k: rng.choice(v) for k, v in CHOICES.items() if k != "pot_traps"}
    o.update({k: rng.random() < 0.5 for k in TOGGLES})
    o["shuffle_chests"] = True  # with chests off a few rare combos can't place everything; the site says so
    o["starting_items"] = [k for k in starting.ITEMS if rng.random() < 0.15]
    o.update({k: rng.random() < 0.05 for k in OLD_SEEDS})
    o["seed"] = str(rng.randrange(10**9))
    o["pot_traps"] = random.Random(o["seed"]).choice(CHOICES["pot_traps"])  # apart, so the other picks stay the same
    return o


def fake_stones(game):
    return {f"GOSSIP_STONE_{i:02}": "HyruleField" for i in range(40)}


def placement(result):
    return [(l.data.get("hash") or l.data.get("npc", {}).get("id"), l.item) for l in result.locations]


def spot_problems(result):
    """One spot per thing in the game: a shelf that several versions of a shop share can't hold two items, and nothing
    may be hidden where the story takes it away."""
    if result.settings.spots_before_fix:
        return []
    spots = [l.data for l in result.locations if l.data["kind"] != "npc"]
    held = [h for d in spots for h in d.get("hashes", [d["hash"]])]
    owner = {h: d["hash"] for d in spots for h in d.get("hashes", [d["hash"]])}
    problems = []
    if len(held) != len(set(held)):
        problems.append("two spots share a hash")
    if any(len({owner[h] for h in group if h in owner}) > 1 for group in randomizer.ONE_SPOT):
        problems.append("a spot the game holds twice counts as two")
    if any(logic.check_key(d) in logic.GONE_SPOTS for d in spots):
        problems.append("a spot that goes away is in the seed")
    problems += [f"a Gold Skulltula would come back after you take its {item}" for item in
                 sorted({l.item for l in result.locations if l.data["kind"] == "skulltula"} - set(randomizer.TRAPS))
                 if not randomizer.spider_leaves_with(item)]
    gifts = {l.data["npc"]["id"] for l in result.locations if l.data["kind"] == "npc"}
    if result.settings.skip_zelda and gifts & set(randomizer.CASTLE_GIFTS):
        problems.append("the castle's gifts are in a seed that skips the castle")
    return problems


def check(o):
    problems = []
    settings = opts.settings_from(o)
    result = randomizer.generate(settings)
    if settings.logic != "none":
        state, _ = randomizer.collect(result.locations, settings.start_state())
        if "Ganon" not in state:
            problems.append("can't be beaten")
    problems += spot_problems(result)
    again = randomizer.generate(opts.settings_from(o))
    if placement(again) != placement(result):
        problems.append("different placement the second time")
    code = randomizer.verification_code(result)
    if randomizer.verification_code(again) != code:
        problems.append("different verification code the second time")
    for k in settings.starting_items:
        item = starting.ITEMS[k].get("pool")
        if item and any(l.item == item and not l.fixed for l in result.locations):
            problems.append(f"starting item {k} is also in the world")
    _, table = hints.build(result, None, settings.hints, randomizer.collect)
    if settings.hints != "off" and not table:
        problems.append("no hints")
    if any("Nothing" in h or " None" in h for _, _, h in table):
        problems.append("a hint names no item")
    log = randomizer.spoiler(result)
    if ", ".join(code) not in log:
        problems.append("spoiler log lacks the verification code")
    json.dumps(opts.summary(result))
    problems += help_problems(result)
    return problems, code, table, log


def help_problems(result):
    """Item Help's "More help." explains every spot of the playthrough, in messages the game can show."""
    if result.settings.logic == "none":
        return []
    out = []
    guide = howto.Guide(result, randomizer.required_locations(result))
    langs = sorted(lang for lang in gametext.tables() if "@" not in lang)
    other = gametext.Text(langs[zlib.crc32(str(result.settings.seed).encode()) % len(langs)])
    for l in (l for sphere in result.spheres for l in sphere):
        steps = guide.steps(l)
        if not steps:
            out.append(f"More help can't explain {l.name}")
            continue
        for tr in (None, other):
            pages = howto.pages(steps, tr)
            if not 0 < len(pages) < howto.MOST_PAGES or any(p.count("\n") >= howto.LINES or "{" in p for p in pages):
                out.append(f"More help's text for {l.name} doesn't fit ({tr.lang if tr else 'en'})")
    return out


def fingerprint(count=8):
    rng = random.Random(4242)
    h = hashlib.sha256()
    for _ in range(count):
        o = random_options(rng)
        _, code, table, log = check(o)
        h.update(repr((code, table, log)).encode())
    return h.hexdigest()[:16]


def part():
    """--part=2/4 checks only every fourth one, starting at the second, so four windows can share the work."""
    text = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--part=")), "1/1")
    which, of = (int(x) for x in text.split("/"))
    return lambda n: n % of == which - 1


def main():
    hints.stones = fake_stones
    if "--fingerprint" in sys.argv:
        print(fingerprint())
        return 0
    count = int(next((a for a in sys.argv[1:] if a.isdigit()), 60))
    rng = random.Random(20261208)
    failures = []
    mine = part()
    for n in range(count):
        o = random_options(rng)
        if not mine(n):
            continue
        try:
            problems, _, _, _ = check(o)
        except Exception:
            problems = ["crashed: " + traceback.format_exc(limit=3).strip().splitlines()[-1]]
        if problems:
            failures.append((o["seed"], problems))
        print(f"\r{n + 1}/{count} combos, {len(failures)} with problems", end="", flush=True)
    print()
    for d in DAMAGED:
        try:
            randomizer.generate(opts.settings_from(d))
        except Exception:
            failures.append((f"damaged string {d}", [traceback.format_exc(limit=2).strip().splitlines()[-1]]))
    prints = set()
    for hash_seed in ("0", "12345"):
        env = dict(os.environ, PYTHONHASHSEED=hash_seed)
        run = subprocess.run([sys.executable, __file__, "--fingerprint"], env=env, capture_output=True, text=True)
        prints.add(run.stdout.strip() or run.stderr.strip()[-300:])
    if len(prints) != 1:
        failures.append(("hash seeds", [f"seeds differ between Python processes: {prints}"]))
    for seed, problems in failures:
        print(f"  {seed}: {'; '.join(problems)}")
    print("All good." if not failures else f"{len(failures)} problem(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
