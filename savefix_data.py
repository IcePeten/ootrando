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
# Gifts whose scene the game remembers by itself (HavePlayedEvent.<scene>). Mods made before December 20, 2026 only
# set our own flag for a gift that had a map marker, so for saves on those mods the tracker goes by the scene. Each one
# is a scene that gives the gift on every path through it, and no setting marks it as played ahead of time. Skip
# Saria's Farewell marks hers just before it gives her gift. The two Great Fairies at Hyrule Castle and Death
# Mountain's summit aren't here: older mods gave each one's item in the other's scene, so the scene can't tell which.
GIFT_SCENES = {
    "Darunia": "Dm_Goron_0030", "SariaOcarina": "Dm_Kokiri_0155", "MoatOcarina": "Dm_MelodyGet_Time",
    "ZeldaLetter": "Dm_HrlCastle_0050", "LightArrows": "Dm_TimeTemple_0130",
    "GreatFairyFarore": "Dm_FairyFountain_Frore", "GreatFairyNayru": "Dm_FairyFountain_Nayru",
    "GreatFairyDoubleMagic": "Dm_FairyFountain_Wisdom", "GreatFairyDoubleDefense": "Dm_FairyFountain_Courage",
    "ForestStageSkull": "LostWood_ScrubForestStageElder_SkullMaskFirst",
    "ForestStageTruth": "LostWood_ScrubForestStageElder_TrueMaskFirst",
    "SongSaria": "Dm_MelodyGet_Saria", "SongEpona": "Dm_MelodyGet_Epona", "SongStorm": "Dm_MelodyGet_Storm",
    "SongSun": "Dm_MelodyGet_Sun_03", "SongForest": "Dm_MelodyGet_Forest", "SongFire": "Dm_MelodyGet_Fire",
    "SongWater": "Dm_MelodyGet_Water", "SongShadow": "Dm_MelodyGet_Shadow", "SongSpilit": "Dm_MelodyGet_Spilit",
    "SongShine": "Dm_MelodyGet_Shine",
}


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
    # With the Song of Time's spot at the moat (seeds from December 20, 2026 on), which older seeds simply don't have.
    gifts = npcs.NPC_GIFTS + npcs.EXPERT_GIFTS + songs.gift_npcs(True)
    for npc in gifts:
        checks[npc["id"]] = [_h(randomizer.npc_flag(npc))] + ([_h(npc["expert"]["flag"])] if "expert" in npc else [])
        if npc["id"] in GIFT_SCENES:
            checks[npc["id"]].append(_h(f"HavePlayedEvent.{GIFT_SCENES[npc['id']]}"))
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
