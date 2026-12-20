import json
from pathlib import Path

import mmh3

import npcs
import pickups
import places
import randomizer
import scrubs
import songs
import tracker_pack as T

ROOT = Path(__file__).resolve().parent
TOKEN_COUNT = "PouchData.Item_Token_Gold.StockNum"
SONG_ITEMS = {
    "ZeldasLullaby": "ZeldaLullaby", "EponasSong": "EponaSong", "SariasSong": "SariaSong", "SunsSong": "SunSong",
    "SongOfTime": "TimeSong", "SongOfStorms": "StormSong", "MinuetOfForest": "ForestMinuet",
    "BoleroOfFire": "FireBolero", "SerenadeOfWater": "WaterSerenade", "NocturneOfShadow": "ShadowNocturne",
    "RequiemOfSpirit": "SpiritRequiem", "PreludeOfLight": "LightPrelude",
}
# Gifts whose scene the game remembers by itself. Our own flag for a gift only comes with its map marker, so without
# one the tracker never saw these as taken. Saria's farewell on the bridge plays with Skip Saria's Farewell too.
GIFT_SCENES = {"SariaOcarina": "HavePlayedEvent.Dm_Kokiri_0155"}


def _h(name):
    return mmh3.hash(name, signed=False)


def _got(item):
    return _h(f"IsGet.{item}")


def _flags(loc):
    flags = []
    for h in [int(loc["hash"])] + [int(x) for x in loc.get("hashes", [])]:
        if loc["kind"] == "chest":
            flags.append(_h(f"IsTreasureBoxOpen.{h}"))
        else:
            flags.append(_h(pickups.spot_flag(h)))
        if loc["kind"] == "scrub":
            flags.append(_h(scrubs.bought_flag(h)))
    return flags


def build():
    checks = {}
    raw = randomizer.load_locations()
    for loc in raw:
        checks.setdefault(str(loc["hash"]), []).extend(_flags(loc))
    gifts = npcs.NPC_GIFTS + npcs.EXPERT_GIFTS + songs.gift_npcs()
    for npc in gifts:
        checks[npc["id"]] = [_h(randomizer.npc_flag(npc))] + ([_h(npc["expert"]["flag"])] if "expert" in npc else [])
        if npc["id"] in GIFT_SCENES:
            checks[npc["id"]].append(_h(GIFT_SCENES[npc["id"]]))
    spots = randomizer.PLACES()
    names = []
    for locs in (raw, randomizer._merge_age_twins([dict(d) for d in raw])):
        table = {}
        for loc in locs:
            for floor_item in (False, True) if loc["kind"] in randomizer.FLOOR_KINDS else (False,):
                name = places.describe(loc, spots, floor_item)
                keys = table.setdefault(name, [])
                if str(loc["hash"]) not in keys:
                    keys.append(str(loc["hash"]))
        names.append(table)
    for npc in gifts:
        d = {"kind": "npc", "area": npc["area"], "npc": npc, "variants": [], "room": None}
        for table in names:
            table[places.describe(d, spots)] = [npc["id"]]
    items = []
    for name, stages in T.PROGRESSIVE:
        for n, stage in enumerate(stages):
            items.append([name, n + 1, _got(stage[0])])
    for name, item, _ in T.TOGGLES:
        items.append([name, 1, _got(item)])
    for name, code, _, _ in T.SONGS:
        items.append([name, 1, _got(f"Item_Melody_{SONG_ITEMS[code]}")])
    return {"checks": checks, "names": names, "items": items, "tokens": ["Gold Skulltula Tokens", _h(TOKEN_COUNT)]}


def script():
    return f"window.SAVEFIX_DATA = {json.dumps(build(), separators=(',', ':'))};\n"
