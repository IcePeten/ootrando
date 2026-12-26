import json
import re
from pathlib import Path

PROGRESSION = {
    "Item_Sword_Kokiri": "KokiriSword",
    "TBox_Shield_Deku": "DekuShield",
    "Shop_Weapon_Shield_Deku": "DekuShield",
    "Item_Range_SlingShot": "Slingshot",
    "Item_BombBag_Small": "BombBag",
    "Item_Boomerang": "Boomerang",
    "Item_GlassTruth": "Lens",
    "Item_Hammer": "Hammer",
    "Item_Range_Bow": "Bow",
    "Item_Hookshot": "HookshotItem",
    "Item_Longshot": "Longshot",
    "Item_HeavyBoot": "IronBoots",
    "Item_HoverBoot": "HoverBoots",
    "Item_Gauntlet_Silver": "SilverGauntlets",
    "Item_Gauntlet_Gold": "GoldGauntlets",
    "Item_Shield_Mirror": "MirrorShield",
    "Shop_Armor_Goron": "GoronTunic",
    "Shop_Armor_Zora": "ZoraTunic",
    "Item_Gauntlet_Goron": "GoronBracelet",
    "Item_Ocarina_Fairy": "FairyOcarina",
    "Item_Ocarina_Time": "OcarinaOfTime",
    "Item_Token_Gerudo": "GerudoCard",
    "Item_WeirdEgg": "WeirdEgg",
    "Item_AlarmCucco": "WeirdEgg",
    "Item_ZeldaLetter": "ZeldasLetter",
    "Item_Arrow_Light": "LightArrows",
    "Item_Arrow_Fire": "FireArrows",
    "Item_FairyBless_MP": "MagicMeter",
    "Item_FairyBless_MPDouble": "MagicMeter",
    "Item_DinFire": "DinsFire",
    "Item_Scale_Silver": "SilverScale",
    "Item_Scale_Gold": "GoldScale",
    "Item_Bottle": "BottleItem",
    "Item_Bottle_Milk": "BottleItem",
    "Item_Bottle_Letter": "RutosLetter",
}

EVENTS = {
    "Ocarina": "FairyOcarina | OcarinaOfTime",
    "StonesAtMoat": "C_Field & DekuTreeBeaten & DodongosBeaten & JabuBeaten",
    # The Door of Time opens to the Song of Time once the moat scene has played. Until December 20, 2026 the scene
    # always taught the song, so this was StonesAtMoat & Ocarina; it still is wherever the song stays there.
    "adult": "C_Field & (OpenDoorOfTime | (StonesAtMoat & Time))",
    # Dampé's race gave the Hookshot to every adult Link. HOOKSHOT_EVENTS takes over where it can be anywhere.
    "Hookshot": "adult",
    "GateOpen": "ZeldasLetter | OpenKakarikoGate",
    "Dive": "SilverScale | GoldScale",
    "Bottle": "BottleItem | RutosLetter",
    "RutosLetter": "C_Field & Dive",
    "KingZoraMoved": "OpenFountain | (C_ZD & RutosLetter)",

    "ZeldasLullaby": "C_HC & WeirdEgg",
    "SariasSong": "C_SFM & ZeldasLetter",
    "EponasSong": "C_Field & TalonHome & Ocarina",
    "SunsSong": "(C_Graveyard | A_Graveyard) & Lullaby",
    "SongOfTime": "StonesAtMoat",
    "SongOfStorms": "A_Kak & Ocarina",
    "MinuetOfForest": "A_LW & Saria",
    "BoleroOfFire": "A_DMCUpper | (A_GCDarunia & Tunic_Goron)",
    "SerenadeOfWater": "A_ZF & Bottle",
    "NocturneOfShadow": "A_Kak & ForestMedallion & FireMedallion & WaterMedallion",
    "RequiemOfSpirit": "A_Wasteland & LensUse",
    "PreludeOfLight": "adult & ForestMedallion",

    "Lullaby": "ZeldasLullaby & Ocarina",
    "Saria": "SariasSong & Ocarina",
    "Storms": "SongOfStorms & Ocarina",
    "Sun": "SunsSong & Ocarina",
    "Time": "SongOfTime & Ocarina",
    "Minuet": "MinuetOfForest & Ocarina",
    "Bolero": "BoleroOfFire & Ocarina",
    "Serenade": "SerenadeOfWater & Ocarina",
    "Nocturne": "NocturneOfShadow & Ocarina",
    "Requiem": "RequiemOfSpirit & Ocarina",
    "Prelude": "PreludeOfLight & Ocarina",
    "Epona": "adult & EponasSong & Ocarina",

    "Sticks": "KokiriSword | Slingshot | BombBag",
    "ChildWeapon": "KokiriSword | Sticks",
    "ChildAttack": "KokiriSword | Sticks | Slingshot | Boomerang | BombBag | DinsMagic",
    "DinsMagic": "DinsFire & Magic",
    "FireArrowsMagic": "adult & Bow & FireArrows & Magic",
    "ChildFire": "Sticks | DinsMagic",
    "AdultFire": "DinsMagic | FireArrowsMagic",
    "Magic": "MagicMeter",
    "LensUse": "Lens & Magic",
    "GoronTunicNpc": "A_GC & (BombBag | Bow | GoronBracelet)",
    "ZoraTunicNpc": "A_ZF & Bottle",
    "Tunic_Goron": "GoronTunic | GoronTunicNpc",
    "Tunic_Zora": "ZoraTunic | ZoraTunicNpc",
    "GerudoCard": "OpenFortress",
    # Talon and Malon only go home to the ranch after you wake him at the castle, which takes the cucco.
    "TalonHome": "C_HC & WeirdEgg",
    # The Dog Lady loses Richard once the gate to Death Mountain is open.
    "RichardLost": "GateOpen",
    # The frogs only play their bug game after hearing all six songs.
    "FrogsReady": "Lullaby & Saria & Sun & Time & Storms & EponasSong",

    "C_Field": "OpenExit | DekuTreeBeaten",
    "C_LW": "true",
    "A_LW": "adult",
    "A_KF": "adult",
    "C_SFM": "C_LW & (Slingshot | Sticks | KokiriSword | DinsMagic)",
    "A_SFM": "(A_LW & Saria) | (adult & Minuet)",
    "C_Market": "C_Field",
    "C_HC": "C_Market",
    "C_Kak": "C_Field",
    "A_Kak": "adult",
    "C_Graveyard": "C_Kak",
    "A_Graveyard": "adult",
    "C_DMT": "C_Kak & GateOpen",
    "A_DMT": "adult",
    "C_DMTSummit": "C_DMT & BombBag",
    "A_DMTSummit": "A_DMT & (BombBag | Hammer)",
    "C_GC": "C_DMT",
    "A_GC": "A_DMT",
    "C_GCDarunia": "C_GC & Lullaby",
    "A_GCDarunia": "A_GC & (Lullaby | BombBag | Bow | GoronBracelet)",
    "C_DMCUpper": "C_DMTSummit",
    "A_DMCUpper": "A_DMTSummit",
    "C_DMCLower": "C_GCDarunia",
    "A_DMCLower": "A_GCDarunia | (adult & Bolero)",
    "A_DMCCentral": "Tunic_Goron & (A_DMCLower | A_DMCUpper)",
    "C_ZR": "(C_Field & BombBag) | (C_LW & Dive)",
    "A_ZR": "adult",
    "C_ZD": "C_ZR & Lullaby",
    "A_ZD": "A_ZR & Lullaby",
    "C_ZF": "C_ZD & KingZoraMoved",
    "A_ZF": "A_ZD & KingZoraMoved",
    "A_LH": "adult",
    "C_GV": "C_Field",
    "A_GV": "adult",
    "A_GF": "A_GV & (Epona | Longshot)",
    "A_Wasteland": "A_GF & GerudoCard & (HoverBoots | Longshot)",
    "C_Colossus": "Requiem",
    "A_Colossus": "(A_Wasteland & LensUse) | (adult & Requiem)",

    "DekuTreeAccess": "OpenDeku | (KokiriSword & DekuShield)",
    "DCChild": "C_DMT & (BombBag | GoronBracelet)",
    "DCAdult": "A_DMT & (BombBag | Hammer | GoronBracelet)",
    # Past the first Lizalfos fight. The way up is a door that opens once three torches burn at the same time, then the
    # stairs that fall when their bomb flowers go off. Both stay open, so one age can open them for the other.
    "DCUpper": "(BombBag | GoronBracelet) & ((DCChild & ChildWeapon & ChildFire) | (DCAdult & AdultFire))",
    # Past the eyes that hold back the fire further up. They only wait a few seconds, so whoever shoots goes through.
    "DCEyes": "DCUpper & ((DCChild & ChildWeapon & Slingshot) | (DCAdult & Bow))",
    "SpiritChild": "C_Colossus & (Boomerang | Slingshot) & BombBag",
    "SpiritAdult": "A_Colossus & SilverGauntlets",
}

DUNGEONS = {
    "InsideTheDekuTree": ("DekuTreeBeaten", "DekuTreeAccess",
                          "ChildFire & Slingshot & DekuShield & ChildWeapon"),
    "DodongoCavern": ("DodongosBeaten", "DCChild | DCAdult",
                      "BombBag & DCUpper"),
    "InsideJabuJabuBelly": ("JabuBeaten", "C_ZF & Bottle & (Slingshot | Boomerang | BombBag)",
                            "Boomerang & ChildWeapon"),
    "ForestTemple": ("ForestMedallion", "A_SFM", "GoronBracelet & Bow"),
    "FireTemple": ("FireMedallion", "A_DMCCentral & Tunic_Goron", "Hammer & BombBag"),
    "WaterTemple": ("WaterMedallion", "A_LH & IronBoots & Tunic_Zora & Lullaby", "Longshot & Bow & BombBag"),
    "ShadowTemple": ("ShadowMedallion", "adult & Nocturne & AdultFire & LensUse",
                     "HoverBoots & BombBag & Lullaby & (Bow | Longshot)"),
    "SpiritTemple": ("SpiritMedallion", "SpiritChild | SpiritAdult",
                     "SpiritChild & SpiritAdult & MirrorShield & Lullaby & Bow & BombBag"),
    "BottomOfTheWell": ("WellCleared", "C_Kak & Storms", "Lullaby & LensUse"),
    "IceCavern": ("IceCavernCleared", "A_ZF", "Bottle"),
    "GerudoTrainingGround": ("TrainingGroundCleared", "A_GF & GerudoCard",
                             "Bow & LensUse & Hammer & SilverGauntlets & IronBoots & Tunic_Zora & Time"),
    "InsideGanonCastle": ("Ganon", "GanonBridge", "GanonTower"),
}

ROOM_RULES = {
    ("InsideTheDekuTree", 2): "DekuShield",
    **{("InsideTheDekuTree", r): "ChildFire & Slingshot" for r in (5, 6, 7, 8, 9, 10, 11)},
    **{("DodongoCavern", r): "BombBag | GoronBracelet" for r in (3, 5)},
    **{("DodongoCavern", r): "DCUpper" for r in (10, 11, 13, 18, 20, 22)},
    ("DodongoCavern", 16): "DCEyes",
    **{("InsideJabuJabuBelly", r): "Boomerang" for r in (3, 5, 12, 13, 14, 15)},
    ("BottomOfTheWell", 1): "LensUse",
    ("BottomOfTheWell", 2): "ChildFire",
    ("BottomOfTheWell", 3): "ChildFire",
    ("BottomOfTheWell", 4): "LensUse & Boomerang",
    ("BottomOfTheWell", 5): "LensUse & Boomerang",
    ("BottomOfTheWell", 6): "Lullaby & LensUse",
    ("BottomOfTheWell", 7): "LensUse & Boomerang",
    ("BottomOfTheWell", 8): "Lullaby & KokiriSword",
    ("BottomOfTheWell", 9): "BombBag",
    ("BottomOfTheWell", 11): "LensUse",
    **{("IceCavern", r): "Bottle" for r in range(4, 16)},
    **{("ForestTemple", r): "Bow | Time" for r in (8, 12, 14, 15)},
    ("ForestTemple", 4): "GoronBracelet",
    ("ForestTemple", 17): "GoronBracelet",
    **{("ForestTemple", r): "GoronBracelet & Bow" for r in (16, 18, 22, 27, 29)},
    **{("FireTemple", r): "Hammer" for r in (3, 17, 18)},
    ("FireTemple", 19): "Time",
    **{("FireTemple", r): "BombBag" for r in (4, 5, 7, 8, 10, 13)},
    ("FireTemple", 11): "BombBag & Hammer",
    ("FireTemple", 16): "BombBag & Bow",
    ("WaterTemple", 4): "Bow",
    ("WaterTemple", 7): "Bow",
    ("WaterTemple", 15): "Longshot & BombBag",
    ("WaterTemple", 17): "BombBag",
    ("WaterTemple", 20): "GoronBracelet",
    ("WaterTemple", 21): "Longshot",
    ("WaterTemple", 23): "Longshot & Bow",
    ("WaterTemple", 24): "Time & Bow",
    ("WaterTemple", 25): "BombBag",
    **{("ShadowTemple", r): "HoverBoots" for r in (6, 7)},
    **{("ShadowTemple", r): "HoverBoots & BombBag" for r in (11, 13, 14, 15, 16, 17)},
    **{("ShadowTemple", r): "HoverBoots & BombBag & Lullaby" for r in (19, 20, 21, 31)},
    ("ShadowTemple", 24): "HoverBoots & BombBag & Lullaby & (Bow | Longshot)",
    **{("SpiritTemple", r): "SpiritChild" for r in (2, 4, 6)},
    **{("SpiritTemple", r): "SpiritAdult" for r in (15, 16, 26)},
    ("SpiritTemple", 14): "SpiritAdult & Lullaby",
    ("SpiritTemple", 18): "SpiritAdult & MirrorShield",
    ("SpiritTemple", 23): "SpiritAdult & LensUse",
    ("SpiritTemple", 29): "SpiritAdult & Lullaby & Bow",
    ("SpiritTemple", 31): "SpiritAdult & MirrorShield",
    ("SpiritTemple", 33): "SpiritAdult & MirrorShield & Lullaby & Bow & BombBag",
    ("GerudoTrainingGround", 0): "Bow",
    ("GerudoTrainingGround", 3): "BombBag",
    ("GerudoTrainingGround", 4): "LensUse",
    ("GerudoTrainingGround", 5): "HoverBoots | Longshot",
    ("GerudoTrainingGround", 7): "Hammer & Bow",
    ("GerudoTrainingGround", 9): "Time & IronBoots & Tunic_Zora",
    ("GerudoTrainingGround", 10): "SilverGauntlets & LensUse & Bow",
    ("InsideGanonCastle", 2): "AdultFire & Bow",
    ("InsideGanonCastle", 5): "Bottle & Hammer & Bow",
    ("InsideGanonCastle", 8): "LensUse & Hammer & Bow",
    **{("InsideGanonCastle", r): "LensUse" for r in (12, 13, 17)},
    ("InsideGanonCastle", 24): "GanonTower",
}

DUNGEON_CHECKS = {
    "InsideTheDekuTree:37568": "ChildAttack",
    "InsideTheDekuTree:90388": "ChildAttack",
    "InsideTheDekuTree:70603": "Slingshot | Boomerang | BombBag | DinsMagic",
    "InsideTheDekuTree:43983": "Boomerang",
    "InsideTheDekuTree:51747": "DekuShield & ChildWeapon",
    "DodongoCavern:66065": "(DCChild & BombBag) | (DCAdult & (BombBag | Hammer))",
    "DodongoCavern:75927": "(DCChild & ChildWeapon) | DCAdult",
    "DodongoCavern:62270": "(DCChild & ChildWeapon) | DCAdult",
    "DodongoCavern:16382": "(DCChild & ChildWeapon) | DCAdult",
    "DodongoCavern:56886": "DCUpper & ((DCChild & BombBag) | (DCAdult & (BombBag | Hammer)))",
    "DodongoCavern:71603": "(DCChild & BombBag) | (DCAdult & (BombBag | Hammer))",
    "DodongoCavern:44121": "DCEyes",
    "DodongoCavern:93025": "DCEyes",
    "DodongoCavern:48957": "DCAdult & Longshot",
    "DodongoCavern:84829": "(DCChild & ChildAttack) | DCAdult",
    "DodongoCavern:06011": "(DCChild & Boomerang) | DCAdult",
    "DodongoCavern:94851": "(DCChild & BombBag) | (DCAdult & (BombBag | Hammer))",
    "DodongoCavern:43497": "BombBag & ((DCChild & Boomerang) | DCAdult)",
    "DodongoCavern:61389": "BombBag",
    "InsideJabuJabuBelly:32711": "ChildWeapon",
    "ForestTemple:85827": "GoronBracelet & Bow",
    "ForestTemple:40670": "GoronBracelet & Bow",
    "FireTemple:15044": "Longshot",
    "FireTemple:46138": "Longshot",
    "FireTemple:64248": "Hammer & BombBag",
    "WaterTemple:89517": "Longshot",
    "ShadowTemple:34372": "Longshot",
    "SpiritTemple:11131": "(SpiritAdult & AdultFire) | (SpiritChild & DinsMagic)",
    "SpiritTemple:28435": "SpiritAdult & Lullaby",
    "SpiritTemple:41804": "SpiritAdult",
    "SpiritTemple:34931": "SpiritAdult | (SpiritChild & Boomerang)",
    "SpiritTemple:42636": "Boomerang",
    "SpiritTemple:74946": "SpiritAdult | (SpiritChild & Boomerang)",
    "SpiritTemple:00600": "SpiritAdult",
    "SpiritTemple:95114": "SpiritAdult & Time",
    "SpiritTemple:14969": "SpiritAdult & MirrorShield",
    "BottomOfTheWell:28345": "Lullaby",
    "BottomOfTheWell:97760": "Lullaby",
    "GerudoTrainingGround:25188": "true",
    "InsideGanonCastle:76550": "GanonTower",
}

# Dodongo's Cavern in seeds made before December 26, 2026 (Settings.cavern_before_fix). These rules forgot the torches
# and the eyes on the way up, so an item could wait behind the very item it takes to get there (carlos).
OLD_CAVERN_DONE = "BombBag & ((DCChild & ChildWeapon) | DCAdult)"
OLD_CAVERN_ROOMS = {("DodongoCavern", r): "BombBag | GoronBracelet" for r in (3, 5, 10, 13, 16, 18, 20, 22)}
OLD_CAVERN_CHECKS = {
    "DodongoCavern:66065": "(DCChild & BombBag) | (DCAdult & (BombBag | Hammer))",
    "DodongoCavern:75927": "(DCChild & ChildWeapon) | DCAdult",
    "DodongoCavern:48957": "DCAdult & Longshot",
    "DodongoCavern:84829": "(DCChild & ChildAttack) | DCAdult",
    "DodongoCavern:06011": "(DCChild & Boomerang) | DCAdult",
    "DodongoCavern:94851": "(DCChild & ChildAttack) | DCAdult",
    "DodongoCavern:43497": "(DCChild & BombBag & Boomerang) | (DCAdult & (BombBag | Hammer))",
    "DodongoCavern:61389": "BombBag & ((DCChild & ChildWeapon) | DCAdult)",
}

# Cracked rocks the area's own logic watches: some cover a hole, others set something off once they break. A copy that
# comes back can't take their place, so what was inside is gone if you leave it. From December 26, 2026 (see
# Settings.cavern_before_fix) they only hold things nobody will miss.
WIRED_ROCKS = {
    *(f"BottomOfTheWell:{h}" for h in ("00352", "13404", "53824", "60693", "61374", "88124", "91587", "96486")),
    *(f"DeathMountainCrater:{h}" for h in ("20106", "34715", "48969")),
    *(f"DeathMountainTrail:{h}" for h in ("48861", "64267", "68148")),
    *(f"FireTemple:{h}" for h in ("37506", "94248", "96849")),
    *(f"GerudoValley:{h}" for h in ("23141", "28789", "48394")),
    "HyruleField:65995", "LostWood:17518", "LostWood:97501",
    *(f"ZoraRiver:{h}" for h in ("00955", "66026", "93756")),
}

AREAS = {
    "KokiriForest": ("true", "A_KF"),
    "LostWood": ("C_LW", "A_LW"),
    "SacredForestMeadow": ("C_SFM", "A_SFM"),
    "HyruleField": ("C_Field", "adult"),
    "HyruleCastle": ("C_HC", None),
    "Market": ("C_Market", "adult"),
    "KakarikoVillage": ("C_Kak", "A_Kak"),
    "Graveyard": ("C_Graveyard", "A_Graveyard"),
    "DeathMountainTrail": ("C_DMT", "A_DMT"),
    "GoronCity": ("C_GC", "A_GC"),
    "DeathMountainCrater": ("C_DMCUpper | C_DMCLower", "A_DMCUpper | A_DMCLower"),
    "ZoraRiver": ("C_ZR", "A_ZR"),
    "ZoraDomain": ("C_ZD", "A_ZD"),
    "ZoraFountain": ("C_ZF", "A_ZF"),
    "GerudoValley": ("C_GV", "A_GV"),
    "GerudoFortress": (None, "A_GF"),
    "HountedWasteland": (None, "A_Wasteland"),
    "DesertColossus": ("C_Colossus", "A_Colossus"),
    "GanonCastle": (None, "adult"),
}

# Places in an area that its entrances don't all lead to. In the Crater, the Trail entrance opens on the upper ledges
# and Goron City's door on the lower ones, with no way between them on foot. The middle, by the Fire Temple, needs the
# Bolero or a Goron Tunic. Rocks that child and adult Link each have their own copy of are in here twice.
SPOT_AREAS = {f"{area}:{spot}": ways for area, ways, spots in (
    ("DeathMountainCrater", ("C_DMCUpper", "A_DMCUpper"),
     "48969 59917 35962 37583 50469 63605 96445 05765 33208 56692 97436 24143 02353 71732 15143 36735 52220 30073 "
     "43910 47608 14559 27238 33052 77552 32827 76809 47838 87273 75498 88380 38160 40100 01603"),
    ("DeathMountainCrater", ("Bolero", "A_DMCCentral"),
     "99972 40295 04200 66226 13863 15210 92135 87510 98561"),
    ("DeathMountainCrater", (None, "A_DMCUpper & A_DMCCentral & HoverBoots"),
     "37922 29814 22823 75366 80694 51672 87002"),
    ("DeathMountainTrail", ("C_DMTSummit", "A_DMTSummit"), "54752 42065"),
) for spot in spots.split()}

CHECKS = {
    "KokiriForest:87229": "C_Field | A_KF",
    "KokiriForest:31424": "C_Field | A_KF",
    "KokiriForest:53848": "ChildAttack",
    "LostWood:47230": "A_SFM & Longshot",
    "LostWood:27112": "C_LW & Bottle",
    "HyruleField:23154": "(C_Field & BombBag) | (adult & (BombBag | Hammer))",
    "HyruleField:36203": "A_LH & Ocarina & Longshot",
    "HyruleField:60331": "A_LH & IronBoots",
    "HyruleField:91711": "A_LH & Longshot",
    "HyruleCastle:62607": "C_HC & Storms & BombBag & Boomerang",
    "KakarikoVillage:06002": "C_Kak & (Boomerang | Storms)",
    "Graveyard:56087": "(C_Graveyard | A_Graveyard) & Sun",
    "Graveyard:84951": "A_Graveyard & Longshot",
    "Graveyard:97198": "A_Graveyard",
    "Graveyard:59554": "A_Graveyard",
    "Graveyard:71947": "A_Graveyard",
    "Graveyard:94602": "A_Graveyard",
    "DeathMountainTrail:91725": "(C_DMT & BombBag) | (A_DMT & (BombBag | Hammer))",
    "DeathMountainTrail:82696": "(C_DMT & BombBag & Boomerang) | (A_DMT & (BombBag | Hammer))",
    "DeathMountainTrail:21346": "A_DMT & Hammer",
    "DeathMountainTrail:38406": "A_DMTSummit & Hammer",
    "DeathMountainTrail:87506": "C_DMT & Bottle & (BombBag | GoronBracelet)",
    "GoronCity:65014": "A_GC & (Hammer | SilverGauntlets)",
    "GoronCity:09858": "A_GC & (Hammer | SilverGauntlets)",
    "GoronCity:55120": "(C_GC & BombBag) | (A_GC & (BombBag | Hammer | SilverGauntlets))",
    "GoronCity:13434": "(C_GC & BombBag) | (A_GC & (BombBag | Hammer | SilverGauntlets))",
    "GoronCity:55163": "C_GC & BombBag",
    "DeathMountainCrater:32045": "C_DMCUpper | A_DMCUpper",
    "DeathMountainCrater:86545": "C_ZR & Bolero & A_DMCUpper & A_DMCCentral & HoverBoots",
    "DeathMountainCrater:11695": "C_DMCUpper",
    "DeathMountainCrater:65076": "Bolero & Bottle",
    "DeathMountainCrater:54574": "C_DMCUpper & ChildAttack",
    "ZoraRiver:08272": "C_ZR | (A_ZR & HoverBoots)",
    "ZoraRiver:29345": "C_ZR | (A_ZR & HoverBoots)",
    "ZoraDomain:39233": "C_ZD & ChildFire",
    "ZoraFountain:90602": "A_ZF & IronBoots",
    "ZoraFountain:03742": "(C_ZF & Boomerang) | (A_ZF & SilverGauntlets & (BombBag | Hammer))",
    "GerudoValley:87133": "(C_GV | A_GV) & Storms & LensUse",
    "GerudoValley:55604": "A_GV & Storms",
    "GerudoValley:63865": "C_GV & Storms",
    "GerudoValley:90922": "C_GV | (A_GV & Longshot)",
    "GerudoValley:11229": "A_GF & Hammer",
    "GerudoValley:61465": "A_GF",
    "GerudoValley:53934": "A_GF",
    "GerudoFortress:97715": "A_GF & (HoverBoots | Longshot)",
    "GerudoFortress:52038": "A_GF & GerudoCard",
    "HountedWasteland:92638": "A_Wasteland & AdultFire",
    "DesertColossus:05179": "SpiritChild",
    "DesertColossus:63548": "SpiritAdult",
    "DesertColossus:34681": "A_Colossus & Requiem",
    "DesertColossus:17210": "A_Colossus",
    "DesertColossus:12936": "A_Colossus & Longshot",
}
# Rocks in Kokiri Forest that are only there for adult Link once the Forest Temple is done.
NEW_CHECKS = {f"KokiriForest:{spot}": "A_KF & ForestMedallion"
              for spot in "74159 39212 53879 39196 49371 65988 53270 00407".split()}
CHECKS.update(NEW_CHECKS)
# These are gone for good at some point: four Kokiri Forest rocks once the Forest Temple is done, and the pots in the
# castle's grounds are only there while you run from its collapse. Nothing is hidden in them.
GONE_SPOTS = {f"KokiriForest:{spot}" for spot in "00238 76374 65646 16369".split()} | \
    {f"GanonCastle:{spot}" for spot in "38362 95685 72668 18652 34021 14230 15754".split()}
# Corrected on December 16, 2026, after the spots above; Settings.old_ledges leaves them out. They stand on ledges that only
# a Magic Bean or the scarecrow takes you to, down holes, or across the broken bridge in Gerudo Valley. The bean comes from
# Zora's River, child Link plants it and adult Link rides it. Child Link can see the rocks on the Colossus ledge, but not
# get there.
LEDGE_AREAS = {f"{area}:{spot}": ways for area, ways, spots in (
    ("KokiriForest", (None, "A_KF & C_ZR"), "06174 24835 75366 88043 69244 45514 02538 12709 08115"),
    ("GoronCity", (None, "A_GC & Tunic_Goron"), "16662 52230"),
    ("GerudoValley", ("C_GV & Storms", "A_GF & Storms"), "77403 70510 68351 45114 33762 62657 15422 69852"),
    ("GerudoValley", ("C_GV", "A_GF"),
     "80973 92596 00269 00001 57520 61540 09937 92194 86599 23141 48394 28789 41352 61370 91464 66308"),
    ("DesertColossus", (None, "A_Colossus & Requiem & C_ZR"),
     "42969 74839 43681 07938 28505 49070 10682 51857 78483 05208 30312 70117 89437 32812"),
) for spot in spots.split()}
LEDGE_CHECKS = {
    "LostWood:89279": "A_LW & C_ZR",
    "HyruleField:92415": "A_LH & Ocarina & Longshot",
    "DeathMountainTrail:54487": "C_ZR & C_DMT & A_DMT & (BombBag | GoronBracelet)",
    "ZoraFountain:40138": "A_ZF & Ocarina & Longshot",
    "GerudoValley:87133": "(C_GV | A_GF) & Storms & LensUse",
    "GerudoValley:55604": "A_GF & Storms",
    "DesertColossus:34681": "A_Colossus & Requiem & C_ZR",
}
# Corrected on December 17, 2026; Settings.old_roof leaves them out. Both are in the fenced yard behind Impa's house in
# Kakariko. The top of the shed there is only reached by dropping down from the roof, and only the owl on top of Death
# Mountain takes child Link onto that roof; story._owl_flies has him offer it every time. The Gold Skulltula is high on
# the wall above the yard, out of reach of adult Link's sword.
ROOF_CHECKS = {
    "KakarikoVillage:80222": "C_DMTSummit",
    "KakarikoVillage:47792": "A_Kak & Hookshot",
}
# What these events took before December 16, 2026, for rescue links to seeds made until then: see Settings.old_spots.
OLD_EVENTS = {"TalonHome": "ZeldasLetter", "RichardLost": "true", "FrogsReady": "Ocarina"}
# What these needed before December 15, 2026, for rescue links to seeds made until then: see location_rule.
OLD_CRATER_CHECKS = {
    "DeathMountainCrater:32045": "A_DMCCentral & HoverBoots",
    "DeathMountainCrater:86545": "C_DMCUpper | A_DMCUpper",
    "DeathMountainCrater:11695": "C_DMCLower",
    "DeathMountainCrater:65076": "C_DMCLower & Bottle",
}
CHECK_KEYS = {"DesertColossus:05179": "SpiritTemple", "DesertColossus:63548": "SpiritTemple"}

SHOP_RULES = {
    "GoronCity": "(C_GC & (BombBag | GoronBracelet | ChildFire)) | (A_GC & (BombBag | Bow | GoronBracelet))",
}

OBJECT_RULES = {
    "Obj_BrokenRock_A_01": ("BombBag", "BombBag | Hammer"),
    "Obj_BrokenRock_A_02": ("false", "Hammer"),
    "Obj_Kokiri_Beehive_A_01": ("Slingshot | Boomerang | BombBag", "true"),
    "Obj_Heart_InWater": ("Dive", "Dive | IronBoots"),
}

SKULLTULA_RULES = {
    "bean": ("Bottle", "false"),
    "box": ("ChildAttack", "true"),
    "tree": ("ChildAttack", "true"),
    "wall": ("Boomerang", "true"),
}
CHILD_DUNGEONS = {"InsideTheDekuTree", "InsideJabuJabuBelly", "BottomOfTheWell"}

GROTTO_COVERS = {
    "storms": ("Storms", "Storms"),
    "blast": ("BombBag", "BombBag | Hammer"),
    "silver": ("false", "SilverGauntlets"),
    "hammer": ("false", "Hammer"),
    "open": ("true", "true"),
}
GROTTO_INSIDE = {
    "fight": ("KokiriSword | Sticks | DinsMagic", "true"),
    "fire": ("DinsMagic", "AdultFire"),
    "bombs": ("BombBag", "BombBag"),
    "dive": ("GoldScale", "IronBoots | GoldScale"),
    "none": ("true", "true"),
}
GROTTO_HOLES = {"17": ("false", "Tunic_Goron")}

TRIAL_RULES = {
    "Forest": "AdultFire",
    "Fire": "Tunic_Goron & GoldGauntlets & Longshot",
    "Water": "Bottle & Hammer",
    "Shadow": "Hammer & LensUse & (FireArrowsMagic | (Longshot & (HoverBoots | DinsMagic)))",
    "Spirit": "MirrorShield & BombBag",
    "Light": "GoldGauntlets & LensUse",
}
BRIDGE_RULES = {
    "vanilla": "adult & ShadowMedallion & SpiritMedallion & LightArrows",
    "open": "adult",
}
GANON_FIGHT = "adult & LightArrows & Bow & Magic"

LOGIC_LEVELS = {
    "safe": "Safe: follows the game's real requirements, and also expects each dungeon's main item before its other rooms.",
    "relaxed": "Relaxed: follows the game's real requirements room by room, nothing extra.",
    "none": "No Logic: anything can be anywhere. The seed may not be beatable.",
}
SAFE_DUNGEON_ITEMS = {
    "InsideTheDekuTree": "Slingshot",
    "DodongoCavern": "BombBag",
    "InsideJabuJabuBelly": "Boomerang",
    "ForestTemple": "Bow",
    "FireTemple": "Hammer",
    "WaterTemple": "Longshot",
    "ShadowTemple": "HoverBoots",
    "SpiritTemple": "MirrorShield",
    "BottomOfTheWell": "Lens",
    "IceCavern": "IronBoots",
}

# From December 20, 2026 the Hookshot is in the item pool (see Settings.pool_before_fix). Until then Dampé's race gave it
# to every adult Link, so no rule had to ask for it. These do, wherever the game's hookshot targets or the original
# game's layout need it; where it wasn't clear, they ask for it anyway. The Longshot counts as a Hookshot.
HOOKSHOT_EVENTS = {
    "Hookshot": "adult & (HookshotItem | Longshot)",
    # The bridge from Goron City's side of the crater to the Fire Temple is broken: the Hookshot or the Hover Boots get
    # across, and the Bolero of Fire lands past it.
    "A_DMCCentral": "Tunic_Goron & ((adult & Bolero) | ((A_DMCLower | A_DMCUpper) & (Hookshot | HoverBoots)))",
}
# The tree branch up to the Forest Temple's door, and the Water Temple all over.
HOOKSHOT_ENTRIES = {"ForestTemple": "Hookshot", "WaterTemple": "Hookshot"}
# Past the Shadow Temple's wind, the Spirit Temple's last door, and the Training Ground's hookshot rooms.
HOOKSHOT_DONE = {"ShadowTemple": "Hookshot", "SpiritTemple": "Hookshot", "GerudoTrainingGround": "Hookshot"}
HOOKSHOT_ROOMS = {
    *(("FireTemple", r) for r in (2, 5, 8)),
    *(("ShadowTemple", r) for r in (12, 13, 14, 15, 16, 17, 19, 20, 21, 24, 30, 31)),
    *(("SpiritTemple", r) for r in (14, 29)),
    *(("GerudoTrainingGround", r) for r in (2, 3, 6, 7, 9, 10)),
    *(("InsideGanonCastle", r) for r in (3, 8, 10, 14, 16)),
}
HOOKSHOT_ROOM_RULES = {("GerudoTrainingGround", 5): "Longshot | (HoverBoots & Hookshot)"}
HOOKSHOT_CHECKS = {
    "DodongoCavern:06011": "(DCChild & Boomerang) | (DCAdult & Hookshot)",
    "SpiritTemple:28435": "SpiritAdult & Lullaby & (Hookshot | HoverBoots)",
    "SpiritTemple:41804": "SpiritAdult & Hookshot",
    "SpiritTemple:34931": "(SpiritAdult & Hookshot) | (SpiritChild & Boomerang)",
    "SpiritTemple:74946": "(SpiritAdult & Hookshot) | (SpiritChild & Boomerang)",
    "SpiritTemple:95114": "SpiritAdult & Time & (Hookshot | Bow)",
    "HyruleField:60331": "A_LH & IronBoots & Hookshot",
    "DesertColossus:17210": "A_Colossus & Hookshot",
    "GerudoValley:61465": "A_GF & Hookshot",
    "GerudoValley:53934": "A_GF & Hookshot",
    "GerudoFortress:52038": "A_GF & GerudoCard & Hookshot",
    "ZoraFountain:03742": "(C_ZF & Boomerang) | (A_ZF & SilverGauntlets & (BombBag | Hammer) & Hookshot)",
}
HOOKSHOT_TRIALS = {"Spirit": "Hookshot", "Light": "Hookshot"}
# A Gold Skulltula's token stays where it dies: on a wall adult Link reaches it with the Hookshot.
HOOKSHOT_SKULLTULA_KINDS = {"wall"}
MIXED_DUNGEONS = {"DodongoCavern", "SpiritTemple"}

EXCLUDED_EVENTS = ("MiniGame_",)
EXCLUDED_AREAS = {"DreamWorld"}
# Dampé's race prizes for the first race and the timed one. The race picks which chest comes up, so the rupee chests
# that stand in for them on later runs stay as they are.
DAMPE_PRIZES = {"16041366920820397198", "5534919361313859554"}
EXCLUDED_ITEMS = {"Item_Dungeon_SmallKey", "Item_Dungeon_BossKey", "Obj_MiniGame_SmallKey"}
# Only in seeds made before December 20, 2026 (Settings.pool_before_fix).
OLD_EXCLUDED_ITEMS = {"Item_ScrubBusinessSeed"}
EXCLUDED_ACTORS = ("Obj_HrlCity_Shop_TBox", "Obj_Dungeon_SmallKey", "Shop_Mask_", "Item_OrnamentalBottle_Milk")
FLOOR_KEY = "Obj_Dungeon_SmallKey"
TREASURE_PRIZE = "16881481538337649070"

_DATA = json.loads((Path(__file__).resolve().parent / "data" / "logic_data.json").read_text())
GROTTO_MEMBERS = _DATA["grotto_members"]
GROTTO_TABLE = _DATA["holes"]
SKULLTULA_KINDS = _DATA["skulltulas"]


class Rule:
    TOKEN = re.compile(r"\s*([A-Za-z_][A-Za-z0-9_]*|[&|()])")

    def __init__(self, text):
        self.text = text
        self.tokens = self.TOKEN.findall(text)
        self.pos = 0
        self.fn = self._or()

    def _or(self):
        parts = [self._and()]
        while self.pos < len(self.tokens) and self.tokens[self.pos] == "|":
            self.pos += 1
            parts.append(self._and())
        return parts[0] if len(parts) == 1 else (lambda s, p=parts: any(f(s) for f in p))

    def _and(self):
        parts = [self._atom()]
        while self.pos < len(self.tokens) and self.tokens[self.pos] == "&":
            self.pos += 1
            parts.append(self._atom())
        return parts[0] if len(parts) == 1 else (lambda s, p=parts: all(f(s) for f in p))

    def _atom(self):
        tok = self.tokens[self.pos]
        self.pos += 1
        if tok == "(":
            fn = self._or()
            self.pos += 1
            return fn
        if tok == "true":
            return lambda s: True
        if tok == "false":
            return lambda s: False
        return lambda s, t=tok: t in s

    def __call__(self, state):
        return self.fn(state)


BASE_EVENTS = dict(EVENTS)
_EVENT_RULES = {}
_CACHE = {}
SMALL_KEYS = {}


def _all(*parts):
    parts = [p for p in parts if p and p != "true"]
    if not parts:
        return "true"
    if "false" in parts:
        return "false"
    return " & ".join(f"({p})" for p in parts)


def _any(*parts):
    parts = [p for p in parts if p and p != "false"]
    if not parts:
        return "false"
    if "true" in parts:
        return "true"
    return " | ".join(f"({p})" for p in parts)


def dungeon_entry(area, hookshot=False):
    return _all(DUNGEONS[area][1], HOOKSHOT_ENTRIES.get(area) if hookshot else None)


def configure(overrides=None, bridge="vanilla", trials=6, small_keys=None, boss_keys=None, hookshot=False,
              old_cavern=False):
    """hookshot: the Hookshot is in the item pool, so the rules that need it ask for it (see HOOKSHOT_EVENTS).
    old_cavern: see OLD_CAVERN_ROOMS."""
    global _EVENT_RULES
    SMALL_KEYS.clear()
    SMALL_KEYS.update(small_keys or {})
    events = dict(BASE_EVENTS)
    if hookshot:
        events.update(HOOKSHOT_EVENTS)
    for area, (event, _, done) in DUNGEONS.items():
        needs = SMALL_KEYS.get(area, []) + ([boss_keys[area]] if boss_keys and area in boss_keys else [])
        if old_cavern and area == "DodongoCavern":
            done = OLD_CAVERN_DONE
        events[event] = _all(dungeon_entry(area, hookshot), done, HOOKSHOT_DONE.get(area) if hookshot else None, *needs)
    events.update(overrides or {})
    if isinstance(trials, int):
        trials = list(TRIAL_RULES)[:max(0, min(6, trials))]
    tower = [_all(TRIAL_RULES[t], HOOKSHOT_TRIALS.get(t) if hookshot else None) for t in trials]
    events["GanonBridge"] = BRIDGE_RULES.get(bridge, BRIDGE_RULES["vanilla"])
    events["GanonTower"] = _all("GanonBridge", *(["LightArrows & Bow & Magic"] + tower if tower else []))
    ganon_needs = SMALL_KEYS.get("InsideGanonCastle", []) + (
        [boss_keys["InsideGanonCastle"]] if boss_keys and "InsideGanonCastle" in boss_keys else [])
    events["Ganon"] = _all("GanonBridge", "GanonTower", GANON_FIGHT, *ganon_needs)
    EVENTS.clear()
    EVENTS.update(events)
    _EVENT_RULES = {name: Rule(text) for name, text in events.items()}


def extend_events(extra):
    set_events({name: _any(EVENTS[name], text) if name in EVENTS else text for name, text in extra.items()})


def set_events(texts):
    EVENTS.update(texts)
    _EVENT_RULES.update({name: Rule(text) for name, text in texts.items()})


def rule(text):
    if text not in _CACHE:
        _CACHE[text] = Rule(text)
    return _CACHE[text]


def expand(items):
    """Adds every fixed event the items unlock, until nothing changes."""
    state = set(items)
    changed = True
    while changed:
        changed = False
        for name, r in _EVENT_RULES.items():
            if name not in state and r(state):
                state.add(name)
                changed = True
    return state


def check_key(loc):
    return f"{loc['area']}:{loc['hash'][-5:]}"


def ages(loc):
    variants = " ".join(loc["variants"])
    child = "Child" in variants or "Adult" not in variants
    adult = "Adult" in variants or "Child" not in variants
    return child, adult


def location_rule(loc, level="safe", old_crater=False, old_spots=False, old_ledges=False, old_roof=False,
                  hookshot=False, old_cavern=False):
    """What it takes to reach a spot. The old_ switches are for seeds made before those rules were corrected: the
    right rules move their items, so the mod wouldn't match the player's save anymore. A spot the game holds more than
    once, like a shop's shelf, is in reach as soon as one of its copies is. hookshot: see configure."""
    if level == "none":
        return rule("true")
    texts = [_dungeon_rule(d, level, hookshot, old_cavern) if d["area"] in DUNGEONS
             else _overworld_rule(d, old_crater, old_spots, old_ledges, old_roof, hookshot)
             for d in [loc, *loc.get("copies", [])]]
    return rule(texts[0] if len(texts) == 1 else _any(*dict.fromkeys(texts)))


def _dungeon_rule(loc, level, hookshot=False, old_cavern=False):
    area = loc["area"]
    beaten = DUNGEONS[area][0]
    if loc.get("actor") == "Obj_Heart_Container":
        return beaten
    key, room = check_key(loc), (area, loc["room"])
    old_cavern = old_cavern and area == "DodongoCavern"
    room_rules, checks = (OLD_CAVERN_ROOMS, OLD_CAVERN_CHECKS) if old_cavern else (ROOM_RULES, DUNGEON_CHECKS)
    room_rule = HOOKSHOT_ROOM_RULES.get(room, room_rules.get(room)) if hookshot else room_rules.get(room)
    check = HOOKSHOT_CHECKS.get(key, checks.get(key)) if hookshot else checks.get(key)
    parts = [dungeon_entry(area, hookshot), room_rule, check]
    if hookshot and room in HOOKSHOT_ROOMS:
        parts.append("Hookshot")
    if loc["kind"] == "skulltula" and key not in checks:
        if area in CHILD_DUNGEONS:
            parts.append("Boomerang")
        elif hookshot:
            parts.append("Hookshot | Boomerang" if area in MIXED_DUNGEONS else "Hookshot")
    if level == "safe" and area in SAFE_DUNGEON_ITEMS and loc["room"] not in (0, None):
        main = SAFE_DUNGEON_ITEMS[area]
        if PROGRESSION.get(loc["item"]) != main and loc["item"] not in ("Item_Dungeon_Map", "Item_Dungeon_Compass"):
            parts.append("LensUse" if main == "Lens" else main)
    parts += SMALL_KEYS.get(area, [])
    return _all(*parts)


def _overworld_rule(loc, old_crater=False, old_spots=False, old_ledges=False, old_roof=False, hookshot=False):
    key = check_key(loc)
    area = AREAS.get(loc["area"]) if old_crater else SPOT_AREAS.get(key) or AREAS.get(loc["area"])
    if hookshot and key in HOOKSHOT_CHECKS:
        return HOOKSHOT_CHECKS[key]
    if not (old_crater or old_spots or old_ledges or old_roof) and key in ROOF_CHECKS:
        return ROOF_CHECKS[key]
    if not (old_crater or old_spots or old_ledges):
        if key in LEDGE_CHECKS:
            return LEDGE_CHECKS[key]
        area = LEDGE_AREAS.get(key) or area
    if area is None:
        return "false"
    if key in CHECKS and not (old_spots and key in NEW_CHECKS):
        check = OLD_CRATER_CHECKS.get(key, CHECKS[key]) if old_crater else CHECKS[key]
        return _all(check, *SMALL_KEYS.get(CHECK_KEYS.get(key), []))
    child_ok, adult_ok = ages(loc)
    child = area[0] if child_ok else None
    adult = area[1] if adult_ok else None
    extra_c, extra_a = [], []
    hole = GROTTO_MEMBERS.get(loc["hash"])
    if hole is not None:
        info = GROTTO_TABLE[hole]
        cover = GROTTO_HOLES.get(hole) or GROTTO_COVERS[info["cover"]]
        inside = GROTTO_INSIDE[info["inside"]]
        extra_c += [cover[0], inside[0]]
        extra_a += [cover[1], inside[1]]
    if loc["kind"] == "skulltula":
        name = SKULLTULA_KINDS.get(loc["hash"], "wall")
        kind = SKULLTULA_RULES[name]
        extra_c.append(kind[0])
        if kind[1] == "false":
            adult = None
        elif hookshot and name in HOOKSHOT_SKULLTULA_KINDS:
            extra_a.append("Hookshot")
    if loc["kind"] == "shop" and loc["area"] in SHOP_RULES:
        return SHOP_RULES[loc["area"]]
    need = OBJECT_RULES.get(loc.get("actor"))
    if need and loc["kind"] in ("breakable", "rock", "heart", "rupee", "floor"):
        extra_c.append(need[0])
        extra_a.append(need[1])
    return _any(_all(child, *extra_c) if child else None, _all(adult, *extra_a) if adult else None)


def is_shuffled(loc, keys=False, old_pool=True):
    """keys: the spot holds a key that Keysanity shuffles. old_pool: see Settings.pool_before_fix."""
    if loc["hash"] == TREASURE_PRIZE or (not old_pool and loc["hash"] in DAMPE_PRIZES):
        return True
    excluded = EXCLUDED_ITEMS | OLD_EXCLUDED_ITEMS if old_pool else EXCLUDED_ITEMS
    if loc["area"] in EXCLUDED_AREAS or (loc["item"] in excluded and not keys):
        return False
    if loc["actor"].startswith(EXCLUDED_ACTORS) and not (keys and loc["actor"] == FLOOR_KEY):
        return False
    if loc["event"] and loc["event"].startswith(EXCLUDED_EVENTS):
        return False
    return loc["area"] in AREAS or loc["area"] in DUNGEONS


configure()
