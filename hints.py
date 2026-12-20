import json
import random
import re
import textwrap
from pathlib import Path

import byml
import logic
import places

MSBT = "EventFlowMsg/GossipStone.msbt"
# The game's Gossip Stones, so the Spoiler Log page can place hints without the game. buildtest.py checks it against
# the game; `py hints.py` writes it again.
STONES = Path(__file__).resolve().parent / "data" / "gossip_stones.json"
LINE = 62
LEVELS = {
    "balanced": {"unique": 20, "hero": 5, "foolish": 3, "always": 4, "exact": False},
    "strong": {"unique": 20, "hero": 6, "foolish": 2, "always": 5, "exact": True},
    "very_strong": {"unique": 40, "hero": 6, "foolish": 4, "always": 7, "exact": True},
}
SKIP_AREAS = {"DreamWorld"}
# Long or grindy rewards, most tedious first. When one is shuffled, a stone says what it holds, so nobody grinds
# 50 tokens or the whole trading quest for a green rupee.
ALWAYS = {
    "Skulltula50": "the cursed family's reward for 50 tokens",
    "Biggoron": "Biggoron's reward for the trading quest",
    "FrogSongs": "the frogs' reward for hearing every song",
    "Skulltula40": "the cursed family's reward for 40 tokens",
    "HorsebackArcheryQuiver": "the reward for 1500 points at horseback archery",
    "PoeCollector": "the Poe collector's reward",
    "Skulltula30": "the cursed family's reward for 30 tokens",
}
A_ITEMS = ("Piece of Heart", "Heart Container", "Gold Skulltula Token", "Compass", "Dungeon Map")


def stones(game):
    """Every Gossip Stone's actor name, with the level it stands in. Without a game, the saved list."""
    if game is None:
        return dict(sorted(json.loads(STONES.read_text(encoding="utf-8")).items()))
    out = {}
    for path in game.glob("Banc/*/*.bcett.byml.zs"):
        data = game.read(path)
        if b"GossipStone" not in data:
            continue
        for actor in byml.loads(data)[0].get("Actors", []):
            name = actor.get("Name")
            if "GossipStone" in actor.get("Gyaml", "") and name:
                out.setdefault(name, path.split("/")[1])
    return dict(sorted(out.items()))


def _required(locations, start, collect):
    required = []
    for sphere_loc in [l for l in locations if l.item in logic.PROGRESSION]:
        item = sphere_loc.item
        sphere_loc.item = None
        state, _ = collect(locations, start)
        sphere_loc.item = item
        if "Ganon" not in state:
            required.append(sphere_loc)
    return required


def required(result, collect):
    """The required locations of a seed, cached on the result so hints and the spoiler log share one pass."""
    if getattr(result, "required", None) is None:
        result.required = _required(result.locations, result.settings.start_state(), collect)
    return result.required


def _wrap(text):
    return "\n".join(textwrap.wrap(text, LINE))


# Each hint is kept as what it says (a kind and what it names) so every language can word it; these are the English
# sentences, which other languages translate in data/game_text.json.
TEMPLATES = {
    "hero": "They say that {0} is on the way of the hero.",
    "foolish": "They say that plundering {0} is a foolish choice.",
    "always": "They say that {0} is {1}.",
    "exact": "They say that {0} can be found in {1}, {2}.",
    "vague": "They say that {0} is hidden in {1}.",
}


def english(spec):
    """A hint in English, worded exactly as the randomizer always has."""
    kind = spec[0]
    if kind == "hero":
        return f"They say that {_area(spec[1])} is on the way of the hero."
    if kind == "foolish":
        return f"They say that plundering {_area(spec[1])} is a foolish choice."
    if kind == "always":
        return f"They say that {ALWAYS[spec[1]]} is {_item(spec[2])}."
    if kind == "exact":
        return f"They say that {_item(spec[1])} can be found {_spot(spec[1])}."
    return f"They say that {_item(spec[1])} {_is(spec[1])} hidden in {_area(places.zone(spec[1].data))}."


def _local_item(l, tr):
    rupee = re.search(r"_Rupee_(\w+)$", str(l.item))
    if rupee and not (tr.names and tr.names.items.get(str(l.item))):
        return tr(f"{rupee.group(1).lower()} rupee")
    return tr.item(l.item)


def local(spec, tr):
    """A hint in another language. Names go in as the game writes them; the sentence around them is translated."""
    kind = spec[0]
    if kind in ("hero", "foolish"):
        return tr(TEMPLATES[kind], tr.place(spec[1]))
    if kind == "always":
        return tr(TEMPLATES[kind], tr(ALWAYS[spec[1]]), _local_item(spec[2], tr))
    l = spec[1]
    if kind == "exact":
        area, room, details = l.parts
        where = ([tr("room {0}", room)] if room is not None else []) + [tr(d) for d in details]
        return tr(TEMPLATES[kind], _local_item(l, tr), tr.place(area), tr.join(where))
    return tr(TEMPLATES[kind], _local_item(l, tr), tr.place(places.zone(l.data)))


def render(specs, tr):
    """The Gossip Stone texts for one language: stone name to wrapped hint."""
    if tr.english:
        return {name: _wrap(english(spec)) for name, spec in specs.items()}
    return {name: tr.wrap(local(spec, tr)) for name, spec in specs.items()}


def _item(l):
    item = str(l.item)
    rupee = re.search(r"_Rupee_(\w+)$", item)
    if rupee:
        return f"a {rupee.group(1).lower()} rupee"
    name = places.item_name(l.item)
    if item.startswith("Enemy_") or name.endswith("(trap)"):
        return "a trap"
    if name in A_ITEMS:
        return f"a {name}"
    return name if "'s " in name else f"the {name}"


def _is(l):
    return "are" if places.item_name(l.item).endswith(("Gauntlets", "Boots", "Arrows")) else "is"


THE = ("Graveyard", "Lost Woods", "Sacred Forest Meadow", "Haunted Wasteland", "Ice Cavern", "Bottom of the Well",
       "Gerudo Training Ground", "Forest Temple", "Fire Temple", "Water Temple", "Shadow Temple", "Spirit Temple")


def _place(name):
    if name.startswith("Inside "):
        return name[len("Inside "):]
    return f"the {name}" if name.startswith(THE) else name


def _area(area):
    return _place(places.area_name(area))


def _spot(l):
    area, _, detail = l.name.partition(": ")
    return f"in {_place(area)}, {detail}" if detail else f"in {_place(area)}"


def build(result, game, level, collect):
    spec = LEVELS.get(level)
    if not spec:
        return {}, []
    rng = random.Random(f"hints-{result.settings.seed}")
    locations = result.locations
    needed = required(result, collect)
    hero_areas = sorted({places.zone(l.data) for l in needed})
    rng.shuffle(hero_areas)

    progress_areas = {places.zone(l.data) for l in locations if l.item in logic.PROGRESSION}
    all_areas = sorted({places.zone(l.data) for l in locations
                        if l.data["area"] not in SKIP_AREAS and (l.data["area"] in logic.AREAS or l.data["area"] in logic.DUNGEONS)})
    foolish = [a for a in all_areas if a not in progress_areas]
    rng.shuffle(foolish)

    hints = []
    for area in hero_areas[:spec["hero"]]:
        hints.append(("hero", area))
    for area in foolish[:spec["foolish"]]:
        hints.append(("foolish", area))

    by_npc = {l.data["npc"].get("id"): l for l in locations if l.data["kind"] == "npc" and not l.fixed}
    always = [(npc, by_npc[npc]) for npc in ALWAYS if npc in by_npc and by_npc[npc].item is not None]
    for npc, l in always[:spec["always"]]:
        hints.append(("always", npc, l))

    # Items that never move (a song left at its usual spot, say) tell the player nothing new, and an item the
    # playthrough can't reach (behind more tokens than the seed lets you collect, say) would send them on a goose chase.
    reachable = {id(l) for sphere in result.spheres for l in sphere}
    named = [l for l in locations if l.item in logic.PROGRESSION and not l.fixed and id(l) in reachable
             and not l.item.startswith("Rando_SmallKey_")]
    needed_ids = {id(l) for l in needed}
    named.sort(key=lambda l: (id(l) not in needed_ids, rng.random()))
    seen = set()
    for l in named:
        if len(hints) >= spec["unique"]:
            break
        key = (l.item, places.zone(l.data))
        if key in seen:
            continue
        seen.add(key)
        hints.append(("exact", l) if spec["exact"] else ("vague", l))

    found = stones(game)
    names = list(found)
    rng.shuffle(names)
    if not hints:
        return {}, []
    pool = (hints * (len(names) // len(hints) + 1))[:len(names)]
    specs, table = {}, []
    for name, hint in zip(names, pool):
        specs[name] = hint
        table.append((places.area_name(found[name]), name, english(hint)))
    return specs, sorted(table)


if __name__ == "__main__":
    import game as game_files

    STONES.write_text(json.dumps(stones(game_files.Game()), indent=1) + "\n", encoding="utf-8")
    print(f"wrote {STONES}")
