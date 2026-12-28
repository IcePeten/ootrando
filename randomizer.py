import argparse
import base64
import collections
import copy
import hashlib
import io
import json
import math
import random
import re
import sys
import types
from dataclasses import asdict, dataclass, field

import evfl
from ainb import AINB
from evfl.container import Container
from evfl.event import ActionEvent, Event, SwitchEvent
from evfl.util import make_index, make_rindex
import hints
import howto
import mmh3

import byml
import codepatch
import cosmetics
import gametext
import models
import keys
import logic
import logo
import maps
import pickups
import sarc
import scrubs
import places
import progressive
import rupoor
import skips
import songs
import standins
import starting
import story
import stuckhelp
import unstuck
from msbt import Msbt
from game import ROOT, Game
from mod import ModBuilder
from npcs import EXPERT_GIFTS, EXPERT_PRIZES, NPC_GIFTS

FAILURES = collections.Counter()
FLAGGED = set(json.loads((ROOT / "data" / "isget.json").read_text()))
UNDERWATER = set(json.loads((ROOT / "data" / "underwater.json").read_text()))
GATED = set(json.loads((ROOT / "data" / "gated.json").read_text()))
# The dungeon pots outside the item pool that are empty or hold a heart, by placement file: see research/trap_pots.py.
TRAP_POTS = json.loads((ROOT / "data" / "trap_pots.json").read_text())
# Spots the game's files hold more than once, the one that names it first. A shop sells the same goods in all of its
# versions, some shops share their goods as child and adult, and some places have their own copy of a thing for after a
# point in the story.
ONE_SPOT = json.loads((ROOT / "data" / "one_spot.json").read_text())
NO_PICKUP = standins.GIVEN
REPEATABLE = ("Item_Bottle", "Item_Bomb", "Item_Deku", "Item_Arrow_Normal", "Item_Dungeon_", "Item_Token_")
TRACKED = {i for i in FLAGGED if i.startswith("Item_") and not i.startswith(REPEATABLE)} | \
          {i for i in FLAGGED if i.startswith("Item_BombBag_")}
ADULT_SHOP_ITEMS = ("Shop_Armor_",)
FLOOR_JUNK = [("Obj_Rupee_Green", 30), ("Obj_Rupee_Blue", 25), ("Obj_Rupee_Red", 14), ("Obj_Rupee_Purple", 6),
              ("Obj_Rupee_Gold", 2), ("Obj_Heart", 12), ("Obj_MagicJar_Small", 6), ("Obj_ArrowBundle_Small", 5)]
RUPOOR_WEIGHT = 4
CHEST_JUNK = ["TBox_Rupee_Green", "TBox_Rupee_Blue", "TBox_Rupee_Red", "TBox_Rupee_Purple"]
WORLD_AMMO = ("Item_BombBundle_", "Item_BombchuBundle_", "TBox_ArrowBundle_", "Obj_ArrowBundle_")
JUNK_SMALL = {name for name, _ in FLOOR_JUNK}
POUCH_JUNK = ["Obj_Rupee_Blue", "Obj_Rupee_Red", "Obj_Rupee_Purple"]
TRAPS = ["Enemy_Keese_Ice", "Enemy_Keese_Fire", "Enemy_Keese", "Enemy_ReDead", "Enemy_LikeLike", "Enemy_Bubble_Blue",
         "Enemy_Bubble_Red", "Enemy_Freezard", "Enemy_Biri", "Enemy_Wallmaster", "Enemy_Tektite_Red", pickups.RUPOOR]
FLOOR_KINDS = ("rupee", "floor", "heart")
TRAP_RATES = {"off": 0.0, "5": 0.05, "10": 0.10, "20": 0.20, "30": 0.30, "40": 0.40, "50": 0.50,
              "some": 0.06, "lots": 0.18}
FAKE_RATE = 1.0
GOLD_POT = "Obj_Pot_A_02"
POUCH_TABLE = "UI/Pouch/PouchTable/PouchTable.game__ui__PouchTable.bgyml"
LETTER = "Item_ZeldaLetter"
LETTER_SLOT = "Pa_ItemIcon_22"
MAP_PARAM = "Banc/BancBasedResource/MapParam.byml.zs"
MAP_CHECK_ICON = 23
MAP_ICON_ROOM = 10  # icons of this kind the map can show in one area (sub_202CF0)
TREASURE_SHOP_ICON = "Market_MiniGame_ChoiceTreasure_FirstTalk"
HOLE_ENTRY = "HidingHole_Entry_01"
ENTRY_DROP = 8.0
ENTRY_RANGE = 200.0
EDGE_SEARCH = 128
_MASKS = None
LOCATION_MSBT = "LocationMsg/Location.msbt"
BOOL_EXP_PUSH = 0
BOOL_EXP_AND = 3
BOOL_EXP_OR = 4
BOOL_EXP_NOT = 5
BOOL_EXP_PUSH_EXP = 10
BOOL_EXP_PUSH_ENUM = 12
BOOL_EXP_ENUM_AFTER = 2
WATER_CHALLENGE = "Get_StoneOfWater"
WATER_STEP_FLOWS = ["Get_StoneOfWater", "Dm_SY_BancChangeArrive"]
SHOP_NEEDS = {"Shop_Bombchu": "Bombs", "Shop_BombBundle": "Bombs"}
SHOP_BOMBS_FLAG = "Rando_ShopBombs_HaveBag_Exp"
NPC_ACTORS = {"Darunia": ("Npc_Goron_Darunia_Child", "GoronCity"),
              "SariaOcarina": ("Npc_Kokiri_Saria_Child_OcarinaHolder", "KokiriForest"),
              "MoatOcarina": ("Obj_Ocarina_Time_A_01", "HyruleField"),
              "MalonEgg": ("Npc_Hylia_Malon_Child", "HyruleCastle"),
              "ZeldaLetter": ("Npc_Hylia_Zelda_Child", "HyruleCastle")}
MAP_SPOT_RADIUS = 5.0
MAP_SPOT_HEIGHT = 4.0
GAMEDATA = "GameData/GameDataList.Product.110.byml.zs"
MIDO_BLOCKER = "KokiriForest_Npc_Kokiri_Mido_Child_Blocker"
EXIT_BLOCKER = "KokiriForest_Npc_Kokiri_007_Child_Blocker_00"
DOOR_OF_TIME = "Market_Child_TimeTempleDoor_Opened"
BOSS_KEY = "Item_Dungeon_BossKey"
KAKARIKO_GATE = "Npc_Hylia_Soldier_009_Child_OpenTheGate"
KEY_DUNGEONS = ["ForestTemple", "FireTemple", "WaterTemple", "ShadowTemple", "SpiritTemple", "BottomOfTheWell",
                "IceCavern", "GerudoTrainingGround", "InsideGanonCastle", "InsideTheDekuTree", "DodongoCavern",
                "InsideJabuJabuBelly", "GerudoFortress"]
BOSS_DUNGEONS = ["ForestTemple", "FireTemple", "WaterTemple", "ShadowTemple", "SpiritTemple"]
KEYSY_COUNT = 30
CHEST_SIZES = {"small": "Obj_TBox_A_01", "big": "Obj_TBox_A_02"}
HEART_CONTAINER = "Obj_Heart_Container"
HEART_ITEMS = ("Obj_Heart_Piece", HEART_CONTAINER)
FLOOR_ACTORS = {"Obj_Heart_Piece": "Obj_Heart_Piece", "Obj_GerudoValley_Heart_Piece": "Obj_Heart_Piece",
                HEART_CONTAINER: HEART_CONTAINER}
BOSS_OUT = {"InsideTheDekuTree": "Deku", "DodongoCavern": "DodongoCave", "InsideJabuJabuBelly": "InsideJabu_Jabu",
            "ForestTemple": "ForestTemple", "FireTemple": "FireTemple", "WaterTemple": "WaterTemple",
            "ShadowTemple": "ShadowTemple", "SpiritTemple": "SpiritTemple"}
WEIRD_EGG = "Item_WeirdEgg"
WAKE_UP_CUCCO = "Item_AlarmCucco"
EGG_FLOW = "Event/EventFlow/Goto_HyruleCastle.bfevfl.zs"
CARPENTERS = ["013", "014", "015", "016"]
TRIALS = ["Forest", "Fire", "Water", "Shadow", "Spirit", "Light"]
STORY_ENUMS = {"water": 1539965606, "scarecrow": 2490511403, "door_of_time": 931730378, "castle": 3683238313,
               "sages": 3577013, "spirit": 421043869}
FOREST_MODES = {
    "open": {"open": ("OpenDeku", "OpenExit"), "flags": (MIDO_BLOCKER, EXIT_BLOCKER)},
    "closed_deku": {"open": ("OpenExit",), "flags": (EXIT_BLOCKER,)},
    "closed": {"open": (), "flags": ()},
}
ITEM_GET_EVENT = re.compile(r"(^|_)Get_?[A-Z]")
INTRO_SETTINGS = ["Event/EventSetting/EventSettingComponentList/Dm_Kokiri_0000.engine__event__EventSettingComponentList.bgyml"]
PLAIN_POTS = {"Obj_Pot_A_02": "Obj_Pot_A_01", "Obj_Pot_A_02_Respawn": "Obj_Pot_A_05_Respawn"}
GOLD_TINT = (3.0, 2.3, 0.4)
DUNGEON_ITEMS = {"Item_Dungeon_Map", "Item_Dungeon_Compass"}
TEXT_ARCHIVES = ["Mals/USen.Product.110.sarc.zs", "Mals/EUen.Product.110.sarc.zs"]
TEXT_ARCHIVE = re.compile(r"Mals/([A-Z]{2}[a-z]{2})\.Product\.(\d+)\.sarc\.zs")


def text_archives(game):
    newest = {}
    for path in game.files:
        m = TEXT_ARCHIVE.fullmatch(path)
        if m and int(m.group(2)) >= newest.get(m.group(1), (0, ""))[0]:
            newest[m.group(1)] = (int(m.group(2)), path)
    english = [p for p in TEXT_ARCHIVES if p in game.files]
    return english + sorted(p for _, p in newest.values() if p not in english)
TEXT_EDITS = {
    "LayoutMsg/Title_00.msbt": {
        "0000": "New Randomizer Game",
        "0001": "Continue Randomizer",
    },
    "ActorMsg/PouchContent.msbt": {
        "Item_Dungeon_Map_GetMessage": "You found the map for this dungeon!",
        "Item_Dungeon_Compass_GetMessage": "You found the compass for this dungeon!",
        "Item_Dungeon_SmallKey_GetMessage": "You found a small key for this dungeon!",
        "Item_Dungeon_BossKey_GetMessage": "You found the boss key for this dungeon!",
    },
}
NAMES = {
    "KokiriSword": "Kokiri Sword", "DekuShield": "Deku Shield", "Slingshot": "Fairy Slingshot",
    "BombBag": "Bomb Bag", "Boomerang": "Boomerang", "Lens": "Lens of Truth", "Hammer": "Megaton Hammer",
    "Bow": "Fairy Bow", "Hookshot": "Hookshot", "Longshot": "Longshot", "IronBoots": "Iron Boots",
    "HoverBoots": "Hover Boots", "SilverGauntlets": "Silver Gauntlets", "GoldGauntlets": "Golden Gauntlets",
    "MirrorShield": "Mirror Shield", "GoronTunic": "Goron Tunic", "ZoraTunic": "Zora Tunic",
    "GoronBracelet": "Goron's Bracelet", "FairyOcarina": "Fairy Ocarina", "GerudoCard": "Gerudo Membership Card",
    "DinsFire": "Din's Fire", "FireArrows": "Fire Arrows", "SilverScale": "Silver Scale", "GoldScale": "Golden Scale",
    "BottleItem": "Bottle", "MagicMeter": "Magic Meter", "LightArrows": "Light Arrows",
}

@dataclass
class Settings:
    seed: int = 0
    shuffle_chests: bool = True
    shuffle_floor: bool = True
    shuffle_shops: bool = True
    shuffle_maps_compasses: bool = True
    cutscene_chests: bool = True
    shuffle_npcs: bool = True
    shuffle_rupees: bool = True
    shuffle_hearts: bool = True
    shuffle_pots: bool = True
    shuffle_crates: bool = True
    shuffle_beehives: bool = True
    shuffle_grass: bool = True
    shuffle_rocks: bool = True
    color_breakables: bool = True
    safe_breakables: bool = True
    small_anything: bool = True
    big_anywhere: bool = False
    lost_spots: list = field(default_factory=list)
    spot_flags: bool = True
    map_markers: bool = True
    open_forest: str = "open"
    skip_intro: bool = True
    hints: str = "balanced"
    tokens: str = "off"
    scrubs: bool = True
    starting_items: list = field(default_factory=list)
    skip_zelda: bool = False
    skip_area_intros: bool = True
    skip_owls: bool = True
    skip_saria_gift: bool = True
    skip_tutorials: bool = True
    door_of_time: str = "closed"
    kakariko_gate: str = "closed"
    zora_fountain: str = "closed"
    gerudo_fortress: str = "vanilla"
    bridge: str = "vanilla"
    trials: int = 6
    ganon_boss_key: str = "vanilla"
    small_keys: str = "vanilla"
    boss_keys: str = "vanilla"
    free_scarecrow: bool = False
    chest_size: str = "match"
    shuffle_ocarinas: bool = False
    shuffle_gerudo_card: bool = False
    shuffle_frogs: bool = False
    shuffle_minigames: bool = False
    shuffle_sidequests: bool = False
    shuffle_skulltula_rewards: bool = False
    shuffle_great_fairies: bool = False
    shuffle_story_gifts: bool = False
    shuffle_trade_rewards: bool = False
    item_pool: str = "balanced"
    progressive_items: bool = True
    mask_quest: bool = False
    shuffle_songs: bool = False
    traps: str = "5"
    pot_traps: str = "off"  # traps in the dungeon pots that aren't in the item pool, see pot_traps()
    rupoors: bool = True
    ammo_needs_holder: bool = True
    skulltulas_anytime: bool = True
    open_fairy_fountains: bool = True
    songs_anywhere: bool = True
    merge_age_twins: bool = True
    shop_bombs_with_bag: bool = True
    falling_hearts: bool = False
    help_button: bool = True  # Item Help in the System menu, see stuckhelp
    logic: str = "relaxed"
    old_crater: bool = False  # only in rescue links, see logic.location_rule
    old_spots: bool = False  # only in rescue links: the spots and rules from before December 16, 2026
    old_ledges: bool = False  # only in rescue links: the rules from before logic.LEDGE_AREAS and LEDGE_CHECKS
    old_roof: bool = False  # only in rescue links: the rules from before logic.ROOF_CHECKS
    old_pool: bool = False  # only in rescue links: the item pool from before December 20, 2026, see pool_before_fix
    old_cavern: bool = False  # only in rescue links: the rules from before December 26, 2026, see cavern_before_fix
    mod_name: str = "OoT Randomizer"
    navi_controller: bool = False
    cosmetics: dict = field(default_factory=dict)

    @property
    def spots_before_fix(self):
        return self.old_spots or self.old_crater

    @property
    def pool_before_fix(self):
        """Seeds made before December 20, 2026 kept the Hookshot in Dampé's race, the Song of Time at the castle moat, the
        floor keys and the Business Scrub Seeds where they lie. Moving them moves every other item too."""
        return self.old_pool or self.old_roof or self.old_ledges or self.spots_before_fix

    @property
    def cavern_before_fix(self):
        """Seeds made before December 26, 2026 used logic.OLD_CAVERN_ROOMS and OLD_CAVERN_CHECKS, and could hide anything
        under logic.WIRED_ROCKS."""
        return self.old_cavern or self.pool_before_fix

    @property
    def met_zelda(self):
        """Skip Zelda starts you after the whole castle visit. It used to only hand over the letter and the lullaby."""
        return self.skip_zelda and not self.spots_before_fix

    def start_state(self):
        state = set(FOREST_MODES.get(self.open_forest, FOREST_MODES["closed"])["open"]) | starting.collect(self)[2]
        if self.door_of_time == "open":
            state.add("OpenDoorOfTime")
        if self.kakariko_gate == "open":
            state.add("OpenKakarikoGate")
        if self.zora_fountain == "open":
            state.add("OpenFountain")
        if self.gerudo_fortress == "open":
            state.add("OpenFortress")
        return state


@dataclass
class Location:
    data: dict
    rule: object
    accepts: str
    fixed: bool = False
    item: str = None
    safe: bool = False
    lift_guard: bool = False
    takes_standins: bool = False
    junk_only: bool = False

    @property
    def floor_item(self):
        return self.data["kind"] in FLOOR_KINDS and self.item is not None and \
            (pickups.is_pickup(self.item) or standins.is_standin(self.item))

    @property
    def name(self):
        return places.describe(self.data, PLACES(), self.floor_item)

    @property
    def parts(self):
        """The location's area, room and English detail phrases, for wording it in another language."""
        return places.describe_parts(self.data, PLACES(), self.floor_item)


@dataclass
class Result:
    settings: Settings
    locations: list
    spheres: list = field(default_factory=list)
    cosmetics: dict = field(default_factory=dict)
    hints: list = field(default_factory=list)
    songs: dict = field(default_factory=dict)
    required: list = None


CODE_WORDS = ["Deku Stick", "Deku Nut", "Slingshot", "Boomerang", "Bomb", "Bombchu", "Bow", "Hookshot", "Longshot",
              "Megaton Hammer", "Lens of Truth", "Bottle", "Fairy", "Ocarina", "Kokiri Sword", "Master Sword",
              "Deku Shield", "Hylian Shield", "Mirror Shield", "Goron Tunic", "Zora Tunic", "Iron Boots", "Hover Boots",
              "Din's Fire", "Farore's Wind", "Nayru's Love", "Fire Arrow", "Ice Arrow", "Light Arrow",
              "Heart Container", "Skulltula Token", "Magic Bean"]
COSMETIC_SETTINGS = ("cosmetics", "mod_name", "navi_controller")
# A rescued seed keeps the code it was made with. Falling hearts, Item Help and the extra pot traps move no items, and
# adding them to the code would have changed every earlier seed's code, which rescue links check before they rebuild a
# mod. It also lets you turn them on in the middle of a game and still see that the items are where they were.
NOT_IN_CODE = (*COSMETIC_SETTINGS, "old_crater", "old_spots", "old_ledges", "old_roof", "old_pool", "old_cavern",
               "falling_hearts", "help_button", "pot_traps")
INTERNAL_SETTINGS = ("seed", "cosmetics", "mod_name", "lost_spots", "spot_flags", "navi_controller", "safe_breakables",
                     "old_crater", "old_spots", "old_ledges", "old_roof", "old_pool", "old_cavern")


def verification_code(result):
    """Five item names that only match when two seeds put every item in the same place under the same rules.

    Cosmetics are left out, so friends with different tunic colors still see the same code."""
    rules = {k: v for k, v in asdict(result.settings).items() if k not in NOT_IN_CODE}
    placed = sorted((str(l.data.get("hash") or l.data.get("npc", {}).get("id")), str(l.item)) for l in result.locations)
    digest = hashlib.sha256(json.dumps([rules, placed], sort_keys=True, default=str).encode()).digest()
    n = int.from_bytes(digest[:8], "big")
    return [CODE_WORDS[(n >> (5 * i)) & 31] for i in range(5)]


CODE_KEY = "0123456789abcdefghijklmnopqrstuv"


def code_key(code):
    """The verification code in five characters, for links: each is its word's place in CODE_WORDS. A spoiler link
    carries it, so the spoiler page can tell when today's randomizer would put the items somewhere else."""
    return "".join(CODE_KEY[CODE_WORDS.index(word)] for word in code)


def changed_settings(settings):
    default = asdict(Settings())
    return {k: v for k, v in asdict(settings).items() if k not in INTERNAL_SETTINGS and v != default.get(k)}


ZONES = {"HyruleField": ("LakeHylia", "LonLonRanch")}


def _zone(d):
    pos = d.get("pos")
    if pos:
        for zone in ZONES.get(d["area"], ()):
            if any(_near_drawn(m, pos[0], pos[2]) for k, m in _map_masks().items() if k.rsplit("_", 1)[0] == zone):
                return zone
    return d["area"]


def load_locations():
    locations = json.loads((ROOT / "data" / "locations.json").read_text())
    for d in locations:
        d["zone"] = _zone(d)
    return locations


_places = None


def PLACES():
    global _places
    if _places is None:
        cache = places.CACHE
        _places = json.loads(cache.read_text()) if cache.exists() else places.build(Game(), load_locations())
    return _places


def enabled(settings, d):
    kind = d["kind"]
    if d["hash"] == logic.TREASURE_PRIZE:
        return settings.shuffle_minigames
    if kind == "chest":
        if not settings.shuffle_chests:
            return False
        if d["event"] and not settings.cutscene_chests and d["item"] not in ("TBox_Rupee_Blue", "TBox_Rupee_Green"):
            return False
        if d["item"] in ("Item_Dungeon_Map", "Item_Dungeon_Compass") and not settings.shuffle_maps_compasses:
            return False
        return True
    if kind == "skulltula":
        dungeon = d["area"] in logic.DUNGEONS
        return settings.tokens == "all" or settings.tokens == ("dungeons" if dungeon else "overworld")
    if kind in BREAK_KINDS:
        return getattr(settings, breakable_setting(d["actor"]))
    return {"floor": settings.shuffle_floor, "shop": settings.shuffle_shops, "rupee": settings.shuffle_rupees,
            "npc": settings.shuffle_npcs, "scrub": settings.scrubs, "heart": settings.shuffle_hearts}[kind]


BREAKABLE_SETTINGS = {"Obj_Pot_": "shuffle_pots", "Obj_BrokenBox_": "shuffle_crates",
                      "Obj_Kokiri_Beehive_": "shuffle_beehives", "Obj_Plant_Grass_": "shuffle_grass"}


def breakable_setting(actor):
    return next((s for prefix, s in BREAKABLE_SETTINGS.items() if actor.startswith(prefix)), "shuffle_rocks")


TOKEN = "Obj_Token_Gold"
TOKEN_MODES = ("off", "dungeons", "overworld", "all")
ACCEPTS = {"chest": "chest", "floor": "floor", "rupee": "floor", "breakable": "floor", "shop": "shop",
           "skulltula": "floor", "scrub": "scrub", "heart": "floor", "rock": "floor"}
BREAK_KINDS = ("breakable", "rock")
OPEN_FOUNTAIN_RULES = {
    "GreatFairyDin": "C_HC & Lullaby",
    "GreatFairyFarore": "(C_ZF | A_ZF) & Lullaby",
    "GreatFairyNayru": "(C_Colossus | A_Colossus) & Lullaby",
    "GreatFairyMagic": "(C_DMTSummit | A_DMTSummit) & Lullaby",
    "GreatFairyDoubleMagic": "(C_DMCLower | A_DMCLower) & Lullaby",
    "GreatFairyDoubleDefense": "adult & Lullaby",
}
FOUNTAIN_BLOCKERS = {
    "DeathMountainCrater": [12575210264974120106],
    "DeathMountainTrail": [9992988226173974680],
    "DesertColossus": [8191645511991490894],
    "GanonCastle": [13713923972504494620],
    "HyruleCastle": [11346065304694434564],
    "ZoraFountain": [15706960959866666216],
}
NIGHT_SKULLTULA = "Enemy_Skulltula_Gold_Nocturnal"
NIGHT_LOGIC = "Logic/Gimmick_Nighttime_Skulltula_Gold_Appear_05a9.logic.module.ainb"
SPIDER_NODE = "ActorLogicEnemySkulltulaGold"
GATE_SHUTTER = "Obj_Kakariko_SwitchShutter_A_01"
GATE_OPEN_FLAG = "Npc_Hylia_Soldier_003_GateOpen"
GATE_STEM = "KakarikoVillage_Child_Static"
SARIA_HOLDER = "Npc_Kokiri_Saria_Child_OcarinaHolder"
SARIA_BRIDGE = "KokiriForest_ArriveLostWood"
MIDO_MOURNS = "KokiriForest_Get_StoneOfForest_Completed_Event"
ZELDA_LETTER_FLAG = "IsGet.Item_ZeldaLetter"
SARIA_SCHEDULE = [
    # (the game's flag, ours, what else counts, the files that check it)
    ("DoorOfTime_IsAfter_Step01_Exp", "Rando_Saria_WaitsInMeadow_Exp", [ZELDA_LETTER_FLAG],
     ["Logic/SacredForestMeadow_Child_Prefab_3265.logic.module.ainb",
      "Logic/SacredForestMeadow_Child_Prefab_bbc3.logic.module.ainb"]),
    ("Goto_HyruleCastle_IsCompleted_Exp", "Rando_Saria_NoLongerInHerHome_Exp",
     [ZELDA_LETTER_FLAG, "HavePlayedEvent.Dm_Kokiri_0150"],
     ["Logic/KokiriForest_Child_Level_Npc_Kokiri_Saria_Child_a766.logic.module.ainb"]),
]
ROCK_YARD = {"13321954940214063371", "16857565298886773615", "13002777795600434992", "17186151219195818834",
             "6429280567576879719", "4182932136190668163", "7243630621233515413", "8795160036094865435",
             "12045642716728132811", "13219695470225186387", "4164292104786619976", "16780156705177292663",
             "2661037609348760452"}
BREAKABLE_DROP_ONLY = ("Obj_Kokiri_Beehive_",)
SCRUB_FALLBACK = "Item_StickBag_Medium"


def key_spots(settings):
    return keys.spots(settings, load_locations(), enabled)


CASTLE_GIFTS = ("MalonEgg", "ZeldaLetter")
MASK_OF_TRUTH = "MaskOfTruth"


def _one_spot(dicts):
    """Each spot the game holds more than once as a single one, with every copy's hash so all of them get its item."""
    by_hash = {d["hash"]: d for d in dicts}
    merged, extra = {}, set()
    for group in ONE_SPOT:
        copies = [by_hash[h] for h in group if h in by_hash]
        if len(copies) > 1:
            variants = sorted({v for d in copies for v in d["variants"]})
            merged[copies[0]["hash"]] = {**copies[0], "hashes": [d["hash"] for d in copies], "variants": variants,
                                         "copies": copies[1:]}
            extra |= {d["hash"] for d in copies[1:]}
    return [merged.get(d["hash"], d) for d in dicts if d["hash"] not in extra]


def build_locations(settings):
    out = []
    old = settings.spots_before_fix
    old_pool = settings.pool_before_fix
    key_hashes = {d["hash"] for d in key_spots(settings)}
    blockers = {str(h) for hashes in FOUNTAIN_BLOCKERS.values() for h in hashes} \
        if settings.open_fairy_fountains else set()
    kept = [d for d in load_locations() if logic.is_shuffled(d, d["hash"] in key_hashes, old_pool)
            and str(d["hash"]) not in blockers and str(d["hash"]) not in ROCK_YARD]
    if not old:
        kept = _one_spot([d for d in kept if logic.check_key(d) not in logic.GONE_SPOTS])
    for d in _merge_age_twins(kept) if settings.merge_age_twins else kept:
        if d["kind"] == "floor":
            if d["actor"] == logic.FLOOR_KEY:
                d = {**d, "item": keys.SMALL_KEY}
            elif d["actor"] not in FLOOR_ACTORS:
                continue
            else:
                d = {**d, "item": FLOOR_ACTORS[d["actor"]]}
        accepts = ACCEPTS[d["kind"]]
        anything = FLOOR_KINDS + BREAK_KINDS + (("skulltula",) if settings.big_anywhere else ())
        if accepts == "floor" and settings.small_anything and d["kind"] in anything:
            accepts = "floor_any"
        safe = settings.safe_breakables and d["kind"] in BREAK_KINDS
        if settings.big_anywhere:
            safe = safe and d["actor"].startswith(BREAKABLE_DROP_ONLY)
        rule = logic.location_rule(d, settings.logic, settings.old_crater, old, settings.old_ledges, settings.old_roof,
                                   not old_pool, settings.cavern_before_fix)
        loc = Location(d, rule, accepts, safe=safe)
        loc.lift_guard = not settings.big_anywhere
        loc.junk_only = not settings.cavern_before_fix and logic.check_key(d) in logic.WIRED_ROCKS
        loc.takes_standins = accepts == "floor_any" and not safe and not loc.junk_only and _takes_standins(settings, d)
        if not enabled(settings, d):
            if d["item"] not in logic.PROGRESSION:
                continue
            loc.fixed, loc.item = True, d["item"]
        out.append(loc)
    for npc in NPC_GIFTS + (songs.gift_npcs(not old_pool) if settings.songs_anywhere else []):
        if settings.met_zelda and npc["id"] in CASTLE_GIFTS:
            continue
        d = {"kind": "npc", "area": npc["area"], "item": npc["item"], "npc": npc, "variants": [], "room": None}
        rule = OPEN_FOUNTAIN_RULES.get(npc["id"], npc["rule"]) if settings.open_fairy_fountains else npc["rule"]
        loc = Location(d, logic.rule("true" if settings.logic == "none" else rule), npc["accepts"])
        optional = npc.get("setting")
        locked = npc["id"] == "GerudoCard" and settings.gerudo_fortress == "open"
        if not settings.shuffle_npcs or (optional and not getattr(settings, optional)) or locked:
            loc.fixed, loc.item = True, npc["item"]
        # The seller gives it when you pay for the last mask, which Complete Mask Quest skips. Its rule is false, so only
        # junk goes there; the spot stays in the list so no item moves, but the tracker and the map leave it out.
        loc.out_of_reach = settings.mask_quest and npc["id"] == MASK_OF_TRUTH
        out.append(loc)
    return out


def expert_prizes(settings):
    if not settings.shuffle_npcs:
        return []
    names, weights = zip(*EXPERT_PRIZES)
    out = []
    for npc in EXPERT_GIFTS:
        if not getattr(settings, npc["setting"]):
            continue
        d = {"kind": "npc", "area": npc["area"], "item": npc["item"], "npc": npc, "variants": [], "room": None}
        rule = logic.rule("true" if settings.logic == "none" else npc["rule"])
        item = random.Random(f"expert-{settings.seed}-{npc['id']}").choices(names, weights)[0]
        out.append(Location(d, rule, npc["accepts"], item=item))
    return out


def _age_of(d):
    ages = {v.split("_")[0] for v in d["variants"]}
    return next(iter(ages)) if len(ages) == 1 and ages <= {"Child", "Adult"} else None


def _merge_age_twins(dicts):
    out, twins = [], {}
    for d in dicts:
        age = _age_of(d) if d["kind"] in BREAK_KINDS and d["hash"] not in UNDERWATER | GATED else None
        key = (d["area"], d["kind"], d["actor"], d["item"], tuple(d["pos"]))
        other = twins.get(key)
        if age and other and _age_of(other) not in (None, age):
            other["hashes"] = other.get("hashes", [other["hash"]]) + d.get("hashes", [d["hash"]])
            other["variants"] = sorted(set(other["variants"]) | set(d["variants"]))
            continue
        if age:
            d = dict(d)
            twins.setdefault(key, d)
        out.append(d)
    return out


def _takes_standins(settings, d):
    part = "skull" if d["kind"] == "skulltula" else "pots" if d["kind"] in BREAK_KINDS else "floor"
    return settings.big_anywhere and _spots(settings, part) and d.get("hash") not in UNDERWATER | GATED \
        and not (d.get("actor") == HEART_CONTAINER and d["area"] in BOSS_OUT)


def holds_progressive(loc):
    if loc.data["kind"] == "npc":
        return progressive.can_hold_npc(loc.data["npc"])
    if loc.data["kind"] != "chest" or loc.accepts != "chest":
        return False
    event = loc.data.get("event")
    return loc.data.get("actor", "").removesuffix("_NoBake") in keys.CHESTS and \
        (not event or bool(ITEM_GET_EVENT.search(event)))


def make_progressive(locations, pool, skip=()):
    stuck = {progressive.CHAIN_OF[l.item] for l in locations
             if l.fixed and l.item in progressive.CHAIN_OF and not holds_progressive(l)} | set(skip)
    chains = {item: chain for item, chain in progressive.CHAIN_OF.items() if chain not in stuck}
    numberer = progressive.Numberer()
    for loc in locations:
        if loc.fixed and loc.item in chains:
            loc.item = numberer.take(chains[loc.item])
    pool = [numberer.take(chains[i]) if i in chains else i for i in pool]
    for chain, total in numberer.counts.items():
        for n in range(1, total + 1):
            name = progressive.item(chain, n)
            logic.PROGRESSION[name] = progressive.token(name)
    logic.extend_events(progressive.logic_events(numberer.counts))
    return pool


def recoverable(item):
    if item in (*HEART_ITEMS, TOKEN) or standins.is_standin(item):
        return False
    return not pickups.is_pickup(item) or item in TRACKED


def compatible(loc, item):
    if item == loc.data.get("item") and not loc.takes_standins:
        return True
    if loc.safe and not recoverable(item):
        return False
    if loc.junk_only and (item in TRACKED or not recoverable(item)):
        return False
    if loc.accepts in ("floor", "floor_any") and loc.data.get("hash") in UNDERWATER:
        return item.startswith("Obj_") and item not in HEART_ITEMS
    if progressive.is_prog(item):
        return holds_progressive(loc) or loc.takes_standins
    if keys.is_key(item):
        return loc.takes_standins or \
            keys.fits(loc, item, lambda event: not event or bool(ITEM_GET_EVENT.search(event)))
    if loc.accepts == "shop":
        if item.startswith(ADULT_SHOP_ITEMS) and not any("Adult" in v for v in loc.data["variants"]):
            return False
        return item.startswith("Shop_")
    if item.startswith("Shop_"):
        return False
    if item in DUNGEON_ITEMS:
        return False
    if item == TOKEN and loc.data["kind"] == "npc":
        return False
    if loc.accepts == "scrub":
        return item.startswith("Item_") and not item.startswith("Item_Dungeon_") or item in HEART_ITEMS
    if loc.accepts == "pouch":
        return (item.startswith("Item_") and not item.startswith("Item_Dungeon_")) or item in POUCH_JUNK \
            or item in HEART_ITEMS
    if loc.accepts == "floor":
        if loc.data.get("actor") == pickups.LIFT_ROCK and item in HEART_ITEMS:
            return False
        return item.startswith("Obj_")
    if loc.accepts == "floor_any":
        if item.startswith(NO_PICKUP):
            return loc.takes_standins
        if item.startswith("Item_") and "Bundle_" in item:
            return False
        if loc.lift_guard and loc.data.get("actor") == pickups.LIFT_ROCK and pickups.is_pickup(item) \
                and item not in TRACKED:
            return False
        return item.startswith(("Obj_", "Item_")) and not item.startswith("Item_Dungeon_")
    if loc.accepts == "flagged":
        return item in FLAGGED and item not in HEART_ITEMS and not item.startswith(("Obj_", "TBox_"))
    return not item.startswith("Obj_") or item in HEART_ITEMS


def collect(locations, start_items):
    """Collects every reachable placed item, returning the final state and the spheres."""
    state = logic.expand(start_items)
    taken = set()
    spheres = []
    while True:
        sphere = [l for l in locations if id(l) not in taken and l.item and l.rule(state)]
        if not sphere:
            return state, spheres
        for l in sphere:
            taken.add(id(l))
        found = [l for l in sphere if l.item in logic.PROGRESSION]
        spheres.append(found)
        state = logic.expand(state | {logic.PROGRESSION[l.item] for l in found})


def required_locations(result):
    """Locations whose item the seed can't be finished without (the Way of the Hero), worked out once per seed."""
    if result.required is None:
        result.required = hints.required(result, collect)
    return result.required


BOW = "Item_Range_Bow"
MAGIC_ARROWS = ("Item_Arrow_Fire", "Item_Arrow_Ice", "Item_Arrow_Light")


def sphere_of(locations, start_items):
    state = logic.expand(start_items)
    order = {}
    depth = 0
    while True:
        sphere = [l for l in locations if id(l) not in order and l.item and l.rule(state)]
        if not sphere:
            return order
        for l in sphere:
            order[id(l)] = depth
        depth += 1
        state = logic.expand(state | {logic.PROGRESSION[l.item] for l in sphere if l.item in logic.PROGRESSION})


def arrows_after_bow(rng, locations, start):
    order = sphere_of(locations, start)
    bows = [order[id(l)] for l in locations
            if (l.item == BOW or progressive.chain_of(l.item) == "Bow") and id(l) in order]
    if not bows:
        return True
    bow = min(bows)
    for loc in [l for l in locations if l.item in MAGIC_ARROWS and order.get(id(l), bow + 1) <= bow]:
        later = [l for l in locations if order.get(id(l), -1) > bow and not l.fixed
                 and l.item not in logic.PROGRESSION and l.item not in MAGIC_ARROWS
                 and compatible(l, loc.item) and compatible(loc, l.item)]
        if not later:
            FAILURES["magic arrows before bow"] += 1
            return False
        other = rng.choice(later)
        loc.item, other.item = other.item, loc.item
    return True


def generate(settings, attempts=200):
    FAILURES.clear()
    rng = random.Random(settings.seed)
    key_items = keys.pool(key_spots(settings))
    for item in key_items:
        logic.PROGRESSION[item] = keys.token(item)
    small_keys, boss_keys = keys.rules(key_items)
    new_pool = not settings.pool_before_fix
    if settings.songs_anywhere:
        logic.PROGRESSION.update(songs.tokens(new_pool))
    for _ in range(attempts):
        if settings.songs_anywhere:
            song_map = {}
            overrides = {event: "false" for event in songs.tokens(new_pool).values()}
        else:
            song_map = songs.shuffle(rng) if settings.shuffle_songs else {}
            overrides = songs.event_rules(song_map)
        if settings.spots_before_fix:
            overrides.update(logic.OLD_EVENTS)
        trials = [t for t in TRIALS if t not in cleared_trials(settings)]
        logic.configure(overrides, settings.bridge, trials, small_keys, boss_keys, hookshot=new_pool,
                        old_cavern=settings.cavern_before_fix)
        locations = build_locations(settings)
        place_dungeon_items(rng, locations)
        pool = [l.data["item"] for l in locations if not l.fixed and l.data["item"] not in DUNGEON_ITEMS
                and l.data["item"] not in (None, "None", keys.SMALL_KEY, keys.BOSS_KEY)]
        # Before adjust_pool, so Plentiful doesn't hand out a spare of something you already start with.
        for item in starting.pool_items(settings):
            if item in pool:
                pool[pool.index(item)] = rng.choice(CHEST_JUNK)
        pool = adjust_pool(rng, pool, settings.item_pool) + key_items
        if settings.ammo_needs_holder:
            pool = [rng.choice(CHEST_JUNK) if i.startswith(WORLD_AMMO) else i for i in pool]
        if settings.progressive_items:
            pool = make_progressive(locations, pool, (() if settings.shuffle_ocarinas else ("Ocarina",))
                                    + (() if new_pool else ("Hookshot",)))
        rng.shuffle(pool)
        start = settings.start_state()
        if fill(rng, locations, pool, settings.traps, start, settings.rupoors or settings.big_anywhere,
                settings.ammo_needs_holder):
            hatch_moved_egg(locations)
            if settings.logic != "none" and not arrows_after_bow(rng, locations, start):
                continue
            if settings.boss_keys == "dungeon":
                shuffle_boss_keys(rng, locations, settings)
            state, spheres = collect(locations, start)
            if settings.logic == "none" or "Ganon" in state:
                return Result(settings, locations + expert_prizes(settings), spheres, songs=song_map)
            FAILURES["not beatable"] += 1
    raise RuntimeError("These settings leave too few places to put the items a beatable seed needs. Turn a few "
                       "of the shuffle options back on (chests, floor items or shops help the most) and try again. "
                       f"Details: {failure_details()}")


def failure_details():
    """The items that were hardest to place, by name, for the error message and bug reports."""
    return ", ".join(f"{places.item_name(k) if k in logic.PROGRESSION else k} ({n})" for k, n in FAILURES.most_common(4))


def hatch_moved_egg(locations):
    for loc in locations:
        if loc.item == WEIRD_EGG and loc.data["item"] != WEIRD_EGG:
            loc.item = WAKE_UP_CUCCO


def guard_egg_hatch(flow):
    fc = flow.flowchart
    entry = next(e for e in fc.entry_points if e.name == "EggHatch")
    pouch_check = next(ev.data for ev in fc.events if isinstance(ev.data, SwitchEvent)
                       and ev.data.actor_query.v.v == "EventQueryIsExistInPouch")
    ev = Event()
    ev.name = "Rando_EggHatch_HasEgg"
    ev.data = SwitchEvent()
    ev.data.actor = make_rindex(pouch_check.actor.v)
    ev.data.actor_query = make_rindex(pouch_check.actor_query.v)
    params = Container()
    params.data.update({"Actor": WEIRD_EGG, "Num": 1})
    ev.data.params = params
    ev.data.cases = {0: make_index(entry.main_event.v)}
    fc.events.append(ev)
    entry.main_event = make_index(ev)


def add_expert_prize(game, fc, npc):
    spec = npc["expert"]
    events = {ev.name: ev for ev in fc.events}
    data = keys._data_actor(game, fc)
    give = keys._copy_event(events[spec["template"]])
    give.name = next(iter(npc["events"]))
    got = keys._action(data, keys._find_action(data, "EventTriggerSetGameDataBool"),
                       keys._game_data(spec["flag"], True), events[spec["after"]])
    got.name = f"{give.name}_Got"
    give.data.nxt = make_index(got)
    check = keys._if_false(data, keys._find_query(data, "EventQueryIsGameDataBool"), spec["flag"],
                           events[spec["payout"]], give)
    check.name = f"{give.name}_Check"
    events[spec["talk"]].data.nxt = make_index(check)
    fc.events += [check, give, got]


def _water_step_exp(step):
    return f"Rando_WaterStep_After_{step}"


def water_story_forward_only(game, builder):
    exps = {}
    for name in WATER_STEP_FLOWS:
        path = f"Event/EventFlow/{name}.bfevfl.zs"
        f = evfl.EventFlow()
        f.read(builder.current(path))
        fc = f.flowchart
        data = keys._data_actor(game, fc)
        query = keys._find_query(data, "EventQueryIsGameDataBoolExp")
        for ev in list(fc.events):
            d = ev.data
            if not (isinstance(d, ActionEvent) and d.actor_action.v.v == "EventExecuteProgressChallengeStep"
                    and d.params and str(d.params.data.get("ChallengeName")) == WATER_CHALLENGE):
                continue
            step = str(d.params.data["StepName"])
            exps[_water_step_exp(step)] = [[BOOL_EXP_PUSH_ENUM, STORY_ENUMS["water"]],
                                           [BOOL_EXP_ENUM_AFTER, mmh3.hash(step, signed=False)]]
            moved = keys._copy_event(ev)
            moved.name = f"{ev.name}_RandoStep"
            fc.events.append(moved)
            after = d.nxt.v
            ev.data = keys._if_false(data, query, _water_step_exp(step), after, moved).data
            ev.data.params.data.pop("Index")
            if after is None:
                del ev.data.cases[0]
        out = io.BytesIO()
        f.write(out)
        builder.put(path, out.getvalue())
    add_bool_exps(builder, exps)


DAMPE_FLOW = "MiniGame_DampeRace"
DAMPE_PRIZE_FLAG = "Rando_DampeRace_FirstPrize"
# Marks the first prize chest as opened: it runs right after that chest opens, whatever it held.
DAMPE_PRIZE_OPENED = "Event201"
DAMPE_ITEM_QUERIES = {"EventQueryIsExistInPouch": "Actor", "EventQueryCheckIsGet": "ActorName"}
DAMPE_ITEMS = ("Item_Hookshot", "Item_Longshot")
DAMPE_ASKS = 11


def dampe_prizes_anywhere(game, builder):
    """Dampé's race knows its first prize is won because you have the Hookshot (or the Longshot): from then on it races
    you for the second prize and counts your wins. Its prizes can be anything and the Hookshot can be anywhere, so it
    asks a flag instead, which opening the first prize chest sets. A first prize chest that still holds the Hookshot
    sets both at once, as before."""
    path = f"Event/EventFlow/{DAMPE_FLOW}.bfevfl.zs"
    f = evfl.EventFlow()
    f.read(builder.current(path))
    fc = f.flowchart
    data = keys._data_actor(game, fc)
    is_bool = keys._find_query(data, "EventQueryIsGameDataBool")
    asked = 0
    for ev in fc.events:
        d = ev.data
        if not isinstance(d, SwitchEvent) or d.params is None:
            continue
        field = DAMPE_ITEM_QUERIES.get(d.actor_query.v.v)
        if field is None or str(d.params.data.get(field)) not in DAMPE_ITEMS:
            continue
        d.actor = make_rindex(data)
        d.actor_query = make_rindex(is_bool)
        params = Container()
        params.data.update({"GameDataName": DAMPE_PRIZE_FLAG, "Index": -1})
        d.params = params
        asked += 1
    if asked != DAMPE_ASKS:
        raise LookupError(f"{DAMPE_FLOW} asks about the Hookshot {asked} times, not {DAMPE_ASKS}")
    keys.set_flag_before(game, fc, DAMPE_PRIZE_OPENED, DAMPE_PRIZE_FLAG)
    out = io.BytesIO()
    f.write(out)
    builder.put(path, out.getvalue())
    add_flags(builder, [DAMPE_PRIZE_FLAG])


def adjust_pool(rng, pool, mode):
    pool = list(pool)
    if mode == "plentiful":
        extras = sorted({i for i in pool if i in logic.PROGRESSION and not i.startswith("Shop_")})
        junk = [n for n, i in enumerate(pool) if i in CHEST_JUNK]
        rng.shuffle(junk)
        for item, n in zip(extras, junk):
            pool[n] = item
    elif mode == "scarce":
        hearts = [n for n, i in enumerate(pool) if i == "Obj_Heart_Piece"]
        for n in rng.sample(hearts, len(hearts) // 2):
            pool[n] = rng.choice(CHEST_JUNK)
    return pool


def shuffle_boss_keys(rng, locations, settings):
    for d in load_locations():
        if d["item"] != BOSS_KEY or d["kind"] != "chest" or d["area"] == "InsideGanonCastle":
            continue
        room_rule = logic.ROOM_RULES.get((d["area"], d["room"]))
        options = [l for l in locations if not l.fixed and l.data["kind"] == "chest" and l.data["area"] == d["area"]
                   and logic.ROOM_RULES.get((d["area"], l.data["room"])) == room_rule]
        if not options:
            continue
        other = rng.choice(options)
        home = Location(d, logic.location_rule(d, settings.logic), "chest", item=other.item)
        other.item = BOSS_KEY
        locations.append(home)


def place_dungeon_items(rng, locations):
    for loc in [l for l in locations if not l.fixed and l.data["item"] in DUNGEON_ITEMS]:
        home = [l for l in locations if l.item is None and not l.fixed and l.data["area"] == loc.data["area"]
                and (l.data["kind"] == "chest" or l.takes_standins)]
        rng.choice(home).item = loc.data["item"]


def place_randomly(rng, locations, item):
    options = [l for l in locations if l.item is None and compatible(l, item)]
    if not options:
        return False
    rng.choice(options).item = item
    return True


def place_or_swap(rng, locations, item):
    if place_randomly(rng, locations, item):
        return True
    empty = [l for l in locations if l.item is None]
    taken = [l for l in locations if l.item is not None and not l.fixed and compatible(l, item)]
    rng.shuffle(taken)
    for loc in taken:
        spots = [e for e in empty if compatible(e, loc.item)]
        if spots:
            rng.choice(spots).item = loc.item
            loc.item = item
            return True
    return False


def fill(rng, locations, pool, trap_setting="off", start=frozenset(), rupoors=False, no_ammo=False):
    counts = collections.Counter(pool)
    progression, seen = [], set()
    for item in pool:
        key = logic.PROGRESSION.get(item)
        if key and key not in seen:
            seen.add(key)
            progression.append(item)
    rest = list(pool)
    for item in progression:
        rest.remove(item)
    uniques = [i for i in rest if counts[i] == 1 and i in FLAGGED and not i.startswith(("Obj_", "TBox_"))]
    for item in uniques:
        rest.remove(item)
    hearts = [i for i in rest if i in (*HEART_ITEMS, TOKEN)]
    rest = [i for i in rest if i not in (*HEART_ITEMS, TOKEN)]

    remaining = list(progression)
    while remaining:
        item = remaining.pop()
        state, _ = collect(locations, set(start) | {logic.PROGRESSION[i] for i in remaining})
        options = [l for l in locations if l.item is None and compatible(l, item) and l.rule(state)]
        if not options:
            FAILURES[item] += 1
            return False
        flagged = [l for l in options if l.accepts == "flagged"]
        rng.choice(flagged if flagged and rng.random() < 0.15 else options).item = item

    for slot in [l for l in locations if l.item is None and l.accepts == "flagged"]:
        pick = next((i for i in uniques if compatible(slot, i)), None)
        if pick is None:
            FAILURES["empty great fairy"] += 1
            return False
        uniques.remove(pick)
        slot.item = pick
    for item in uniques:
        if not place_randomly(rng, locations, item):
            FAILURES[f"no room for {item}"] += 1
            return False
    for item in hearts:
        if not place_or_swap(rng, locations, item):
            FAILURES[f"no room for {item}"] += 1
            return False

    chest_junk = [i for i in rest if not i.startswith(("Obj_", "Shop_"))]
    shop_junk = [i for i in rest if i.startswith("Shop_")]
    shop_junk.sort(key=lambda it: not it.startswith(ADULT_SHOP_ITEMS))
    for item in shop_junk:
        if not place_randomly(rng, locations, item):
            FAILURES["shop"] += 1
            return False
    rng.shuffle(chest_junk)
    for slot in [l for l in locations if l.item is None and l.accepts == "scrub"]:
        pick = next((i for i in chest_junk if compatible(slot, i)), None)
        if pick:
            chest_junk.remove(pick)
        slot.item = pick or SCRUB_FALLBACK
    if any(l.takes_standins for l in locations):
        for item in [i for i in chest_junk if i.startswith("Item_")]:
            if place_randomly(rng, locations, item):
                chest_junk.remove(item)
    junk = [(n, w) for n, w in FLOOR_JUNK if not (no_ammo and n.startswith(WORLD_AMMO))]
    floor_names, floor_weights = zip(*junk + ([(pickups.RUPOOR, RUPOOR_WEIGHT)] if rupoors else []))
    trap_rate = TRAP_RATES.get(trap_setting, 0.0)
    for slot in [l for l in locations if l.item is None]:
        if slot.accepts in ("floor", "floor_any"):
            if rng.random() < trap_rate:
                trap = rng.choice(TRAPS)
                # Dampé's prize is the one gift that takes floor items. His events name the prize to show it, and an
                # enemy name there is untested, so he hands over a Rupoor. Drawing the trap anyway keeps every other
                # seed the same as before.
                slot.item = pickups.RUPOOR if slot.data["kind"] == "npc" else trap
            else:
                slot.item = rng.choices(floor_names, floor_weights)[0]
        elif slot.accepts == "chest":
            if rng.random() < trap_rate:
                slot.item = pickups.RUPOOR
            else:
                slot.item = chest_junk.pop() if chest_junk else rng.choice(CHEST_JUNK)
        elif slot.accepts == "pouch":
            slot.item = rng.choice(POUCH_JUNK)
        else:
            FAILURES[f"unfilled {slot.accepts}"] += 1
            return False
    return True


def pot_traps(settings):
    """The dungeon pots outside the item pool that hold a trap, as {the pot's number: the trap}.

    Every pot rolls its own dice, so this moves no items, and a higher setting only adds traps to a seed."""
    rate = TRAP_RATES.get(settings.pot_traps, 0.0)
    traps = {}
    for pots in TRAP_POTS.values():
        for hash_ in pots["dry"] + pots["wet"]:
            rng = random.Random(f"pot trap {settings.seed}-{hash_}")
            if rng.random() < rate:
                traps[hash_] = rng.choice(TRAPS) if hash_ in pots["dry"] else pickups.RUPOOR  # no enemies in the water
    return traps


def set_pot_traps(builder, traps):
    for name, pots in TRAP_POTS.items():
        if traps.keys().isdisjoint(pots["dry"] + pots["wet"]):
            continue
        for actor in builder.placement(f"Banc/{name.rsplit('_', 1)[0]}/{name}.bcett.byml.zs")["Actors"]:
            trap = traps.get(int(actor["Hash"]))
            if trap:
                dyn = actor.setdefault("Dynamic", {})
                dyn.pop("Drop__DropTable", None)
                dyn["Drop__DropActor"] = trap


def is_special(loc, seed):
    if loc.item in JUNK_SMALL:
        return False
    if loc.item in TRAPS:
        return random.Random(f"{seed}-{loc.data['hash']}").random() < FAKE_RATE
    return True


def _set_param(params, key, value):
    current = params.data[key]
    if hasattr(current, "v"):
        current.v = value
    else:
        params.data[key] = value


def set_flag_defaults(builder, flags, section="Bool"):
    entries = builder.placement(GAMEDATA)["Data"][section]
    wanted = {mmh3.hash(name, signed=False): value for name, value in flags.items()}
    for entry in entries:
        value = wanted.get(int(entry.get("Hash", -1)))
        if value is not None:
            entry["DefaultValue"] = value


def unsaved_flags(builder, names):
    wanted = {mmh3.hash(name, signed=False) for name in names}
    for entry in builder.placement(GAMEDATA)["Data"]["Bool"]:
        if int(entry.get("Hash", -1)) in wanted:
            entry["SaveFileIndex"] = -1


def _saved_counts(data):
    counts = {}
    for section, entries in data.items():
        if section == "Bool64bitKey" or not isinstance(entries, list):
            continue
        for entry in entries:
            index = int(entry.get("SaveFileIndex", -1)) if isinstance(entry, dict) else -1
            if index >= 0:
                counts[index] = counts.get(index, 0) + 1
    return counts


def fit_save_layout(game, builder):
    root = builder.placement(GAMEDATA)
    vanilla = _saved_counts(byml.loads(game.read(GAMEDATA))[0]["Data"])
    meta = root["MetaData"]
    for index, count in _saved_counts(root["Data"]).items():
        grow = 8 * (count - vanilla.get(index, 0))
        if not grow:
            continue
        for key in ("SaveDataOffsetPos", "SaveDataSize"):
            meta[key][index] = type(meta[key][index])(int(meta[key][index]) + grow)
        if grow > 0:
            for key in ("AllDataSaveOffset", "AllDataSaveSize"):
                meta[key] = type(meta[key])(int(meta[key]) + grow)


def chest_model(gyaml, item, mode):
    base, bake = (gyaml[:-len("_NoBake")], "_NoBake") if gyaml.endswith("_NoBake") else (gyaml, "")
    if mode == "vanilla" or base not in CHEST_SIZES.values():
        return gyaml
    key = keys.parse(item)
    big = mode == "match" and (item in logic.PROGRESSION or item == BOSS_KEY) and not (key and key[0])
    return CHEST_SIZES["big" if big else "small"] + bake


def set_enum_defaults(builder, steps):
    # The game reads an enum's DefaultValue only as a U32 (or a positive Int). The Values list holds U64s, and a U64
    # default is skipped without a word, so the enum starts at a raw 0 instead: a quest that never started.
    for entry in builder.placement(GAMEDATA)["Data"]["Enum"]:
        step = steps.get(int(entry.get("Hash", -1)))
        if step is not None and step in entry["RawValues"]:
            entry["DefaultValue"] = byml.U32(int(entry["Values"][entry["RawValues"].index(step)]))


QUEST_TABLE = "RSDB/Challenge.Product.111.rstbl.byml.zs"
SKIP_AHEAD = "Rando_SkipAhead"  # always true, and never saved, so it holds in every save


def skip_ahead(builder, steps):
    """A quest a setting starts further along also catches up in a game that's already going. While a quest is on a
    step whose ForceProgressGameData flag is true, the game moves it on, every frame, to the next step without one. Put
    that on every step before the one the setting starts at, and a save from an older mod, where the start didn't take,
    gets there by itself, the first time it's loaded with this one."""
    rows = builder.placement(QUEST_TABLE)
    marked = False
    for row in rows:
        quest = row["__RowId"].rsplit("/", 1)[-1].split(".")[0]
        start = steps.get(mmh3.hash(f"Step_{quest}", signed=False))
        names = [s["Name"] for s in row.get("Steps", [])]
        if start is None or (start not in names and start != "Complete"):
            continue
        before = names[:names.index(start)] if start in names else names
        for step in row["Steps"]:
            if step["Name"] in before and step["Name"] not in ("NotReady", "Complete"):
                if step.get("ForceProgressGameData"):
                    raise LookupError(f"{quest} {step['Name']} already moves on by itself")
                step["ForceProgressGameData"] = SKIP_AHEAD
                marked = True
    if marked:
        add_flags(builder, [SKIP_AHEAD], default=True)
        unsaved_flags(builder, [SKIP_AHEAD])


def cleared_trials(settings):
    order = list(TRIALS)
    random.Random(f"trials-{settings.seed}").shuffle(order)
    return order[:6 - max(0, min(6, int(settings.trials)))]


AREA_INTROS = ["Dm_DeathMtCrater_0000", "Dm_DeathMtTrail_0000", "Dm_Deku_0000", "Dm_DesertColossus_0000",
               "Dm_DodongoCave_0000", "Dm_ForestTemple_0000", "Dm_GanonCastle_0000", "Dm_GerudoValley_0000",
               "Dm_Gerudo_0000", "Dm_Goron_0000", "Dm_Graveyard_0000", "Dm_HrlCastle_0000", "Dm_HrlCastle_0005",
               "Dm_HrlField_0000", "Dm_InsideGanonCastle_0003", "Dm_InsideJabu_Jabu_0000", "Dm_Kakariko_0000",
               "Dm_Kokiri_0045", "Dm_LakeHrl_0000", "Dm_LakeHrl_0003", "Dm_LakeHrl_0005", "Dm_LonLon_0010",
               "Dm_TimeTemple_0000", "Dm_TimeTemple_0065", "Dm_ZoraFountain_0000", "Dm_Zora_0000"]


VISIT_LOCATIONS = ["BottomOfTheWell", "DeathMountainCrater", "DeathMountainTrail", "DesertColossus", "DodongoCavern",
                   "DreamWorld", "FireTemple", "ForestTemple", "GanonCastle", "GerudoFortress", "GerudoTrainingGround",
                   "GerudoValley", "GoronCity", "Graveyard", "HountedWasteland", "HyruleCastle", "HyruleField",
                   "IceCavern", "IngoRanch", "InsideGanonCastle", "InsideJabuJabuBelly", "InsideTheDekuTree",
                   "KakarikoVillage", "KokiriForest", "LakeHylia", "LonLonRanch", "LostWood", "Market",
                   "SacredForestMeadow", "ShadowTemple", "SpiritTemple", "TimeTemple", "WaterTemple", "ZoraDomain",
                   "ZoraFountain", "ZoraRiver"]


def world_flags(settings):
    bools, ints, enums = {}, {}, {}
    for name in VISIT_LOCATIONS:
        bools[f"IsVisitLocation.{name}"] = True
    if settings.skip_area_intros:
        for name in AREA_INTROS:
            bools[f"HavePlayedEvent.{name}"] = True
    if settings.door_of_time == "open":
        bools[DOOR_OF_TIME] = True
        enums[STORY_ENUMS["sages"]] = "Ready"  # the Master Sword waits for this, see story._open_door
    if settings.met_zelda:
        enums[STORY_ENUMS["castle"]] = "Complete"
        enums[STORY_ENUMS["door_of_time"]] = "Step02"
        for event in ("Dm_HrlCastle_0020", "HyruleCastle_Goto_HyruleCastle_MeetZelda"):
            bools[f"HavePlayedEvent.{event}"] = True
    if settings.kakariko_gate == "open":
        bools[KAKARIKO_GATE] = True
        bools[GATE_OPEN_FLAG] = True
    if settings.zora_fountain == "open":
        enums[STORY_ENUMS["water"]] = "Step07"
    freed = {"fast": 3, "open": 4}.get(settings.gerudo_fortress, 0)
    for n in CARPENTERS[:freed]:
        bools[f"GerudoFortress_IsAfterHelpCarpenter_Npc_Hylia_{n}_Adult"] = True
    if freed:
        ints["GerudoFortress_Meet_FourCarpenter_NumOfCarpenterFound"] = freed
        ints["GerudoFortress_Meet_FourCarpenter_NumOfCarpenterHelped"] = freed
    if settings.gerudo_fortress == "open":
        bools["IsGet.Item_Token_Gerudo"] = True
        ints["PouchData.Item_Token_Gerudo.StockNum"] = 1
        enums[STORY_ENUMS["spirit"]] = "Step02"
        bools["GerudoValley_Npc_Hylia_012_Adult_GarudoIntroduce"] = True
        for n in CARPENTERS:
            bools[f"GerudoFortress_Saved_Npc_Hylia_{n}_Adult"] = True
    if settings.bridge == "open":
        bools["HavePlayedEvent.GanonCastle_Adult_Field_Rainbow"] = True
    cleared = cleared_trials(settings)
    for trial in cleared:
        bools[f"InsideGanonCastle_Dungeon_BarrierRemove_{trial}"] = True
        bools[f"HavePlayedEvent.InsideGanonCastle_Dungeon_BarrierRemove_{trial}"] = True
    if cleared:
        ints["InsideGanonCastle_Dungeon_Barrier_Count"] = 6 - len(cleared)
    if len(cleared) == 6:
        bools["InsideGanonCastle_IsAllBarrierClear"] = True
        bools["HavePlayedEvent.InsideGanonCastle_Dungeon_BarrierRemove_All"] = True
    if settings.ganon_boss_key == "start":
        bools["DungeonInfo.InsideGanonCastle.IsGetBossKey"] = True
    if settings.boss_keys == "start":
        for d in BOSS_DUNGEONS:
            bools[f"DungeonInfo.{d}.IsGetBossKey"] = True
    if settings.small_keys == "keysy":
        for d in KEY_DUNGEONS:
            ints[f"DungeonInfo.{d}.SmallKeyNum"] = KEYSY_COUNT
    for d, n in keys.bonus(key_spots(settings)).items():
        ints[f"DungeonInfo.{d}.SmallKeyNum"] = n
    if settings.free_scarecrow:
        enums[STORY_ENUMS["scarecrow"]] = "Complete"
        bools["IsGet.Item_Melody_ScarecrowSong"] = True
    return bools, ints, enums


def skip_intro(game, builder, settings):
    for path in INTRO_SETTINGS:
        root, version, endian = byml.loads(game.read(path))
        root["Components"].pop("SkipSetting", None)
        builder.put(path, byml.dumps(root, version, endian))


TIME_DOOR = "Obj_TimeTemple_Door_A_01"
TIME_DOOR_BANCS = ["Banc/Market/Market_Child_Static.bcett.byml.zs", "Banc/Market/Market_Adult_Static.bcett.byml.zs"]


def open_time_door(builder):
    for path in TIME_DOOR_BANCS:
        for actor in builder.placement(path)["Actors"]:
            if actor.get("Gyaml") == TIME_DOOR:
                actor["Presence"] = {"FlagName": DOOR_OF_TIME, "IsCheckLazy": False, "IsNegation": True}


def skulltulas_anytime(game, builder):
    """The Gold Skulltulas that only come out at night are out by day too.

    Two things keep them to the night. Their own setting makes them crawl away at dawn. And the logic all 24 of them
    share deletes them until nightfall when you come into an area by day. Only the first used to go, so by day you only
    saw the ones you had stayed the night with. (BZ, December 27, 2026)"""
    for path in game.glob("Banc/*/*.bcett.byml.zs"):
        if NIGHT_SKULLTULA.encode() not in game.read(path):
            continue
        for actor in builder.placement(path).get("Actors", []):
            dyn = actor.get("Dynamic")
            if dyn and dyn.pop(NIGHT_SKULLTULA, None) is not None and not dyn:
                actor.pop("Dynamic")
    a = AINB.from_binary(bytes(builder.current(NIGHT_LOGIC)))
    spider = next(n for n in a.nodes if n.name == SPIDER_NODE)
    inputs = {p.name: p for p in spider.params.bool_inputs}
    if [q.name for q in spider.generic_plugs] != ["Logic_Delete"] or inputs["Logic_Delete"].default_value:
        raise LookupError("the night Gold Skulltulas' logic isn't as expected")
    # Nothing deletes it now, as with the spiders that are always out.
    inputs["Logic_Delete"].source = copy.deepcopy(inputs["RespawnTrigger"].source)
    spider.queries.clear()
    spider.generic_plugs.clear()
    builder.put(NIGHT_LOGIC, bytes(a.to_binary()))


def open_fountains(game, builder):
    for area, hashes in FOUNTAIN_BLOCKERS.items():
        for path in game.glob(f"Banc/{area}/*.bcett.byml.zs"):
            for actor in builder.placement(path).get("Actors", []):
                if int(actor.get("Hash", 0)) in hashes:
                    actor["Presence"] = {"FlagName": skips.SKIP_FLAG, "IsCheckLazy": False, "IsNegation": True}


TRIFORCE_FLOW = "Event/EventFlow/TriForcePoint.bfevfl.zs"
FAIRY_FLOWS = ["Dm_FairyFountain_Din", "Dm_FairyFountain_Power", "Dm_FairyFountain_Frore", "Dm_FairyFountain_Nayru",
               "Dm_FairyFountain_Wisdom", "Dm_FairyFountain_Courage"]
FAIRY_PRICES = [f"GreatFairy_Price{n}" for n in range(1, 7)]  # what the offering question shows, by fountain
FIRST_WALLET = 200  # rupees Item_Wallet_Small holds


def fairies_for_everyone(game, builder):
    """Every Great Fairy answers Zelda's Lullaby, and none asks for more rupees than the first wallet holds.

    The Triforce symbol in a fountain only wakes the fairy on Death Mountain's summit until you own Din's Fire, which in
    the game she gives you; everywhere else Navi says to go there first. And the fairies at the Colossus and Ganon's
    Castle ask for 300 and 500 rupees, which only an Adult's Wallet holds. The logic counts neither (it counts no
    rupees anywhere; scrubs stay under the first wallet too), so both go, in every seed."""
    from evfl.event import SubFlowEvent, SwitchEvent

    f = evfl.EventFlow()
    f.read(builder.current(TRIFORCE_FLOW))
    gates = []
    for ev in f.flowchart.events:
        d = ev.data
        if isinstance(d, SwitchEvent) and d.actor_query.v.v == "EventQueryFairyFountainSelectSpecialAbility":
            for case in d.cases.values():
                gate = case.v.data
                params = dict(gate.params.data) if getattr(gate, "params", None) else {}
                if isinstance(gate, SwitchEvent) and params.get("GameDataName") == "IsGet.Item_DinFire":
                    gates.append(case.v)
    if not gates:
        raise LookupError("TriForcePoint no longer checks Din's Fire where the randomizer expects it")
    for gate in {id(g): g for g in gates}.values():
        _set_param(gate.data.params, "GameDataName", skips.SKIP_FLAG)  # always true: case 0, the fairy wakes
    out = io.BytesIO()
    f.write(out)
    builder.put(TRIFORCE_FLOW, out.getvalue())

    for name in FAIRY_FLOWS:
        path = f"Event/EventFlow/{name}.bfevfl.zs"
        f = evfl.EventFlow()
        f.read(builder.current(path))
        changed = False
        for ev in f.flowchart.events:
            d = ev.data
            params = getattr(d, "params", None)
            if params is None or "Value" not in params.data:
                continue
            value = params.data["Value"]
            value = value.v if hasattr(value, "v") else value
            asks = isinstance(d, SwitchEvent) and d.actor_query.v.v == "EventQueryHasRuppe"
            pays = isinstance(d, SubFlowEvent) and d.entry_point_name == "Pay"
            if asks and value > FIRST_WALLET:
                _set_param(params, "Value", FIRST_WALLET)
                changed = True
            elif pays and -value > FIRST_WALLET:
                _set_param(params, "Value", -FIRST_WALLET)
                changed = True
        if changed:
            out = io.BytesIO()
            f.write(out)
            builder.put(path, out.getvalue())
    prices = {mmh3.hash(n, signed=False) for n in FAIRY_PRICES}
    for entry in builder.placement(GAMEDATA)["Data"]["Int"]:
        if int(entry.get("Hash", -1)) in prices and entry["DefaultValue"] > FIRST_WALLET:
            entry["DefaultValue"] = FIRST_WALLET


def close_kakariko_gate(game, builder):
    path = next(iter(game.glob(f"Banc/KakarikoVillage/{GATE_STEM}.bcett.byml.zs")))
    actors = builder.placement(path)["Actors"]
    if any(a.get("Name", "").startswith("Rando_GateShutter") for a in actors):
        return
    rng = random.Random("Rando_GateShutter")
    for n, src in enumerate([a for a in actors if a.get("Gyaml") == GATE_SHUTTER]):
        h = rng.getrandbits(64)
        actors.append({"Gyaml": GATE_SHUTTER, "Name": f"Rando_GateShutter{n}", "Hash": byml.U64(h),
                       "SRTHash": byml.U32(rng.getrandbits(32)), "Phive": {"Placement": {"ID": byml.U64(h)}},
                       "Rotate": list(src["Rotate"]), "Translate": list(src["Translate"]),
                       "Presence": {"FlagName": GATE_OPEN_FLAG, "IsCheckLazy": False, "IsNegation": True}})


def saria_waits_for_deku(game, builder, skip_gift):
    path = next(iter(game.glob(f"Banc/KokiriForest/{skips.SIGN_STEM}.bcett.byml.zs")))
    wait = {"FlagName": skips.DEKU_DONE, "IsCheckLazy": True, "IsNegation": False}
    gone = {"FlagName": skips.SKIP_FLAG, "IsCheckLazy": False, "IsNegation": True}
    for actor in builder.placement(path)["Actors"]:
        bridge = actor.get("Name") == SARIA_BRIDGE or \
            (actor.get("Dynamic") or {}).get("RequestEventName") == SARIA_BRIDGE
        if bridge:
            actor["Presence"] = dict(gone if skip_gift else wait)
        elif actor.get("Gyaml") == SARIA_HOLDER or \
                (actor.get("Dynamic") or {}).get("RequestEventName") == MIDO_MOURNS:
            actor["Presence"] = dict(wait)


def saria_follows_letter(game, builder):
    """Saria walks to the meadow once you have Zelda's Letter, not only after you meet Zelda.

    The game waits for that meeting, which Skip Zelda skips and a shuffled letter doesn't need, so she'd stay at home
    with whatever she's holding. She leaves her house once she's said goodbye. Our flag names are as long as the game's,
    so they go straight into the files in their place."""
    exps = {}
    for flag, ours, also, paths in SARIA_SCHEDULE:
        values = [[BOOL_EXP_PUSH, mmh3.hash(also[0], signed=False)]]
        for name in also[1:]:
            values += [[BOOL_EXP_PUSH, mmh3.hash(name, signed=False)], [BOOL_EXP_AND]]
        exps[ours] = values + [[BOOL_EXP_PUSH_EXP, mmh3.hash(flag, signed=False)], [BOOL_EXP_OR]]
        old, new = (b"\0" + name.encode() + b"\0" for name in (flag, ours))
        if len(old) != len(new):
            raise ValueError(f"{ours} must be the same length as {flag}")
        for path in paths:
            data = builder.current(path)
            if data.count(old) != 1:
                raise ValueError(f"{flag} is not in the file")
            builder.put(path, data.replace(old, new))
    add_bool_exps(builder, exps)


def _marked(loc, seed):
    item = loc.item or ""
    if not item or item == "None" or item.startswith("Enemy_") or "_Rupee_" in item:
        return False
    if loc.data["kind"] == "shop":
        return item in logic.PROGRESSION
    return True


def _map_key(params, path):
    stem = path.rsplit("/", 1)[-1].split(".")[0]
    parts = stem.split("_")
    for n in range(len(parts), 0, -1):
        key = "_".join(parts[:n])
        if key in params:
            return key
    return None


def _location_areas(game, path, cache):
    folder = path.rsplit("/", 1)[0]
    if folder not in cache:
        areas = []
        for p in game.files:
            if p.startswith(folder + "/") and p.endswith(".bcett.byml.zs"):
                for a in byml.loads(game.read(p))[0].get("Actors", []):
                    if a.get("Gyaml", "").startswith("LocationArea") and (a.get("Dynamic") or {}).get("Location"):
                        areas.append(a)
        areas.sort(key=lambda a: float(a.get("Scale", [1, 1, 1])[0]) * float(a.get("Scale", [1, 1, 1])[2]))
        cache[folder] = areas
    return cache[folder]


def _in_area(area, t):
    c = [float(v) for v in area.get("Translate", [0, 0, 0])]
    s = [float(v) for v in area.get("Scale", [1, 1, 1])]
    dx, dy, dz = t[0] - c[0], t[1] - c[1], t[2] - c[2]
    if (area.get("Dynamic") or {}).get("RigidBodyShapeType") == 3:
        return dx * dx + dz * dz <= s[0] * s[0]
    ry = float((area.get("Rotate") or [0, 0, 0])[1])
    lx = dx * math.cos(ry) - dz * math.sin(ry)
    lz = dx * math.sin(ry) + dz * math.cos(ry)
    return abs(lx) <= s[0] and abs(lz) <= s[2] and abs(dy) <= s[1] * 2


def _map_masks():
    global _MASKS
    if _MASKS is None:
        path = ROOT / "data" / "map_masks.json"
        raw = json.loads(path.read_text()) if path.exists() else {}
        _MASKS = {k: {**v, "bits": base64.b64decode(v["bits"])} for k, v in raw.items()}
    return _MASKS


def _mask_cell(mask, x, z):
    col = int(((x - mask["cx"]) / mask["unit"] + mask["w"] / 2) // mask["cell"])
    row = int(((z - mask["cz"]) / mask["unit"] + mask["h"] / 2) // mask["cell"])
    return col, row


def _drawn(mask, col, row):
    if not (0 <= col < mask["cols"] and 0 <= row < mask["rows"]):
        return False
    n = row * mask["cols"] + col
    return bool(mask["bits"][n >> 3] & (1 << (n & 7)))


def _near_drawn(mask, x, z):
    return _drawn(mask, *_mask_cell(mask, x, z))


def _entrances(game, path, cache):
    folder = path.rsplit("/", 1)[0]
    key = ("entrances", folder)
    if key not in cache:
        found = []
        for p in game.files:
            if p.startswith(folder + "/") and p.endswith(".bcett.byml.zs"):
                for a in byml.loads(game.read(p))[0].get("Actors", []):
                    if a.get("Gyaml") == "EventRequestActor" and \
                            (a.get("Dynamic") or {}).get("RequestEventName") == HOLE_ENTRY:
                        found.append([float(v) for v in a["Translate"]])
        cache[key] = found
    return cache[key]


def _visible_pos(game, key, path, t, cache):
    masks = _map_masks()
    mask = masks.get(key) or masks.get(key + "_Child") or masks.get(key + "_Adult")
    if not mask or _near_drawn(mask, t[0], t[2]):
        return t
    entries = [e for e in _entrances(game, path, cache) if e[1] - t[1] >= ENTRY_DROP
               and math.dist((t[0], t[2]), (e[0], e[2])) <= ENTRY_RANGE and _near_drawn(mask, e[0], e[2])]
    if entries:
        e = min(entries, key=lambda e: math.dist((t[0], t[2]), (e[0], e[2])))
        return [e[0], t[1], e[2]]
    col, row = _mask_cell(mask, t[0], t[2])
    for r in range(1, EDGE_SEARCH + 1):
        ring = [(col + dc, row + dr) for dc in range(-r, r + 1) for dr in range(-r, r + 1) if max(abs(dc), abs(dr)) == r]
        hits = [c for c in ring if _drawn(mask, *c)]
        if hits:
            c, rr = min(hits, key=lambda c: (c[0] - col) ** 2 + (c[1] - row) ** 2)
            return [((c + 0.5) * mask["cell"] - mask["w"] / 2) * mask["unit"] + mask["cx"], t[1],
                    ((rr + 0.5) * mask["cell"] - mask["h"] / 2) * mask["unit"] + mask["cz"]]
    return t


def _area_key(game, params, path, key, t, cache):
    age = "_Adult" if key.endswith("_Adult") else "_Child" if key.endswith("_Child") else ""
    for area in _location_areas(game, path, cache):
        if _in_area(area, t):
            loc = area["Dynamic"]["Location"]
            for candidate in (loc + age, loc):
                if candidate in params:
                    return candidate
    return key


def _location_label(key):
    for suffix in ("_Alternative", "_Child", "_Adult"):
        key = key.removesuffix(suffix)
    return key


def _map_floor(area, y):
    if "Floor" not in area:
        return area
    floors = sorted(area["Floor"], key=lambda f: f.get("TransY", 0.0))
    below = [f for f in floors if f.get("TransY", 0.0) <= y + 1.0]
    return below[-1] if below else floors[0]


def _ground_check(actor, loc):
    if not actor.get("Gyaml", "").startswith("Obj_Rando_") or loc.data["kind"] in BREAK_KINDS:
        return False
    return loc.item in HEART_ITEMS or (loc.item or "").startswith("Item_")


def add_map_icons(builder, icons, hidden_marks, repeated=()):
    params = builder.placement(MAP_PARAM)
    flags = set()
    seen = set()
    totals = collections.defaultdict(set)
    spots = collections.defaultdict(lambda: [None, [], None])
    spot_flags = set()
    spot_links = {}
    exps = {}
    shown = {}
    area_cache = {}
    hearted = {int(e.get("ActorHash", 0)) for area in params.values() if isinstance(area, dict)
               for f in [area, *area.get("Floor", [])] for e in f.get("CollectHeart", [])}
    for path, actor, loc in icons:
        key = _map_key(params, path)
        if key is None:
            continue
        trans = [float(v) for v in actor["Translate"]]
        key = _area_key(builder.game, params, path, key, trans, area_cache)
        if (key, loc.data["hash"]) in seen:
            continue
        hash_ = int(actor["Hash"])
        own = hidden_marks.get(hash_)
        if own and hash_ == int(logic.TREASURE_PRIZE):
            seen.add((key, loc.data["hash"]))
            totals[_location_label(key)].add(loc.data["hash"])
            continue
        kind = "chest" if own else "item"
        if not own and getattr(loc, "npc_flag", None):
            own = loc.npc_flag
            kind = f"npc:{own}"
            flags.add(own)
            if getattr(loc, "shown", None):
                shown[kind] = loc.shown
        elif not own:
            taken = actor.get("Presence", {}).get("FlagName", "")
            # Owning the item only says this spot is empty when the seed holds a single copy of it.
            on_spot = taken.startswith(pickups.SPOT_FLAG) or (loc.item in repeated and _ground_check(actor, loc))
            untracked = loc.item not in TRACKED or standins.is_standin(loc.item) or on_spot
            if untracked and (_ground_check(actor, loc) or not taken.startswith(pickups.SPOT_FLAG)):
                if _ground_check(actor, loc) and hash_ not in hearted:
                    seen.add((key, loc.data["hash"]))
                    totals[_location_label(key)].add(loc.data["hash"])
                    floor = _map_floor(params[key], trans[1])
                    rng = random.Random(f"map-ground-{hash_}")
                    entry = {"ActorHash": byml.U64(hash_), "InstanceID": byml.U64(rng.getrandbits(64)),
                             "IsInvisible": False, "Trans": _visible_pos(builder.game, key, path, trans, area_cache),
                             "Type": 0}
                    for field in ("CollectHeart", "CollectHeartAll"):
                        floor.setdefault(field, []).append(dict(entry))
                continue
            own = taken if untracked else _got_flag(loc.item)
            flags.add(own)
        seen.add((key, loc.data["hash"]))
        totals[_location_label(key)].add(loc.data["hash"])
        floor = _map_floor(params[key], trans[1])
        spot = spots[(id(floor), kind)]
        spot[0] = floor
        spot[1].append((_visible_pos(builder.game, key, path, trans, area_cache), own))
        spot[2] = key
    markers = collections.defaultdict(list)
    for (_, kind), (floor, checks, key) in spots.items():
        for group in _cluster(checks):
            owns = [o for _, o in group]
            rng = random.Random(f"map-spot-{kind}-{owns[0]}-{group[0][0]}")
            if kind == "chest":
                flag = owns[0] if len(owns) == 1 else f"Rando_MapSpot_{owns[0].rsplit('_', 1)[1]}"
                spot_flags.add(flag)
                for o in owns:
                    spot_links[o] = ([x for x in owns if x != o], flag)
                values = None
            else:
                flag = f"Rando_MapItems_{rng.getrandbits(48):012x}"
                values = []
                for n, o in enumerate(dict.fromkeys(owns)):
                    values += [[BOOL_EXP_PUSH, mmh3.hash(o, signed=False)], [BOOL_EXP_NOT]]
                    if n:
                        values.append([BOOL_EXP_OR])
                if kind in shown:
                    values += [[BOOL_EXP_PUSH_EXP, mmh3.hash(shown[kind], signed=False)], [BOOL_EXP_AND]]
            center = [sum(t[i] for t, _ in group) / len(group) for i in range(3)]
            markers[key].append(_Marker(floor, flag, values, center, len(group), rng.getrandbits(64)))
    for key, marks in markers.items():
        for m in _fit_markers(marks, MAP_ICON_ROOM - _own_icons(params[key])):
            if m.values is not None:
                exps[m.flag] = m.values
            m.floor.setdefault("Facility", []).append({
                "GameDataHashName": m.flag, "HeartPieceHash0": byml.U64(0), "HeartPieceHash1": byml.U64(0),
                "IconType": MAP_CHECK_ICON, "InstanceID": byml.U64(m.instance), "Trans": m.trans})
    prize = hidden_marks.get(int(logic.TREASURE_PRIZE))
    if prize:
        _retarget_facility(params, TREASURE_SHOP_ICON, prize)
    return flags, {label: len(hashes) for label, hashes in totals.items()}, spot_flags, spot_links, exps


def _retarget_facility(params, old, new):
    for area in params.values():
        if not isinstance(area, dict):
            continue
        for floor in [area, *area.get("Floor", [])]:
            for fac in floor.get("Facility", []):
                if fac.get("GameDataHashName") == old:
                    fac["GameDataHashName"] = new


def add_bool_exps(builder, exps):
    entries = builder.placement(GAMEDATA)["Data"]["BoolExp"]
    known = {int(e["Hash"]) for e in entries}
    kind = type(entries[0]["Hash"])
    for name, values in sorted(exps.items()):
        h = mmh3.hash(name, signed=False)
        if h in known:
            continue
        # Every number is a U64 like the game's own, except a step 16's constant: the game reads that one only as an
        # Int, and skips it otherwise.
        entries.append({"Hash": kind(h), "ResetTypeValue": 0, "SaveFileIndex": -1,
                        "Values": [[byml.U64(v[0]), *(int(x) if int(v[0]) == 16 else byml.U64(x) for x in v[1:])]
                                   for v in values]})
        known.add(h)


def npc_flag(npc):
    return f"Rando_NpcGot_{npc['id']}"


def _strings(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)
    elif isinstance(obj, str):
        yield obj


def npc_marker_icons(game, locs):
    targets = {}
    for loc in locs:
        npc = loc.data["npc"]
        actor, area = NPC_ACTORS.get(npc["id"], (npc["flow"], None))
        targets[npc["id"]] = (actor, area or npc["area"], loc)
    names = {actor for actor, _, _ in targets.values()}
    found = collections.defaultdict(list)
    for path in game.glob("Banc/*/*.bcett.byml.zs"):
        for actor in byml.loads(game.read(path))[0].get("Actors", []):
            if "Translate" not in actor:
                continue
            hits = names & ({actor.get("Gyaml")} | {s.split(".")[0] for s in _strings(actor.get("Dynamic", {}))})
            for name in hits:
                found[name].append((path, actor))
    icons = []
    for npc_id, (name, area, loc) in targets.items():
        spots = found.get(name)
        if not spots:
            continue
        path, actor = next(((p, a) for p, a in spots if p.split("/")[1] == area), spots[0])
        icons.append((path, actor, types.SimpleNamespace(
            data={"hash": f"npc-{npc_id}", "kind": "npc"}, item=loc.item, npc_flag=npc_flag(loc.data["npc"]),
            shown=loc.data["npc"].get("marker_when"))))
    return icons


def gate_shop_ammo(builder, game):
    exps = {}
    known_exps = {int(e["Hash"]) for e in builder.placement(GAMEDATA)["Data"]["BoolExp"]}
    for path in game.glob("Banc/*/*.bcett.byml.zs"):
        if b"Shop_" not in game.read(path):
            continue
        for actor in builder.placement(path).get("Actors", []):
            chain = next((c for prefix, c in SHOP_NEEDS.items() if actor.get("Gyaml", "").startswith(prefix)), None)
            if not chain:
                continue
            values = []
            for n, tier in enumerate(progressive.CHAINS[chain]):
                values.append([BOOL_EXP_PUSH, mmh3.hash(_got_flag(tier), signed=False)])
                if n:
                    values.append([BOOL_EXP_OR])
            old = actor.get("Presence")
            if old and old["FlagName"].startswith("Rando_ShopNeeds_"):
                continue
            if old:
                h = mmh3.hash(old["FlagName"], signed=False)
                values.append([BOOL_EXP_PUSH_EXP if h in known_exps else BOOL_EXP_PUSH, h])
                if old.get("IsNegation"):
                    values.append([BOOL_EXP_NOT])
                values.append([BOOL_EXP_AND])
            flag = f"Rando_ShopNeeds_{actor['Hash']}"
            exps[flag] = values
            actor["Presence"] = {"FlagName": flag, "IsCheckLazy": True, "IsNegation": False}
    add_bool_exps(builder, exps)


class _Marker:
    """A check marker on a map. values: its BoolExp, or None when flag is a Bool of its own."""

    def __init__(self, floor, flag, values, trans, checks, instance):
        self.floor, self.flag, self.values, self.trans = floor, flag, values, trans
        self.checks, self.instance = checks, instance

    def program(self):
        return self.values if self.values is not None else [[BOOL_EXP_PUSH, mmh3.hash(self.flag, signed=False)]]


def _own_icons(area):
    """How many of the map's places for icons like our markers the game's own icons of this area take."""
    return sum(1 for floor in [area, *area.get("Floor", [])] for fac in floor.get("Facility", [])
               if int(fac.get("IconType", 0)) != 0)


def _depth(values):
    """How many values the game holds at once while it works out this BoolExp."""
    held = most = 0
    for op in values:
        # 2 and 16 are the number the step before them compares with
        held += {BOOL_EXP_AND: -1, BOOL_EXP_OR: -1, BOOL_EXP_NOT: 0, 2: 0, 16: 0}.get(int(op[0]), 1)
        most = max(most, held)
    return most


def _fit_markers(marks, room):
    """The map has places for 10 of these icons in an area, all its floors together. The game draws every icon past
    the tenth in the place of the first, so they hid each other (sub_202CF0). Where an area has more markers than it has
    room for, the two nearest on a floor become one, which shows while either has something left, until they fit."""
    marks = list(marks)
    while len(marks) > max(room, 0):
        pairs = [(math.dist((a.trans[0], a.trans[2]), (b.trans[0], b.trans[2])), i, j)
                 for i, a in enumerate(marks) for j, b in enumerate(marks[:i]) if a.floor is b.floor]
        if not pairs:
            break
        _, i, j = min(pairs)
        a, b = marks[i], marks[j]
        # The deeper one first, so the game never holds more than a few values (it has room for 32).
        first, second = sorted((a.program(), b.program()), key=_depth, reverse=True)
        checks = a.checks + b.checks
        trans = [(a.trans[n] * a.checks + b.trans[n] * b.checks) / checks for n in range(3)]
        rng = random.Random(f"map-join-{b.flag}-{a.flag}")
        marks[j] = _Marker(a.floor, f"Rando_MapItems_{rng.getrandbits(48):012x}", first + second + [[BOOL_EXP_OR]],
                           trans, checks, rng.getrandbits(64))
        del marks[i]
    return marks


def _cluster(checks):
    groups = []
    for check in checks:
        trans = check[0]
        for group in groups:
            seed = group[0][0]
            if abs(seed[0] - trans[0]) <= MAP_SPOT_RADIUS and abs(seed[2] - trans[2]) <= MAP_SPOT_RADIUS \
                    and abs(seed[1] - trans[1]) <= MAP_SPOT_HEIGHT:
                group.append(check)
                break
        else:
            groups.append([check])
    return groups


def check_count_names(data, totals):
    m = Msbt(bytes(sarc.Sarc(data).get_file(LOCATION_MSBT).data))
    names = {}
    for label, count in totals.items():
        if label in m.labels:
            names[label] = f"{m.plain(m.text(label))} ({count})"
    return names


def _got_flag(item):
    return f"IsGet.{item}"


def _got(item, negate):
    return {"FlagName": _got_flag(item), "IsCheckLazy": False, "IsNegation": negate}


def add_flags(builder, names, default=False):
    entries = builder.placement(GAMEDATA)["Data"]["Bool"]
    known = {int(e["Hash"]) for e in entries}
    kind = type(entries[0]["Hash"])
    for name in sorted(names):
        h = mmh3.hash(name, signed=False)
        if h not in known:
            entries.append({"DefaultValue": default, "Hash": kind(h), "ResetTypeValue": 8, "SaveFileIndex": 0})
            known.add(h)


def _spots(settings, part):
    return settings.spot_flags is True or part in str(settings.spot_flags or "").split(",")


def _keep_until_taken(actor, item, spots, flags, floor_items, source=None, key=None):
    h = int(key or actor["Hash"])
    if source is None and pickups.is_pickup(item):
        floor_items.add(item)
        if item not in HEART_ITEMS:
            source = pickups.floor_name(item)
    source = source or item
    name, flag = pickups.spot_name(h), pickups.spot_flag(h)
    spots[name] = (source, flag)
    flags.add(flag)
    actor.setdefault("Dynamic", {})["Drop__DropActor"] = name
    actor["Presence"] = {"FlagName": flag, "IsCheckLazy": False, "IsNegation": True}


def spider_leaves_with(item):
    """A Gold Skulltula goes away for good once this item is taken. An enemy or a Rupoor can't do that."""
    return item in TRACKED or item in pickups.SPOT_JUNK or not recoverable(item)


def _spider_until_taken(actor, loc, spots, flags, floor_items, standin, exps):
    """The game brings a Gold Skulltula back until its token is taken, and with anything else inside it came back for good.
    So each one gets a flag that its item sets. A spider in a bean patch is only there once its soil has bugs, and now
    also only while it still holds something."""
    soil = actor.pop("Presence", None)
    _keep_until_taken(actor, loc.item, spots, flags, floor_items, standin, loc.data["hash"])
    if soil:
        taken = actor["Presence"]["FlagName"]
        name = f"Rando_SoilSpider_{int(loc.data['hash']):016X}_Exp"
        exps[name] = [[BOOL_EXP_PUSH, mmh3.hash(soil["FlagName"], signed=False)],
                      *([[BOOL_EXP_NOT]] if soil.get("IsNegation") else []),
                      [BOOL_EXP_PUSH, mmh3.hash(taken, signed=False)], [BOOL_EXP_NOT], [BOOL_EXP_AND]]
        actor["Presence"] = {**soil, "FlagName": name, "IsNegation": False}


def _unlink(root, hashes):
    for actor in root.get("Actors", []):
        links = actor.get("Links")
        if links and any(int(l["Dst"]) in hashes for l in links):
            kept = [l for l in links if int(l["Dst"]) not in hashes]
            if kept:
                actor["Links"] = kept
            else:
                actor.pop("Links")


ROCK_OVERLAP = 0.6
ROCK_SPACING = 1.2


def _spread_rocks(root, by_hash):
    rocks = [a for a in root.get("Actors", []) if "LiftRock" in a.get("Gyaml", "") and "Translate" in a]
    origins = {}
    for a in rocks:
        origins.setdefault(tuple(a["Translate"]), []).append(a)
    spots = list(origins)
    moved = set()
    for i, here in enumerate(spots):
        for there in spots[i + 1:]:
            if there in moved or here in moved:
                continue
            dx, dz = there[0] - here[0], there[2] - here[2]
            gap = math.hypot(dx, dz)
            if gap >= ROCK_OVERLAP:
                continue
            group = origins[there]
            if not any(int(a.get("Hash", 0)) in by_hash for a in group + origins[here]):
                continue
            others = [tuple(origins[s][0]["Translate"]) for s in spots if s not in (here, there)]

            def room(angle):
                px, pz = here[0] + math.cos(angle) * ROCK_SPACING, here[2] + math.sin(angle) * ROCK_SPACING
                return min((math.hypot(px - s[0], pz - s[2]) for s in others), default=ROCK_SPACING)
            angle = max((math.atan2(dz, dx) + k * math.pi / 12 for k in range(24)), key=room)
            for a in group:
                _, y, _ = a["Translate"]
                a["Translate"] = [here[0] + math.cos(angle) * ROCK_SPACING, y,
                                  here[2] + math.sin(angle) * ROCK_SPACING]
            moved.add(there)


def _rehash(actor, gilded):
    old = int(actor["Hash"])
    h = random.Random(f"rehash-{old}").getrandbits(64)
    actor["Hash"] = byml.U64(h)
    if "Phive" in actor:
        actor["Phive"] = {"Placement": {"ID": byml.U64(h)}}
    if old in gilded:
        gilded.discard(old)
        gilded.add(h)


def _same_chest(actor, hash_):
    """Makes a chest the same one as its copy in the area's other version. The game remembers opened chests by hash, and
    uses one hash for both versions itself where it wants one chest."""
    actor["Hash"] = byml.U64(int(hash_))
    if "Phive" in actor:
        actor["Phive"] = {"Placement": {"ID": byml.U64(int(hash_))}}


def _plain_copy(actor, item):
    plain = copy.deepcopy(actor)
    plain.get("Dynamic", {}).pop("Drop__DropActor", None)
    rng = random.Random(f"plain-{actor['Hash']}")
    h = rng.getrandbits(64)
    plain["Hash"] = byml.U64(h)
    plain["SRTHash"] = byml.U32(rng.getrandbits(32))
    if "Phive" in plain:
        plain["Phive"] = {"Placement": {"ID": byml.U64(h)}}
    plain.pop("Links", None)
    plain["Presence"] = dict(_got(item, False), IsCheckLazy=True)
    return plain


def separate_letter(builder):
    """Zelda's Letter gets a button of its own, away from the trade items, so finding one doesn't hide the other. A
    button shows the first item on its list that you have. Behind the Business Scrub's seed, which shares this button,
    the letter couldn't be seen or shown while you held a seed (Eloctinar, December 17, 2026). The guard takes the letter
    when you show it, and the seed comes back."""
    slots = builder.placement(POUCH_TABLE)["ItemArray"]
    trade = next(s for s in slots if any(a.get("ActorShort") == LETTER for a in s["Actor"]))
    entry = next(a for a in trade["Actor"] if a.get("ActorShort") == LETTER)
    trade["Actor"].remove(entry)
    next(s for s in slots if s["BtnName"] == LETTER_SLOT)["Actor"].insert(0, entry)


def apply(game, result):
    return build_mod(game, result).write()


def build_mod(game, result, progress=None):
    step = progress or (lambda text: None)
    settings = result.settings
    builder = ModBuilder(game, settings.mod_name)
    # In every mod, also without markers: it changes nothing the game draws itself, and then a mod unzipped over an
    # older one never leaves an old copy behind.
    builder.outside.update(codepatch.files())
    new_pool = not settings.pool_before_fix
    if settings.songs_anywhere:
        pickups.LOOK_OVERRIDES.update({song: songs.NOTE_INFO for song in songs.items(new_pool)})
        pickups.LOOK_MODELS.update(songs.note_looks())
        NPC_ACTORS.update(songs.marker_actors())
    step("Placing items in the world")
    changed = [l for l in result.locations
               if (not l.fixed or progressive.is_prog(l.item)) and l.data["kind"] != "npc"]
    by_hash = {int(h): l for l in changed for h in l.data.get("hashes", [l.data["hash"]])}
    areas = {l.data["area"] for l in changed}
    gilded = set()
    map_icons = []
    swapped = []
    respawns = {}
    taken = {}
    spots = {}
    taken_flags = set()
    soil_exps = {}
    got_flags = set()
    floor_items = set()
    scrub_items = set()
    scrub_talks = {}
    sold_out = {}
    shelf_items = {}
    key_events = set()
    mark_events = set()
    prog_events = set()
    wrapped_events = set()
    hidden_marks = {}
    displays = set()
    made_standins = {}
    vanilla = {d["item"] for d in load_locations() if d["kind"] == "chest"}
    lifts = {}
    owned = starting.save_defaults(settings)[1]
    copies = collections.Counter(l.item for l in result.locations if l.item in TRACKED)
    repeated = {item for item, n in copies.items() if n > 1 or owned.get(_got_flag(item))}

    def standin(loc):
        # A key belongs to its own dungeon wherever it lies; maps and compasses to the dungeon they're found in.
        key = keys.parse(loc.item)
        area = key[1] if key else loc.data["area"]
        name = standins.actor(loc.item, area)
        if name and name not in made_standins:
            made_standins[name] = (loc.item, area)
            if standins.look(loc.item) in standins.DISPLAYED:
                displays.add(standins.look(loc.item))
        return name

    def lift(actor, item):
        if item not in lifts:
            lifts[item] = pickups.float_lift(game, builder, item)
        if lifts[item]:
            x, y, z = actor["Translate"]
            actor["Translate"] = [x, float(y) + lifts[item], z]

    def shown(item):
        if item in pickups.LOOK_OVERRIDES or (
                item.startswith("Item_Ocarina_") and item not in vanilla and pickups.needs_display(game, item)):
            displays.add(item)
            return pickups.chest_name(item)
        return item

    def mark_chest(actor, dyn):
        hash_ = int(actor["Hash"])
        original = dyn.get("GetEventName")
        if original and keys.can_wrap(game, original):
            mark = keys.wrapped_event(hash_, original)
            wrapped_events.add(mark)
        else:
            mark = keys.mark_event(hash_, actor["Gyaml"])
            if not mark:
                return False
            mark_events.add(mark)
        dyn["GetEventName"] = mark
        hidden_marks[hash_] = keys.mark_flag(hash_)
        return True

    for path in game.glob("Banc/*/*.bcett.byml.zs"):
        if path.split("/")[1] not in areas:
            continue
        root = builder.placement(path)
        gated = set()
        for actor in root.get("Actors", []):
            loc = by_hash.get(int(actor.get("Hash", 0)))
            if not loc:
                continue
            dyn = actor.setdefault("Dynamic", {})
            kind = loc.data["kind"]
            ungated = "Presence" not in actor
            if kind == "chest" and int(actor["Hash"]) != int(loc.data["hash"]):
                _same_chest(actor, loc.data["hash"])
            linked_hash = int(actor["Hash"])
            # Dampé's race opens its prize chests with the big chest scene, whatever they hold.
            model = settings.chest_size if loc.data["hash"] not in logic.DAMPE_PRIZES else "vanilla"
            if kind == "chest" and progressive.is_prog(loc.item):
                actor["Gyaml"] = chest_model(actor.get("Gyaml", ""), loc.item, model)
                hash_ = int(actor["Hash"])
                marked = hash_ if settings.map_markers else None
                event = progressive.chest_event(progressive.chain_of(loc.item), marked)
                if actor["Gyaml"].removesuffix("_NoBake") == keys.BIG_CHEST:
                    event += keys.BIG
                if marked is not None:
                    hidden_marks[hash_] = keys.mark_flag(hash_)
                dyn["Drop__DropActor"] = progressive.drop(progressive.chain_of(loc.item))
                dyn["GetEventName"] = event
                prog_events.add(event)
                dyn.pop("Drop__CheckActor", None)
                dyn.pop("Drop__DropActor_Substitute", None)
            elif kind == "chest":
                actor["Gyaml"] = chest_model(actor.get("Gyaml", ""), loc.item, model)
                drop, key_event = (keys.chest(loc.item, loc.data["area"], actor["Gyaml"]) if keys.is_key(loc.item)
                                   else (shown(loc.item), None))
                if dyn.get("Drop__DropActor") != drop and ITEM_GET_EVENT.search(dyn.get("GetEventName", "")):
                    dyn.pop("GetEventName")
                if dyn.get("Drop__DropActor") != drop:
                    dyn.pop("DropViewActor", None)
                dyn["Drop__DropActor"] = drop
                if key_event:
                    if settings.map_markers:
                        key_event = keys.marked_key_event(key_event, int(actor["Hash"]))
                        hidden_marks[int(actor["Hash"])] = keys.mark_flag(int(actor["Hash"]))
                    dyn["GetEventName"] = key_event
                    key_events.add(key_event)
                elif settings.map_markers:
                    mark_chest(actor, dyn)
                dyn.pop("Drop__CheckActor", None)
                dyn.pop("Drop__DropActor_Substitute", None)
            elif kind == "skulltula":
                if _spots(settings, "skull") and loc.item != TOKEN and spider_leaves_with(loc.item):
                    _spider_until_taken(actor, loc, spots, taken_flags, floor_items, standin(loc), soil_exps)
                elif standins.is_standin(loc.item):
                    dyn["Drop__DropActor"] = standin(loc)
                elif pickups.is_pickup(loc.item):
                    dyn["Drop__DropActor"] = pickups.floor_name(loc.item)
                    floor_items.add(loc.item)
                else:
                    dyn["Drop__DropActor"] = loc.item
            elif kind == "scrub":
                dyn["ScrubBusiness_ShopItemActorName0"] = loc.item
                scrub_items.add(loc.item)
                talk = dyn.get("TalkEventName")
                if talk:
                    flag = scrubs.bought_flag(loc.data["hash"])
                    scrub_talks[flag] = scrub_talks.get(flag, talk)
                    dyn["TalkEventName"] = scrubs.entry_name(flag)
                    loc.npc_flag = flag
                    actor["Presence"] = {"FlagName": flag, "IsCheckLazy": False, "IsNegation": True}
                    sold_out[int(actor["Hash"])] = flag
            elif kind in BREAK_KINDS:
                pinned = (loc.item in TRACKED and "Presence" not in actor and _spots(settings, "pots")
                          and path.endswith("_Static.bcett.byml.zs"))
                respawn = loc.item in TRACKED and "Presence" not in actor and not pinned \
                    and not standins.is_standin(loc.item)
                if respawn:
                    swapped.append(_plain_copy(actor, loc.item))
                keep = pinned or (not respawn and not recoverable(loc.item) and "Presence" not in actor)
                if keep and _spots(settings, "pots"):
                    _keep_until_taken(actor, loc.item, spots, taken_flags, floor_items, standin(loc), loc.data["hash"])
                elif standins.is_standin(loc.item):
                    dyn["Drop__DropActor"] = standin(loc)
                elif pickups.is_pickup(loc.item):
                    dyn["Drop__DropActor"] = pickups.floor_name(loc.item)
                    floor_items.add(loc.item)
                else:
                    dyn["Drop__DropActor"] = loc.item
                dyn.pop("Drop__DropTable", None)
                if settings.color_breakables and is_special(loc, settings.seed):
                    gyaml = actor.get("Gyaml", "")
                    if gyaml.startswith("Obj_Pot_A") and "_Dream" not in gyaml:
                        actor["Gyaml"] = GOLD_POT + ("_Respawn" if gyaml.endswith("_Respawn") else "")
                        gilded.add(int(actor["Hash"]))
                    else:
                        for i, v in enumerate(GOLD_TINT):
                            dyn[f"GameModelController_GeneralInstanceParam{i}"] = v
                if keep and actor["Gyaml"] in pickups.NO_TAKEN:
                    if _spots(settings, "pots") and not path.endswith("_Static.bcett.byml.zs"):  # see logic.WIRED_ROCKS
                        # Always comes back, until the item sets the spot's flag. It keeps its number: the area's baked
                        # collision knows the rock by it, and under a new one an invisible wall stayed where the rock
                        # had been (BZ, December 27, 2026).
                        source = actor["Gyaml"]
                        actor["Gyaml"] = pickups.respawn_name(game, source)
                        respawns[actor["Gyaml"]] = source
                elif keep:
                    source = actor["Gyaml"]
                    actor["Gyaml"] = pickups.taken_name(source)
                    taken[actor["Gyaml"]] = source
                    if int(actor["Hash"]) in settings.lost_spots:
                        _rehash(actor, gilded)
                if respawn:
                    source = actor["Gyaml"]
                    actor["Gyaml"] = pickups.respawn_name(game, source)
                    respawns[actor["Gyaml"]] = source
                    actor["Presence"] = _got(loc.item, True)
                    got_flags.add(_got_flag(loc.item))
            elif kind in FLOOR_KINDS and standins.is_standin(loc.item):
                rx, ry, _ = actor.get("Rotate", [0.0, 0.0, 0.0])
                x, y, z = actor["Translate"]
                actor.pop("Dynamic", None)
                _keep_until_taken(actor, loc.item, spots, taken_flags, floor_items, standin(loc), loc.data["hash"])
                actor["Gyaml"] = actor.pop("Dynamic")["Drop__DropActor"]
                actor["Rotate"] = [0.0, float(math.pi - ry if abs(rx) > 3.0 else ry), 0.0]
                actor["Translate"] = [x, float(y) + pickups.floor_lift(builder, standins.look(loc.item)), z]
            elif loc.floor_item:
                rx, ry, _ = actor.get("Rotate", [0.0, 0.0, 0.0])
                x, y, z = actor["Translate"]
                actor["Gyaml"] = pickups.floor_name(loc.item)
                actor["Rotate"] = [0.0, float(math.pi - ry if abs(rx) > 3.0 else ry), 0.0]
                actor["Translate"] = [x, float(y) + pickups.floor_lift(builder, loc.item), z]
                actor.pop("Dynamic", None)
                floor_items.add(loc.item)
            elif _spots(settings, "floor") and loc.item == TOKEN and "Presence" not in actor:
                _keep_until_taken(actor, loc.item, spots, taken_flags, floor_items, key=loc.data["hash"])
                actor["Gyaml"] = actor["Dynamic"].pop("Drop__DropActor")
                if not actor["Dynamic"]:
                    actor.pop("Dynamic")
                lift(actor, loc.item)
            else:
                actor["Gyaml"] = loc.item
                if kind in FLOOR_KINDS:
                    lift(actor, loc.item)
            if kind == "shop":
                shelf_items[int(actor["Hash"])] = loc.item
            if loc.data.get("actor") == HEART_CONTAINER and loc.item != HEART_CONTAINER \
                    and loc.data["area"] in BOSS_OUT:
                actor["Presence"] = {"FlagName": f"HavePlayedEvent.Dm_{BOSS_OUT[loc.data['area']]}_BossOut",
                                     "IsCheckLazy": False, "IsNegation": False}
            if settings.map_markers and _marked(loc, settings.seed) \
                    and not (kind == "skulltula" and loc.item in pickups.SPOT_JUNK):
                map_icons.append((path, actor, loc))
            if settings.spot_flags and ungated and "Presence" in actor and (kind in BREAK_KINDS or kind == "floor"):
                gated |= {linked_hash, int(actor["Hash"])}
                actor.pop("IsPhysicsStable", None)
        for actor in root.get("Actors", []):
            owner = next((int(l["Dst"]) for l in actor.get("Links", []) if int(l.get("Dst", 0)) in sold_out), None)
            if owner is not None and "Presence" not in actor:
                actor["Presence"] = {"FlagName": sold_out[owner], "IsCheckLazy": False, "IsNegation": True}
        if gated:
            _unlink(root, gated)
        if swapped:
            root["Actors"].extend(swapped)
            swapped = []
        _spread_rocks(root, by_hash)

    if settings.map_markers:
        map_icons += npc_marker_icons(game, [l for l in result.locations if l.data["kind"] == "npc"
                                             and _marked(l, settings.seed) and not getattr(l, "out_of_reach", False)])

    check_totals = {}
    spot_links = {}
    if map_icons:
        icon_flags, check_totals, spot_flags, spot_links, exps = add_map_icons(
            builder, map_icons, hidden_marks, repeated)
        got_flags |= icon_flags
        add_flags(builder, [*hidden_marks.values(), *spot_flags], default=True)
        add_bool_exps(builder, exps)
    pickups.respawn_clones(game, builder, respawns)
    pickups.taken_clones(game, builder, taken)
    if got_flags:
        add_flags(builder, got_flags)
    if scrub_talks:
        add_flags(builder, scrub_talks)
    pickups.build(game, builder, floor_items)
    pickups.chest_displays(game, builder, displays)
    if settings.songs_anywhere:
        songs.notes(game, builder, floor_items | displays)
    standins.build(game, builder, made_standins)
    more_traps = pot_traps(settings)
    set_pot_traps(builder, more_traps)
    rupoors = pickups.RUPOOR in more_traps.values() or any(l.item == pickups.RUPOOR for l in result.locations)
    if rupoors:
        pickups.rupoor(game, builder)
    pickups.spot_clones(game, builder, spots, flag_ai=_spots(settings, "ai"), falling_hearts=settings.falling_hearts)
    pickups.bombs_without_bracelet(game, builder)
    if taken_flags:
        add_flags(builder, taken_flags)
        add_bool_exps(builder, soil_exps)
    pickups.shop_stock(game, builder, shelf_items)
    gate_shop_ammo(builder, game)
    if settings.shop_bombs_with_bag:
        add_bool_exps(builder, {SHOP_BOMBS_FLAG: [
            op for n, t in enumerate(progressive.CHAINS["Bombs"])
            for op in ([[BOOL_EXP_PUSH, mmh3.hash(_got_flag(t), signed=False)]] + ([[BOOL_EXP_OR]] if n else []))]})
        pickups.shop_bombs_need_bag(game, builder, SHOP_BOMBS_FLAG)
    pickups.magic_only_from_meter(game, builder)
    keys.build(game, builder, key_events | mark_events | prog_events, spot_links)
    if rupoors or made_standins:
        rupoor.target_names(game, builder)
    standins.flows(game, builder, made_standins)
    if rupoors:
        rupoor.flows(game, builder)

    forest = FOREST_MODES.get(settings.open_forest, FOREST_MODES["closed"])
    if forest["flags"]:
        set_flag_defaults(builder, {flag: False for flag in forest["flags"]})
    if settings.door_of_time == "open":
        open_time_door(builder)
    world_bools, world_ints, world_enums = world_flags(settings)
    set_flag_defaults(builder, world_bools)
    unsaved_flags(builder, [f"IsVisitLocation.{name}" for name in VISIT_LOCATIONS])
    set_flag_defaults(builder, world_ints, "Int")
    set_enum_defaults(builder, world_enums)
    skip_ahead(builder, world_enums)
    for path, data in songs.build(game, result.songs).items():
        builder.put(path, data)
    start_ints, start_bools = starting.save_defaults(settings)
    if start_ints:
        set_flag_defaults(builder, start_ints, "Int")
    if start_bools:
        set_flag_defaults(builder, start_bools)
    if settings.skip_intro:
        skip_intro(game, builder, settings)

    if settings.color_breakables:
        for path in game.glob("Banc/*/*.bcett.byml.zs"):
            if b"Obj_Pot_A_02" not in game.read(path):
                continue
            for actor in builder.placement(path).get("Actors", []):
                if actor.get("Gyaml") in PLAIN_POTS and int(actor.get("Hash", 0)) not in gilded:
                    actor["Gyaml"] = PLAIN_POTS[actor["Gyaml"]]
        for path, data in cosmetics.gold_pots(game).items():
            builder.put(path, data)

    step("Rewriting NPC gifts, hints and text")
    if settings.songs_anywhere and new_pool:
        songs.add_time_gift(game, builder)
    flows = {}
    expert_flags = set()
    # Every gift sets its own flag, map marker or not: the map hides a marker with it, and the tracker reads it from
    # the save to tick the gift off.
    npc_got = set()
    for loc in result.locations:
        if loc.data["kind"] != "npc":
            continue
        npc = loc.data["npc"]
        prog = progressive.chain_of(loc.item)
        # A scene is left as the game wrote it only when it already gives this spot's item (see npcs "flow_item").
        rewrite = prog or loc.item != npc.get("flow_item", loc.data["item"])
        path = f"Event/EventFlow/{npc['flow']}.bfevfl.zs"
        if path not in flows:
            f = evfl.EventFlow()
            f.read(builder.current(path))
            flows[path] = f
        fc = flows[path].flowchart
        if "expert" in npc:
            add_expert_prize(game, fc, npc)
            expert_flags.add(npc["expert"]["flag"])
        if prog:
            progressive.rewrite_npc(fc, npc, prog, game)
        elif rewrite:
            events = {ev.name: ev for ev in fc.events}
            for name, fields in npc["events"].items():
                for key in fields:
                    _set_param(events[name].data.params, key, loc.item)
            if npc.get("flag_event"):
                _set_param(events[npc["flag_event"]].data.params, "GameDataName", f"IsGet.{loc.item}")
        for name in npc["events"]:
            keys.set_flag_before(game, fc, name, npc_flag(npc))
        npc_got.add(npc_flag(npc))
    add_flags(builder, npc_got)
    if expert_flags:
        add_flags(builder, expert_flags)
    if EGG_FLOW in flows:
        guard_egg_hatch(flows[EGG_FLOW])
    for path, f in flows.items():
        out = io.BytesIO()
        f.write(out)
        builder.put(path, out.getvalue())
    if settings.songs_anywhere:
        songs.strip_lessons(game, builder, new_pool)
    saria = next((loc.item for loc in result.locations
                  if loc.data["kind"] == "npc" and loc.data["npc"]["id"] == "SariaOcarina"), None)
    add_flags(builder, [skips.SKIP_FLAG], default=True)
    saria_flag = npc_flag({"id": "SariaOcarina"})
    set_flag_defaults(builder, skips.build(game, builder, settings, saria, saria_flag if saria else None))
    saria_waits_for_deku(game, builder, settings.skip_saria_gift and saria is not None)
    saria_follows_letter(game, builder)
    water_story_forward_only(game, builder)
    if new_pool:
        dampe_prizes_anywhere(game, builder)
    story.build(game, builder, settings)
    if settings.skulltulas_anytime:
        skulltulas_anytime(game, builder)
    if settings.open_fairy_fountains:
        open_fountains(game, builder)
    fairies_for_everyone(game, builder)
    if settings.kakariko_gate != "open":
        close_kakariko_gate(game, builder)
    separate_letter(builder)
    keys.wrap(game, builder, wrapped_events, spot_links)
    hint_specs, result.hints = hints.build(result, game, settings.hints, collect)
    scrub_texts = scrubs.build(builder, scrub_items, scrub_talks)
    any_keys = settings.small_keys == "anywhere" or settings.boss_keys == "anywhere"
    help_plan = None
    if settings.help_button:
        known_bools = {int(e["Hash"]) for e in builder.placement(GAMEDATA)["Data"]["Bool"]}
        needed = required_locations(result) if settings.logic != "none" else None
        guide = howto.Guide(result, needed) if settings.logic != "none" else None
        help_plan = stuckhelp.Plan(result, needed, known_bools, guide)

    def texts_for(tr):
        """Every message the randomizer writes, in one archive's language."""
        edits = {name: {label: tr.fit(label, tr(text)) for label, text in labels.items()}
                 for name, labels in TEXT_EDITS.items()}
        if any_keys:
            edits["ActorMsg/PouchContent.msbt"].update({label: tr.fit(label, tr(text))
                                                        for label, text in keys.GENERIC_TEXT.items()})
        added = keys.messages(key_events, tr)
        for name, texts in scrub_texts.items():
            added.setdefault(name, {}).update(texts)
        added.setdefault(skips.SIGN_MSBT, {})[skips.SIGN_LABEL] = skips.sign_text(tr)
        added.setdefault(unstuck.MSBT, {})[unstuck.LABEL] = tr(unstuck.TEXT)
        if settings.help_button:
            added[unstuck.MSBT][stuckhelp.LABEL] = tr(stuckhelp.TEXT)
            added.setdefault(keys.MSBT, {}).update(stuckhelp.texts(help_plan, settings.seed, tr))
        if rupoors:
            added.setdefault(keys.MSBT, {}).update(pickups.rupoor_text(tr))
        if made_standins:
            added.setdefault(keys.MSBT, {}).update(standins.texts(made_standins, tr))
        return edits, added, hints.render(hint_specs, tr)

    def localized_text(path, data, tr):
        edits, added, stone_texts = texts_for(tr)
        if check_totals:
            edits.setdefault(LOCATION_MSBT, {}).update(check_count_names(data, check_totals))
        return edit_text(data, {hints.MSBT: stone_texts}, added, edits, tr)

    for path in text_archives(game):
        data = game.read(path)
        try:
            text = localized_text(path, data, gametext.Text.for_archive(path, data))
        except Exception as e:
            # A translation problem in one language mustn't cost the whole seed: that language gets the English.
            if gametext.lang_of(path) == "en":
                raise
            print(f"Kept English text in {path}: {e!r}", file=sys.stderr)
            text = localized_text(path, data, gametext.Text())
        builder.put(path, text)
    step("Recoloring Link's outfit")
    files, result.cosmetics = cosmetics.build(game, settings.cosmetics, random.Random(settings.seed))
    for path, data in files.items():
        builder.put(path, data)
    result.cosmetics.update(models.build(game, builder, settings.cosmetics, random.Random(f"{settings.seed}-models")))
    if settings.navi_controller:
        step("Moving Navi, Gold Skulltulas, chests and fanfares to the controller")
        import controller_sounds
        import controller_fx
        controller_sounds.build(game, builder)
        controller_fx.export(game, log=step)
    step("Adding Unstuck to the System menu")
    unstuck.build(game, builder)
    if settings.help_button:
        step("Adding Item Help to the System menu")
        stuckhelp.build(game, builder, help_plan)
    step("Adding Randomizer to the title logo")
    for path, (data, size) in logo.build(game).items():
        builder.put_compressed(path, data, size)
    fit_save_layout(game, builder)
    return builder


def edit_text(data, voiced=None, added=None, plain=None, tr=None):
    archive = sarc.Sarc(data)
    writer = sarc.SarcWriter.from_sarc(archive)
    plain = plain or TEXT_EDITS
    for name in sorted(set(plain) | set(added or {})):
        m = Msbt(bytes(archive.get_file(name).data))
        for label, text in plain.get(name, {}).items():
            m.set_text(label, m.encode(text))
        for label, text in (added or {}).get(name, {}).items():
            m.add_text(label, text(m, tr) if callable(text) else m.encode(text))
        writer.files[name] = m.dumps()
    for name, edits in (voiced or {}).items():
        if not edits:
            continue
        m = Msbt(bytes(archive.get_file(name).data))
        for label, text in edits.items():
            if label in m.labels:
                m.set_text(label, m.leading_tags(m.text(label)) + m.encode(text))
        writer.files[name] = m.dumps()
    return bytes(writer.write()[1])


def spoiler(result):
    lines = [f"OoT Randomizer seed {result.settings.seed}"]
    lines += [f"Verification code: {', '.join(verification_code(result))}",
              "(Anyone playing the same seed with the same rules sees this same code.)", ""]
    changed = changed_settings(result.settings)
    if changed:
        lines += ["Settings changed from the defaults:"]
        lines += [f"  {k}: {', '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in sorted(changed.items())]
        lines += [""]
    start = [starting.ITEMS[k]["label"] for k in result.settings.starting_items if k in starting.ITEMS]
    if result.settings.skip_zelda:
        start += ["Zelda's Letter", "Zelda's Lullaby"]
    if start:
        lines += ["Starting with: " + ", ".join(start), ""]
    s = result.settings
    remaining = [t for t in TRIALS if t not in cleared_trials(s)]
    lines += ["World:",
              f"  Door of Time: {s.door_of_time}, Kakariko gate: {s.kakariko_gate}, Zora's Fountain: {s.zora_fountain}",
              f"  Gerudo Fortress: {s.gerudo_fortress}, Rainbow Bridge: {s.bridge}",
              f"  Ganon's trials still to do: {', '.join(remaining) if remaining else 'none'}",
              f"  Small keys: {s.small_keys}, boss keys: {s.boss_keys}, Ganon's boss key: {s.ganon_boss_key}"]
    lines += [f"  Extra dungeon pots with a trap: {len(pot_traps(s))}"] if s.pot_traps != "off" else []
    lines.append("")
    if result.songs:
        lines.append("Songs:")
        for spot, song in result.songs.items():
            lines.append(f"  {songs.SPOTS[spot]['where']} teaches {songs.SONG_NAMES[song]}")
        lines.append("")
    lines.append("Playthrough (each round only needs items from earlier rounds):")
    for n, sphere in enumerate(result.spheres, 1):
        for l in sphere:
            lines.append(f"  Round {n}: {NAMES.get(logic.PROGRESSION[l.item], places.item_name(l.item))} at {l.name}")
    lines.append("")
    if s.logic != "none":
        needed = {id(l) for l in required_locations(result)}
        lines += ["Way of the Hero (the seed can't be finished without any one of these):"]
        lines += [f"  Round {n}: {NAMES.get(logic.PROGRESSION[l.item], places.item_name(l.item))} at {l.name}"
                  for n, sphere in enumerate(result.spheres, 1) for l in sphere if id(l) in needed]
        lines += [""]
    lines.append("Heart Pieces:")
    for l in sorted(result.locations, key=lambda l: l.name):
        if l.item == "Obj_Heart_Piece":
            lines.append(f"  {l.name}")
    lines.append("")
    lines.append("Heart Containers:")
    for l in sorted(result.locations, key=lambda l: l.name):
        if l.item == HEART_CONTAINER:
            lines.append(f"  {l.name}")
    lines.append("")
    if result.hints:
        lines.append("Gossip Stone hints:")
        for area, name, hint in result.hints:
            lines.append(f"  {area}, {name.replace('GOSSIP_', '').replace('_', ' ').title()}: {hint}")
        lines.append("")
    if result.cosmetics:
        lines.append("Cosmetics:")
        for label, color in result.cosmetics.items():
            lines.append(f"  {label}: {color}")
        lines.append("")
    lines.append("All locations:")
    for l in sorted(result.locations, key=lambda l: l.name):
        item = places.item_name(l.item)
        if l.item in TRAPS and not item.endswith("(trap)"):
            item += " (trap)"
        note = " (unchanged)" if l.fixed else ""
        if getattr(l, "out_of_reach", False):
            note = " (out of reach with Complete Mask Quest)"
        lines.append(f"  {l.name} -> {item}{note}")
    return "\n".join(lines)


def tracker(result, game):
    seed = result.settings.seed
    major = {id(l) for sphere in result.spheres for l in sphere}
    areas = {}
    for i, l in enumerate(result.locations):
        pos = l.data.get("pos")
        if not pos:
            continue
        kind = l.data["kind"]
        important = kind in ("chest", "floor", "npc", "shop") or l.floor_item or \
            (kind in BREAK_KINDS and is_special(l, seed))
        ages = sorted({v.split("_")[0] for v in l.data.get("variants", []) if v.split("_")[0] in ("Child", "Adult")})
        zone = places.zone(l.data)
        area = areas.setdefault(zone, {"name": places.area_name(zone), "scene": l.data["area"], "checks": []})
        area["checks"].append({
            "id": f"{l.data.get('hash', l.data['kind'])}-{i}", "x": round(pos[0], 1), "z": round(pos[2], 1),
            "kind": "floor" if l.floor_item else kind, "where": l.name, "item": places.item_name(l.item),
            "trap": l.item in TRAPS, "major": id(l) in major, "important": important, "ages": ages,
        })
    marks = places.landmarks(game, load_locations())
    images = maps.export(game)
    for key, area in areas.items():
        area["landmarks"] = marks.get(area.pop("scene"), [])
        area["maps"] = images.get(key, {})
    return {"seed": seed, "areas": dict(sorted(areas.items(), key=lambda kv: kv[1]["name"]))}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--no-cutscene-chests", action="store_true")
    p.add_argument("--no-shops", action="store_true")
    p.add_argument("--no-npcs", action="store_true")
    p.add_argument("--logic", choices=sorted(logic.LOGIC_LEVELS), default="relaxed")
    a = p.parse_args()
    s = Settings(seed=a.seed if a.seed is not None else random.randrange(10**9),
                 cutscene_chests=not a.no_cutscene_chests, shuffle_shops=not a.no_shops,
                 shuffle_npcs=not a.no_npcs, logic=a.logic)
    result = generate(s)
    text = spoiler(result)
    out = ROOT / "spoilers"
    out.mkdir(exist_ok=True)
    (out / f"spoiler_{s.seed}.txt").write_text(text)
    print("\n".join(text.splitlines()[:45]))
    if not a.dry_run:
        print("mod written to", apply(Game(), result))


if __name__ == "__main__":
    main()
