"""Item Help's "More help.": what it takes to get to a spot, and how.

It follows the rules the seed was made with (logic.EVENTS as generate configured them) and the items the playthrough has
by the time it reaches the spot, picks the cheapest way there, preferring items the seed can't do without, and words it:
what you need, whether to go as child or adult Link, then the steps that aren't obvious, in order. Milestones, like
growing up or beating a dungeon, are one step; what those take isn't listed again.

Names of places and items are the game's own in every language; the sentences are in data/game_text.json."""
import re
import struct

import hints
import keys
import logic
import places
import songs

MORE = "More help."
LINES = 3  # what a dialog box of the game holds; longer text goes on after a page break
MOST_PAGES = 8  # the longest message the game has
PAGE_BREAK = (0x0E, 0, 4, 0)  # the tag between two pages of a message: group 0, type 4, no parameters

NEED = "What you need: {0}."
NEED_NONE = "You don't need any items to get there."
UP_TO = "{0} (up to {1})"
CHILD = "Go there as child Link."
ADULT = "Go there as adult Link."
GROW_UP = "To become adult Link, get the three Spiritual Stones and play {0} at the altar in {1}."
STONES = "Get the three Spiritual Stones, then go to the drawbridge of {0}."
BEAT = "Beat the boss of {0} first."
LEARN = "Learn {0} in {1}."
WARP = "Play {0} to warp to {1}."
PLAY = "Play {0} there."
THERE = "At the spot itself, you'll need: {0}."
ROCKS = "Rocks block the way into {0}. Use {1} to get through."
FLOWER = "Rocks block the way into {0}. Use {1} to pick up a bomb flower nearby, and throw it at the rocks."
ROCKS_TOP = "Rocks block the way to the top of {0}. Use {1} to get through."
POND = ("The pond in {0} has an underwater tunnel that comes out in {1}, behind the rocks. From {2}, go right, left, "
        "then right.")
WATERFALL = "Play {0} in front of the big waterfall in {1}."
GUARD = "Show {0} to the guard at the gate in {1}."
TALON = "Let {0} hatch, then wake Talon outside {1}."
MIDO_SONG = "Play {0} for Mido in {1}."
MIDO_GEAR = "Show Mido {0} and {1} in {2}."
DARUNIA = "Play {0} in front of Darunia's door at the bottom of {1}."
ROLLING = "Stop the rolling Goron in {0}. He gives you {1} and opens the doors."
STATUE = "Behind the statue in Darunia's room in {0} is a way into {1}."
CROSS = "Use {1} to get across in {0}."
KING_ZORA = "Show {0} to King Zora in {1}."
LETTER = "Dive in {1} to find {0}."
RED_ICE = "Melt the red ice with blue fire. You can carry blue fire in {0}."
FROZEN_KING = "Free King Zora in {0} with blue fire from {1}, and he gives you {2}."
RACE = "Win Epona in the races at {0} as adult Link."
JUMP = "Jump over the broken bridge in {0} on Epona."
GHOST = "Use {0} to follow the ghost through {1}."
TORCHES = ("In {0}, light the three torches at the same time to open a door. Then set off the bomb flowers to bring the "
           "stairs down.")
EYES = "In {0}, shoot the eyes to hold back the fire, then run past."
FISH = "Drop a fish from {0} in front of Lord Jabu-Jabu in {1}."
TREE = "Use {0} on the tree at the entrance of {1}."
SINK = "The way into {0} is at the bottom of {1}. Use {2} to sink down there."
ALL_TORCHES = "Light the torches in front of {0} with {1}."
WELL = "Play {0} in the windmill in {1} as child Link to drain the well."
HOLE = "It's down an open hole in the ground."
HOLE_USE = "It's down a hidden hole. Use {0} to open it."
HOLE_PLAY = "It's down a hidden hole. Play {0} to open it."
BEAN = ("Plant one of the Magic Beans sold in {0} in the soft soil in {1} as child Link, then ride the plant as adult "
        "Link.")
SCARECROW = "Call the scarecrow with his song and use {0} on him."
OWL = "From the top of {0}, the owl takes child Link to a roof in {1}. Drop down from there."
BUGS = "Let bugs from {0} loose on the soft soil to bring out the Gold Skulltula."

START = (NEED, NEED_NONE, CHILD, ADULT)  # these come first, on one page if they fit

LULLABY = "Item_Melody_ZeldaLullaby"
# Songs the player learns from their teacher when they aren't items in the seed: the song and where.
SONGS = {"ZeldasLullaby": (LULLABY, "HyruleCastle"), "SariasSong": ("Item_Melody_SariaSong", "SacredForestMeadow"),
         "EponasSong": ("Item_Melody_EponaSong", "LonLonRanch"), "SunsSong": ("Item_Melody_SunSong", "Graveyard"),
         "SongOfTime": (songs.TIME_SONG, "HyruleField"), "SongOfStorms": ("Item_Melody_StormSong", "KakarikoVillage"),
         "MinuetOfForest": ("Item_Melody_ForestMinuet", "SacredForestMeadow"),
         "BoleroOfFire": ("Item_Melody_FireBolero", "DeathMountainCrater"),
         "SerenadeOfWater": ("Item_Melody_WaterSerenade", "IceCavern"),
         "NocturneOfShadow": ("Item_Melody_ShadowNocturne", "KakarikoVillage"),
         "RequiemOfSpirit": ("Item_Melody_SpiritRequiem", "DesertColossus"),
         "PreludeOfLight": ("Item_Melody_LightPrelude", "TimeTemple")}
STICK = "Item_DekuStick"
# What the list of items calls a logic token. Deku Sticks are for sale and lie around, so the rules count them by other
# items, but the player needs to hear of the sticks.
ITEMS = {token: item for item, token in reversed(list(logic.PROGRESSION.items())) if not item.startswith("Rando_")}
ITEMS.update({event: song for event, (song, _) in SONGS.items()})
ITEMS["Sticks"] = STICK
FROM_STORY = {*SONGS, "RutosLetter", "GerudoCard"}  # items that events can give too; those have a step of their own
DONE = {event: area for area, (event, _, _) in logic.DUNGEONS.items()
        if area not in ("BottomOfTheWell", "IceCavern", "GerudoTrainingGround", "InsideGanonCastle")}
MILESTONES = {*DONE, "adult", "StonesAtMoat"}
# logic.A_ZR lets adult Link in for free, but the rocks at the river's entrance are there for him too (game files,
# December 26, 2026). Saying how to pass them moves no items.
STRICTER = {"A_ZR": "adult & (BombBag | Hammer | Dive | IronBoots)"}
LAST_RESORT = "Unexplained"  # the seed's own rule, where the stricter one can't be met
# What each kind of token adds to a route. Routes that take the fewest items a seed could do without come first, then
# those with the fewest milestones, items and steps. Bombs clear rocks for both Links, so they win a tie.
EVENT, MILESTONE, NEEDED, BOMBS, SPARE, UNEXPLAINED = 0.001, 0.5, 0.01, 0.009, 1, 50
KEY = re.compile(r"^([A-Za-z]+?)(Boss)?Key(\d*)$")
OPEN_HOLES = {"ZoraRiver:98768", "KakarikoVillage:19102"}  # logic_data.json only lists holes that take something
# The tokens of a spot's own rule that are used right there, and the item each one stands for.
TOOLS = {"BombBag": "BombBag", "Hammer": "Hammer", "SilverGauntlets": "SilverGauntlets", "GoronBracelet": "GoronBracelet",
         "GoldGauntlets": "GoldGauntlets", "Hookshot": "HookshotItem", "Longshot": "Longshot", "Boomerang": "Boomerang",
         "Slingshot": "Slingshot", "Bow": "Bow", "HoverBoots": "HoverBoots", "IronBoots": "IronBoots",
         "LensUse": "Lens", "DinsMagic": "DinsFire", "Bottle": "BottleItem", "Dive": "SilverScale", "GoldScale": "GoldScale",
         "KokiriSword": "KokiriSword"}
TUNES = {"Lullaby": "ZeldasLullaby", "Saria": "SariasSong", "Storms": "SongOfStorms", "Sun": "SunsSong",
         "Time": "SongOfTime"}
SCARECROW_SPOTS = {"HyruleField:36203", "HyruleField:92415", "ZoraFountain:40138"}
NESTED = {"DCUpper", "DCEyes", "GanonBridge", "GanonTower"}  # their own rules say which Link goes
CHILD_ONLY = {"DekuTreeAccess", "DCChild", "SpiritChild", "TalonHome"}
ADULT_ONLY = {"adult", "DCAdult", "SpiritAdult", "Epona"}


def catalog():
    """The English phrases for gametext.catalog, with notes for translators."""
    step = "Item Help's 'More help.': one step on the way to an item. "
    link = "'child Link' and 'adult Link' as the game tells them apart. "
    return {
        MORE: "An answer to Item Help's 'Do you want to take it now?': explains how to get there. Keep it short.",
        NEED: "Item Help's 'More help.': {0} is a list of item names.",
        NEED_NONE: "Item Help's 'More help.', instead of that list.",
        UP_TO: "In that list: {0} is the name of a dungeon's small key, {1} the most of them you could need.",
        CHILD: step + link, ADULT: step + link,
        GROW_UP: step + "{0} is a song's name, {1} the Temple of Time.",
        STONES: step + "{0} is Hyrule Castle.",
        BEAT: step + "{0} is a dungeon's name.",
        LEARN: step + "{0} is a song's name, {1} an area's name.",
        WARP: step + "{0} is a song's name, {1} an area's name.",
        PLAY: step + "{0} is a song's name.",
        THERE: step + "{0} is a list of item names, the ones used where the item is and not on the way.",
        ROCKS: step + "{0} is an area's name, {1} an item's name.",
        FLOWER: step + "{0} is Dodongo's Cavern, {1} the Goron's Bracelet.",
        ROCKS_TOP: step + "{0} is Death Mountain Trail, {1} an item's name.",
        POND: step + "{0} is the Lost Woods, {1} Zora's River, {2} Kokiri Forest. The directions are turns in the woods.",
        WATERFALL: step + "{0} is a song's name, {1} Zora's River.",
        GUARD: step + "{0} is Zelda's Letter, {1} Kakariko Village.",
        TALON: step + "{0} is the Weird Egg, {1} Hyrule Castle.",
        MIDO_SONG: step + "{0} is a song's name, {1} the Lost Woods.",
        MIDO_GEAR: step + "{0} and {1} are the Kokiri Sword and the Deku Shield, {2} Kokiri Forest.",
        DARUNIA: step + "{0} is a song's name, {1} Goron City.",
        ROLLING: step + "{0} is Goron City, {1} the Goron Tunic.",
        STATUE: step + "{0} is Goron City, {1} Death Mountain Crater.",
        CROSS: step + "{0} is an area's name, {1} an item's name (a broken bridge or quicksand is in the way).",
        KING_ZORA: step + "{0} is Ruto's Letter, {1} Zora's Domain.",
        LETTER: step + "{0} is Ruto's Letter, {1} Lake Hylia.",
        RED_ICE: step + "{0} is the Bottle.",
        FROZEN_KING: step + "{0} is Zora's Domain, {1} the Ice Cavern, {2} the Zora Tunic.",
        RACE: step + "{0} is Lon Lon Ranch.",
        JUMP: step + "{0} is Gerudo Valley.",
        GHOST: step + "{0} is the Lens of Truth, {1} the Haunted Wasteland.",
        TORCHES: step + "{0} is Dodongo's Cavern.",
        EYES: step + "{0} is Dodongo's Cavern. The eyes are switches you shoot.",
        FISH: step + "{0} is the Bottle, {1} Zora's Fountain.",
        TREE: step + "{0} is the Hookshot, {1} the Forest Temple.",
        SINK: step + "{0} is the Water Temple, {1} Lake Hylia, {2} the Iron Boots.",
        ALL_TORCHES: step + "{0} is the Shadow Temple, {1} Din's Fire or the Fire Arrows.",
        WELL: step + link + "{0} is a song's name, {1} Kakariko Village.",
        HOLE: step, HOLE_USE: step + "{0} is an item's name.", HOLE_PLAY: step + "{0} is a song's name.",
        BEAN: step + link + "{0} is Zora's River, {1} the area with the soft soil.",
        SCARECROW: step + "The Scarecrow's Song. {0} is the Longshot.",
        OWL: step + link + "{0} is Death Mountain Trail, {1} Kakariko Village. The owl is Kaepora Gaebora.",
        BUGS: step + "{0} is the Bottle.",
    }


def _place(area):
    return "place", area


def _item(token):
    return "item", ITEMS[token]


def _parse(text):
    """A logic rule as nested ("and"/"or", parts) with token strings at the ends."""
    tokens = logic.Rule.TOKEN.findall(text)
    pos = 0

    def group(kind, sign, inner):
        nonlocal pos
        parts = [inner()]
        while pos < len(tokens) and tokens[pos] == sign:
            pos += 1
            parts.append(inner())
        return parts[0] if len(parts) == 1 else (kind, parts)

    def atom():
        nonlocal pos
        pos += 1
        if tokens[pos - 1] != "(":
            return tokens[pos - 1]
        out = either()
        pos += 1
        return out

    def both():
        return group("and", "&", atom)

    def either():
        return group("or", "|", both)

    return either()


def _is_place(token):
    """Whether a token stands for getting somewhere. Those come last: songs and letters are fetched on the way."""
    return token.startswith(("C_", "A_", "DC", "Spirit", "GanonBridge"))


def _cheapest(rule, routes, price, have=frozenset()):
    """The cheapest way to meet a rule next to what the route has already: (every token it takes, the rule's own), or
    None."""
    if isinstance(rule, str):
        if rule == "true":
            return frozenset(), ()
        return (routes[rule], (rule,)) if rule in routes else None
    if rule[0] == "or":
        found = [f for f in (_cheapest(part, routes, price, have) for part in rule[1]) if f]
        return min(found, key=lambda f: price(have | f[0]), default=None)
    route, own = frozenset(), {}
    for part in sorted(rule[1], key=lambda part: 0 if isinstance(part, str) else 1 if part[0] == "and" else 2):
        found = _cheapest(part, routes, price, have | route)
        if not found:
            return None
        route |= found[0]
        own[id(part)] = found[1]
    return route, tuple(dict.fromkeys(t for part in rule[1] for t in own[id(part)]))


class Guide:
    """Explains the spots of one seed. The logic must still be configured for it, as randomizer.generate leaves it."""

    def __init__(self, result, required=None):
        self.result = result
        self.needed = {logic.PROGRESSION[l.item] for l in required or [] if l.item in logic.PROGRESSION}
        self.rules = {name: _parse(text) for name, text in logic.EVENTS.items()}
        for name, text in STRICTER.items():
            self.rules[name] = ("or", [_parse(text), ("and", [LAST_RESORT, self.rules[name]])])
        self.when = {id(l): n for n, sphere in enumerate(result.spheres) for l in sphere}
        self.teachers = self._teachers()
        self._found = {}

    def _teachers(self):
        """Where each song is learned, with the teachers' songs swapped or not."""
        out = {event: area for event, (_, area) in SONGS.items()}
        by_song = {spot["song"]: spot["event"] for spot in songs.SPOTS.values()}
        for spot, song in (self.result.songs or {}).items():
            if spot in songs.SPOTS and song in by_song:
                out[by_song[song]] = SONGS[songs.SPOTS[spot]["event"]][1]
        return out

    def _routes(self, sphere):
        """(every token each token takes, what each event is met by, the price of a route) with the items of the
        spheres before this one."""
        if sphere not in self._found:
            weights = {token: 0 for token in self.result.settings.start_state()}
            for found in self.result.spheres[:sphere]:
                for l in found:
                    token = logic.PROGRESSION[l.item]
                    # One of a progressive chain is as good as another, so each of them counts as needed.
                    weights.setdefault(token, BOMBS if token == "BombBag" or token.startswith("ProgBombs") else
                                       NEEDED if token in self.needed or token.startswith("Prog") else SPARE)
            routes = {token: frozenset([token]) for token in weights}
            routes[LAST_RESORT] = frozenset([LAST_RESORT])
            weights[LAST_RESORT] = UNEXPLAINED
            open_events = [name for name in self.rules if name not in routes]
            for name in open_events:
                weights[name] = MILESTONE if name in MILESTONES else EVENT

            def price(route):
                return sum(weights[t] for t in route)

            ways, prices, changed = {}, {}, True
            while changed:
                changed = False
                for name in open_events:
                    found = _cheapest(self.rules[name], routes, price)
                    if not found or name in MILESTONES and name in ways:
                        continue
                    route = frozenset([name]) if name in MILESTONES else found[0] | {name}
                    if price(route) < prices.get(name, float("inf")) - 1e-9:
                        routes[name], ways[name], prices[name], changed = route, found[1], price(route), True
            self._found[sphere] = routes, ways, price
        return self._found[sphere]

    def steps(self, l):
        """[(template, args)] for a location, or None when its rule can't be met. An arg is ("place", area),
        ("item", actor) or ("list", [args])."""
        sphere = self.when.get(id(l))
        if sphere is None:
            return None
        routes, ways, price = self._routes(sphere)
        found = _cheapest(_parse(l.rule.text), routes, price)
        if found is None:
            return None
        top = found[1]
        need, told, seen = [], [], set()

        def tell(template, *args):
            if not any(t == template and (a == args or t == ROCKS and a[0] == args[0]) for t, a in told):
                told.append((template, args))

        def visit(token):
            if token in seen:
                return
            seen.add(token)
            way = ways.get(token, ())
            if (token in ITEMS or KEY.match(token)) and not (token in ways and token in FROM_STORY):
                need.append(token)
                return
            if token == "Hookshot" and way == ("adult",):  # seeds from before it was shuffled: Dampé's first race
                need.append("HookshotItem")
            if token not in MILESTONES:
                for t in sorted(way, key=_is_place):
                    visit(t)
            self._event(token, way, tell)

        for t in sorted(top, key=_is_place):
            visit(t)
        self._spot(l, top, seen, need, tell)
        age = self._age(top, ways)
        out = [self._need(need)] if need or not any(t in (BEAT, GROW_UP, STONES) for t, _ in told) else []
        beans = any(t == BEAN for t, _ in told)
        if len(age) == 1 and not beans:
            out.append((ADULT if "adult" in age else CHILD, ()))
        return out + told

    def _need(self, tokens):
        """The list of items. A dungeon's small keys, which the rules name one by one, are one entry with a count."""
        small = [KEY.match(t).group(1) for t in tokens if t not in ITEMS and not KEY.match(t).group(2)]
        listed = []
        for t in tokens:
            if t in ITEMS:
                listed.append(("item", ITEMS[t]))
                continue
            area, boss, _ = KEY.match(t).groups()
            listed.append(("item", keys.boss(area)) if boss else ("keys", area, small.count(area)))
        return (NEED, (("list", tuple(dict.fromkeys(listed))),)) if listed else (NEED_NONE, ())

    def _age(self, tokens, ways):
        out = set()
        for t in tokens:
            if t.startswith("C_") or t in CHILD_ONLY:
                out.add("child")
            elif t.startswith("A_") or t in ADULT_ONLY:
                out.add("adult")
            elif t in NESTED:
                out |= self._age(ways.get(t, ()), ways)
        return out

    def _event(self, name, way, tell):
        """The step an event is, given the tokens that meet it."""
        has = set(way).__contains__

        def first(*tokens):
            return next((_item(t) for t in tokens if has(t)), None)

        song = _item("ZeldasLullaby")
        if name in DONE:
            tell(BEAT, _place(DONE[name]))
        elif name == "adult":
            if not has("OpenDoorOfTime"):
                tell(GROW_UP, _item("SongOfTime"), _place("TimeTemple"))
        elif name == "StonesAtMoat":
            tell(STONES, _place("HyruleCastle"))
        elif name in SONGS:
            tell(LEARN, _item(name), _place(self.teachers[name]))
        elif name == "GateOpen" and has("ZeldasLetter"):
            tell(GUARD, _item("ZeldasLetter"), _place("KakarikoVillage"))
        elif name == "TalonHome" and has("WeirdEgg"):
            tell(TALON, _item("WeirdEgg"), _place("HyruleCastle"))
        elif name == "A_SFM":
            if has("Minuet"):
                tell(WARP, _item("MinuetOfForest"), _place("SacredForestMeadow"))
            else:
                tell(MIDO_SONG, _item("SariasSong"), _place("LostWood"))
        elif name in ("C_DMTSummit", "A_DMTSummit"):
            tell(ROCKS_TOP, _place("DeathMountainTrail"), first("BombBag", "Hammer"))
        elif name in ("C_GCDarunia", "A_GCDarunia", "GoronTunicNpc"):
            if has("Lullaby"):
                tell(DARUNIA, song, _place("GoronCity"))
            else:
                tell(ROLLING, _place("GoronCity"), _item("GoronTunic"))
        elif name in ("C_DMCLower", "A_DMCLower", "A_DMCCentral") and has("Bolero"):
            tell(WARP, _item("BoleroOfFire"), _place("DeathMountainCrater"))
        elif name in ("C_DMCLower", "A_DMCLower"):
            tell(STATUE, _place("GoronCity"), _place("DeathMountainCrater"))
        elif name == "A_DMCCentral" and (has("Hookshot") or has("HoverBoots")):
            tell(CROSS, _place("DeathMountainCrater"), first("HoverBoots") or _item("HookshotItem"))
        elif name in ("C_ZR", "A_ZR"):
            if has("Dive") or has("IronBoots"):
                tell(POND, _place("LostWood"), _place("ZoraRiver"), _place("KokiriForest"))
            elif first("BombBag", "Hammer"):
                tell(ROCKS, _place("ZoraRiver"), first("BombBag", "Hammer"))
        elif name in ("C_ZD", "A_ZD"):
            tell(WATERFALL, song, _place("ZoraRiver"))
        elif name == "RutosLetter":
            tell(LETTER, _item("RutosLetter"), _place("LakeHylia"))
        elif (name == "KingZoraMoved" or name == "Bottle") and has("RutosLetter"):
            tell(KING_ZORA, _item("RutosLetter"), _place("ZoraDomain"))
        elif name == "ZoraTunicNpc":
            tell(FROZEN_KING, _place("ZoraDomain"), _place("IceCavern"), _item("ZoraTunic"))
        elif name == "Epona":
            tell(RACE, _place("LonLonRanch"))
        elif name == "A_GF":
            if has("Epona"):
                tell(JUMP, _place("GerudoValley"))
            else:
                tell(CROSS, _place("GerudoValley"), _item("Longshot"))
        elif name == "A_Wasteland":
            tell(CROSS, _place("HountedWasteland"), first("HoverBoots", "Longshot"))
        elif name in ("C_Colossus", "A_Colossus"):
            if has("Requiem"):
                tell(WARP, _item("RequiemOfSpirit"), _place("DesertColossus"))
            else:
                tell(GHOST, _item("Lens"), _place("HountedWasteland"))
        elif name == "DekuTreeAccess" and has("KokiriSword"):
            tell(MIDO_GEAR, _item("KokiriSword"), _item("DekuShield"), _place("KokiriForest"))
        elif name in ("DCChild", "DCAdult"):
            blast = first("BombBag", "Hammer")
            tell(ROCKS if blast else FLOWER, _place("DodongoCavern"), blast or _item("GoronBracelet"))
        elif name == "DCUpper":
            tell(TORCHES, _place("DodongoCavern"))
        elif name == "DCEyes":
            tell(EYES, _place("DodongoCavern"))

    def _spot(self, l, top, seen, need, tell):
        """The steps of the last stretch: into the dungeon, down the hole, up the ledge."""
        area, key = l.data["area"], logic.check_key(l.data) if l.data.get("hash") else None
        has = set(top).__contains__
        bottle = _item("BottleItem")
        if area == "InsideJabuJabuBelly":
            tell(FISH, bottle, _place("ZoraFountain"))
        elif area == "ForestTemple" and has("Hookshot"):
            tell(TREE, _item("HookshotItem"), _place(area))
        elif area == "WaterTemple":
            tell(SINK, _place(area), _place("LakeHylia"), _item("IronBoots"))
        elif area == "ShadowTemple":
            tell(WARP, _item("NocturneOfShadow"), _place("Graveyard"))
            tell(ALL_TORCHES, _place(area), _item("DinsFire" if "DinsFire" in seen else "FireArrows"))
        elif area == "BottomOfTheWell":
            tell(WELL, _item("SongOfStorms"), _place("KakarikoVillage"))
        elif area == "IceCavern" and has("Bottle"):
            tell(RED_ICE, bottle)
        if area in logic.DUNGEONS:
            return
        hole = logic.GROTTO_MEMBERS.get(l.data.get("hash"))
        cover = logic.GROTTO_TABLE[hole]["cover"] if hole is not None else "open" if key in OPEN_HOLES else None
        if cover == "open":
            tell(HOLE)
        elif cover == "storms":
            tell(HOLE_PLAY, _item("SongOfStorms"))
        elif cover:
            tool = next((t for t in ("BombBag", "Hammer", "SilverGauntlets") if has(t)), None)
            if tool:
                tell(HOLE_USE, _item(tool))
        tools = [TOOLS[t] for t in top if t in TOOLS]
        if cover and cover not in ("open", "storms"):
            tools = [t for t in tools if t not in ("BombBag", "Hammer", "SilverGauntlets")]
        if has("Bolero"):
            tell(WARP, _item("BoleroOfFire"), _place("DeathMountainCrater"))
        if key in SCARECROW_SPOTS:
            tell(SCARECROW, _item("Longshot"))
            tools = [t for t in tools if t != "Longshot"]
        elif key == "KakarikoVillage:80222":
            tell(OWL, _place("DeathMountainTrail"), _place(area))
        elif has("C_ZR") and area != "ZoraRiver":
            tell(BEAN, _place("ZoraRiver"), _place(area))
        if l.data["kind"] == "skulltula" and logic.SKULLTULA_KINDS.get(l.data.get("hash")) == "bean":
            tell(BUGS, bottle)
            tools = [t for t in tools if t != "BottleItem"]
        tunes = [t for t in top if t in TUNES and not (t == "Storms" and cover == "storms")]
        for t in tunes if len(tunes) <= 2 else ():  # the frogs want six; they're on the list
            tell(PLAY, _item(TUNES[t]))
        if tools and {ITEMS[t] for t in need if t in ITEMS} > {ITEMS[t] for t in tools}:
            tell(THERE, ("list", tuple(dict.fromkeys(_item(t) for t in tools))))


NO_THE = ("Zelda's", "Ruto's", "Saria's", "Epona's", "Din's")


def _word(arg, tr, listed=False):
    """An argument in one language. In English sentences names get their article."""
    english = tr is None or tr.english
    kind, value = arg[0], arg[1]
    if kind == "list":
        words = [_word(a, tr, True) for a in value]
        return ", ".join(words) if english else tr.join(words)
    if kind == "place":
        return tr.place(value) if not english else "the Temple of Time" if value == "TimeTemple" else hints._area(value)
    if kind == "keys":
        item = keys.small(value, 1)
        name = keys.name(item) if english else tr.item(item)
        return name if arg[2] == 1 else UP_TO.format(name, arg[2]) if english else tr(UP_TO, name, arg[2])
    if not english:
        return tr.item(value)
    name = "Zelda's Lullaby" if value == LULLABY else keys.name(value) if keys.is_key(value) else places.item_name(value)
    return name if listed or name.startswith(NO_THE) else f"the {name}"


def split(text):
    """A wrapped text as pages of LINES lines."""
    lines = text.split("\n")
    return ["\n".join(lines[i:i + LINES]) for i in range(0, len(lines), LINES)]


def pages(steps, tr=None, most=MOST_PAGES - 1):
    """The message's pages: the items and which Link goes, then a page for each step. When there are more than most, the
    steps furthest from the spot are left out."""
    english = tr is None or tr.english

    def text(template, args):
        words = [_word(a, tr) for a in args]
        if not english:
            return tr.wrap(tr(template, *words))
        words = template.format(*words)
        return hints._wrap(words[0].upper() + words[1:])

    start = [text(*step) for step in steps if step[0] in START]
    both = "\n".join(start)
    start = split(both) if both.count("\n") < LINES else sum(map(split, start), [])
    way = [split(text(*step)) for step in steps if step[0] not in START]
    while way and len(start) + sum(map(len, way)) > most:
        way.pop(0)
    return [page for page in start if page] + sum(way, [])


class Paged:
    """A message of several pages, for randomizer.edit_text, which calls it with the text file it goes in."""

    def __init__(self, pages):
        self.pages = pages

    def __call__(self, m, tr=None):
        if m.utf8:
            tag = bytes([PAGE_BREAK[0]]) + struct.pack(m.e + "3H", *PAGE_BREAK[1:])
        else:
            tag = struct.pack(m.e + "4H", *PAGE_BREAK)
        return tag.join(page.encode(m.encoding) for page in self.pages) + m.encode("")
