"""Lists every game file a mod can replace, in data/mod_files.json. Needs the game's .nup next to this folder.

    py mod_files.py          builds mods with every setting, cosmetic and model choice, and writes the list
    py mod_files.py 80       more mods (the default is 48, about 15 minutes on 12 processes)
    py mod_files.py 0        no mods: adds what static_files lists to the list there is

Players unzip a new seed over the old one, so a file the old seed replaced and the new one doesn't stays behind. The new
mod's size table expects the game's own copy of it, and an event file that no longer fits isn't loaded. On December 17,
2026 that kept BZ's Deku Tree chests shut and froze the blue warp. So every mod also carries the game's own copy of each
file on this list that it leaves alone (mod.ModBuilder.finish).

Every value of every setting is in at least two of the mods, each on a different seed, along with random cosmetics and
model choices. What the Model Loader and the cosmetics can replace is added from the code. The list also goes into
data/romfs_needed.json, so the website's folder route asks for those files.

buildtest.py fails when a mod replaces a file that isn't on the list: run this again then."""
import json
import multiprocessing
import random
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor"))
sys.path.insert(0, str(ROOT))

import build_site
import cosmetics
import models
import options as opts
import selftest
import starting

OUT = ROOT / "data" / "mod_files.json"
NEEDED = ROOT / "data" / "romfs_needed.json"
DEFAULT_COUNT = 48
PROCESSES = 12
TRIES = 4  # a few rare combos can't place everything; those take the next seed
# Settings only the desktop app or a rescue link sets, which a mod made by either can still leave behind.
DESKTOP = {"spot_flags": False, "safe_breakables": False}


def random_looks(rng):
    """Cosmetics and model choices, each slot left alone about half the time."""
    looks = {}
    for slot, spec in cosmetics.SLOTS.items():
        if rng.random() < 0.5:
            looks[slot] = rng.choice(["Completely Random", "Random Choice", *spec["palette"]])
    for slot in models.SLOTS:
        if rng.random() < 0.5:
            looks[slot] = rng.choice(models.choices_for(slot))
    return looks


def every_look():
    looks = {slot: "Completely Random" for slot in cosmetics.SLOTS}
    looks.update({slot: next(c for c in models.choices_for(slot) if c not in (spec["default"], "Random"))
                  for slot, spec in models.SLOTS.items()})
    return looks


def _pairs():
    """Every value of every setting, as (setting, value)."""
    out = [(k, v) for k, values in selftest.CHOICES.items() for v in values]
    out += [(k, b) for k in selftest.TOGGLES for b in (True, False)]
    out += [("starting_items", k) for k in starting.ITEMS]
    out += [(k, True) for k in selftest.OLD_SEEDS]
    out += [(k, v) for k, v in DESKTOP.items()]
    return out


def _has(plan, key, value):
    if key == "starting_items":
        return value in plan.get("starting_items", [])
    return plan.get(key, opts.defaults().get(key)) == value


def _force(plan, key, value):
    if key == "starting_items":
        plan["starting_items"] = sorted(set(plan.get("starting_items", [])) | {value})
    else:
        plan[key] = value


def plans(count, seed=20261217):
    rng = random.Random(seed)
    base = {k: v for k, v in opts.defaults().items() if k in selftest.CHOICES or k in selftest.TOGGLES}
    out = [dict(base, seed="1"), dict(base, seed="2", cosmetics=every_look())]
    for _ in range(count - len(out)):
        plan = selftest.random_options(rng)
        plan["shuffle_chests"] = rng.random() < 0.8
        plan.update({k: rng.random() < 0.2 for k in DESKTOP})
        plan["cosmetics"] = random_looks(rng)
        out.append(plan)
    for key, value in _pairs():
        while sum(_has(p, key, value) for p in out) < 2:
            plan = selftest.random_options(rng)
            _force(plan, key, value)
            out.append(plan)
    return out


_game = None


def _start():
    global _game
    import game
    _game = game.Game()


def build(plan):
    """The game files one plan's mod replaces, or why it couldn't be made."""
    import dataclasses
    import randomizer
    error = None
    for attempt in range(TRIES):
        o = dict(plan, seed=str(int(plan["seed"]) + attempt))
        try:
            settings = dataclasses.replace(opts.settings_from(o), **{k: o[k] for k in DESKTOP if k in o})
            result = randomizer.generate(settings)
        except Exception as e:
            error = f"seed {o['seed']}: {e}"
            continue
        try:
            builder = randomizer.build_mod(_game, result, lambda text: None)
            builder.finish(cover=False)
        except Exception:
            return plan, None, f"seed {o['seed']} crashed building the mod: {traceback.format_exc(limit=-3)}"
        return plan, builder.replaced, None
    return plan, None, error


def static_files(game):
    """What the code says can be replaced without a seed to show it: custom models, tunic colors, and whole folders
    whose files change with where the items land.

    Some edits depend on the placement as well as the settings. keys.wrap only changes a chest's own event flow when
    that chest gets a map marker, and none of 51 mods marked the Forest Temple chest whose flow is ForestTemple_Gimmick
    (buildtest found it on December 17, 2026). shop_stock only changes the shop keepers whose shelves got new items.
    So every event flow, every placement file and every shop keeper's pack is listed: about 14 MB, 5.7 MB more than
    the mods showed.

    Left out on purpose: the desktop app's Navi controller option, which replaces 942 sound files (104 MB). Only the
    desktop app makes it, and that app empties the mod folder before it writes one."""
    import lab_web
    import pickups
    import sarc
    out = lab_web.possible_files(game)
    out |= {f"Tex/{t}.bntx.zs" for spec in cosmetics.SLOTS.values() for t in spec["textures"]}
    out |= {p for p in game.files if p.startswith(("Event/EventFlow/", "Banc/"))}
    out |= {p for p in game.glob("Pack/Actor/Npc_*.pack.zs")
            if any(f.name.startswith(pickups.SHOP_PARAM_DIR) for f in sarc.Sarc(game.read(p)).get_files())}
    return {p for p in out if p in game.files}


def main():
    count = int(next((a for a in sys.argv[1:] if a.isdigit()), DEFAULT_COUNT))
    seen, failed = {}, []
    if count:
        todo = plans(count)
        print(f"{len(todo)} mods to build on {PROCESSES} processes", flush=True)
        start = time.time()
        with multiprocessing.Pool(PROCESSES, initializer=_start) as pool:
            for n, (plan, files, error) in enumerate(pool.imap_unordered(build, todo), 1):
                if error:
                    failed.append(error)
                for path in files or []:
                    seen.setdefault(path, []).append(plan["seed"])
                print(f"{n}/{len(todo)} after {time.time() - start:.0f}s: {len(seen)} files so far"
                      + (f" ({error.splitlines()[0]})" if error else ""), flush=True)
    import game
    g = game.Game()
    extra = static_files(g)
    kept = set(json.loads(OUT.read_text(encoding="utf-8"))["files"]) if not count and OUT.exists() else set()
    files = sorted(set(seen) | extra | kept)
    rare = sorted(p for p, s in seen.items() if len(s) <= 2)
    OUT.write_text(json.dumps({"files": files}, indent=0) + "\n", encoding="utf-8")
    needed = json.loads(NEEDED.read_text(encoding="utf-8"))
    folders = tuple(f"{d}/" for d in build_site.FOLDER_DIRS)
    add = [p for p in files if p not in needed["files"] and not p.startswith(folders)]
    if add:
        needed["files"] = sorted(set(needed["files"]) | set(add))
        NEEDED.write_text(json.dumps(needed, indent=0), encoding="utf-8")
    size = sum(len(g.raw(p)) for p in files)
    print(f"{len(files)} files ({size / 1e6:.0f} MB as the game has them): {len(seen) or len(kept)} from the "
          f"{'mods' if count else 'list there was'}, {len(extra - set(seen) - kept)} more from the code. "
          f"{len(add)} added to romfs_needed.json.")
    if rare:
        print(f"{len(rare)} files only turned up in one or two mods, so check whether others like them can turn up:")
        for path in rare:
            print(f"  {path}")
    for error in failed:
        print(f"couldn't make a mod: {error}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
