"""Item Help: a System menu button, under Unstuck, for a player who's stuck.

It warns that it shows spoilers, then offers two ways in. "The next item I need" names the next item on the way to
beating the seed that the player doesn't have yet and where it is, in the order of the seed's playthrough, keeping only
what the seed needs (its Way of the Hero) when the logic is on. "Pick an item" opens a menu of every item the logic
uses, sorted into Items, Gear and Songs, two to a page (a question offers at most four answers: "Next page", two
items, "Go back"). Picking one says where each copy of it was placed. Either way, the player can then take it right
there, unless they already have it, or ask for "More help": what it takes to get there and how (see howto). After a
gift it asks them to report what kept them from getting it. Keys, and items only a shop or a chest can hand out, are
left out.

The button runs a copy of the game's own path from the pause menu to an event (MenuToEvent, which plays Navi's hint
when you equip the Hylian Shield), asking for the Rando_Help event, whose flowchart is Rando_Help.bfevfl. The spot the
item came from still gives it, so a progressive item taken here makes that spot give the next one."""
import collections
import copy
import io
import uuid

import byml
import evfl
import mmh3
from evfl.container import Container
from evfl.event import Event, SubFlowEvent, SwitchEvent
from evfl.util import make_index, make_rindex

import hints
import howto
import keys
import logic
import places
import progressive
import songs
import unstuck
from ainb import AINB

PANE = "Pa_Btn_01"
PANE_HASH = 0x5153153BD39FE451  # what every layout of the game that has a Pa_Btn_01 gives it
LABEL = f"Pa_System_00-{PANE}-T_Btn_00"
TEXT = "Item Help"
CONDITION = f"Pa_System_00/{PANE}"

TEMPLATE_MODULE = "Sequence/MenuToEvent.module.ainb"
MODULE = "Sequence/RandoHelp.module.ainb"
MODULE_NODE = "RandoHelp.module"
EVENT = "Rando_Help"
TEMPLATE_EVENT = "NaviHint_Shield_Hylian"
FLOW_NAME = "Rando_Help"
FLOW = f"Event/EventFlow/{FLOW_NAME}.bfevfl.zs"
RESIDENT = "Event/ResidentEventList/Default.engine__event__ResidentEventList.bgyml"
CHOICE_FLOW = "Event/EventFlow/SubEvent_AllBossBattle.bfevfl.zs"
# The skip button (X, as for cutscenes) closes Item Help from any message; holding B does nothing (tested in game,
# 2026-12-21). The Great Fairy scenes show how a flowchart allows a skip: EventTriggerSkipAcceptStart opens the window,
# a skip runs the flow on until an EventTriggerSkipEnd, and EventQueryIsEventSkipedMostRecent is 0 once the player has
# skipped, so each talk is followed by that query.
SKIP_FLOW = "Event/EventFlow/Dm_FairyFountain_Courage.bfevfl.zs"
SKIP_START = {"SpecialEventActionType": 3}
SKIP_END = {"SpecialEventActionType": 4, "FadeInType": 0}
NAVI_FLAG = "UI_IsNeedCheckPlayNaviHintShieldHylian"

# A talk names its answers by number; their text lives in the message's own file under four-digit labels ("0001").
# B picks a question's last answer (ChoiceCancelNo 0, as in the game's shops: "I'll buy! / Never mind."), so the last
# answer is always the one that backs out: "Never mind.", "Go back" or "Not now.". The cursor starts on the first
# (ChoiceDefaultNo 0, the only value the game uses); Item Help asks for the last one where a stray press would spoil
# or give something, which does no harm if the game reads ChoiceDefaultNo some other way. A page's first answer turns
# the page, so pressing A again and again only leafs through the pages.
NEVER, NEXT, NOT_NOW, TAKE_IT, PICK, NEXT_PAGE, GO_BACK, MORE = 1, 2, 3, 4, 5, 9, 10, 14
KINDS = {"items": 6, "gear": 7, "songs": 8}
CHOICES = {NEVER: "Never mind.", NEXT: "The next item I need.", NOT_NOW: "Not now.", TAKE_IT: "Take it.",
           PICK: "Pick an item.", KINDS["items"]: "Items", KINDS["gear"]: "Gear", KINDS["songs"]: "Songs",
           NEXT_PAGE: "Next page", GO_BACK: "Go back", MORE: howto.MORE}
FIRST_ENTRY = 100  # the menu's n-th item is answer 100 + n, its name in label "0100" + n
PER_PAGE = 2  # with "Next page" first and "Go back" last
ONE_PAGE = 3  # a kind with this many items or fewer gets one page, without "Next page"
SPOTS_PER_TALK = 6  # of an item with more copies than any seed has had yet
ASK = "Rando_Help_Ask"
KIND = "Rando_Help_Kind"
PAGE = "Rando_Help_Page{0}_{1}"
# A message about an item ends in a page of its own with "Do you want to take it now?" and the answers, as the game's
# own longer questions do. One talk for it all keeps the flowchart small: every talk costs over a kilobyte.
WHERE = "Rando_Help_Where{0}_{1}"
WHERE_HAVE = "Rando_Help_WhereHave{0}"  # the same with "You already have this item." and no question
WHERE_HOW = "Rando_Help_WhereHow{0}_{1}"  # "More help." for one copy of the item
REPORT = "Rando_Help_Report"
NONE = "Rando_Help_None"
ITEM = "Rando_Help_Item{0}"
ITEM_HOW = "Rando_Help_ItemHow{0}"  # its "More help."
ASK_TEXT = ("Item Help tells you where items are, so it's a spoiler. It can also give you an item. What do you want "
            "to see?")
KIND_TEXT = "Which kind of item?"
PAGE_TEXT = "Which one? ({0}/{1})"
PAGE_TEXT_ONE = "Which one?"
WHERE_TEXT = "You can find {0} in {1}, {2}."
WHERE_TEXT_PLAIN = "You can find {0} in {1}."
MORE_TEXT = "There's another one in {0}, {1}."
MORE_TEXT_PLAIN = "There's another one in {0}."
HAVE_TEXT = "You already have this item."
HAVE_ALL_TEXT = "You already have all of these."
ITEM_TEXT = "The next item you need is {0}. It can be found in {1}, {2}."
ITEM_TEXT_PLAIN = "The next item you need is {0}. It can be found in {1}."
TAKE_TEXT = "Do you want to take it now?"
REPORT_TEXT = ("If you got stuck because something didn't work, please report it on ootrando.com. "
               "Your seed is {0}.")
NONE_TEXT = ("You already have every item you need. If you're still stuck, please report it on ootrando.com. "
             "Your seed is {0}.")

# The menu's order: roughly the game's own item screens. Anything else goes last, in playthrough order.
ORDER = [
    "Bombs", "Item_BombBag_Small", "Bow", "Item_Range_Bow", "Item_Arrow_Fire", "Item_DinFire", "Slingshot",
    "Item_Range_SlingShot", "Ocarina", "Item_Ocarina_Fairy", "Item_Ocarina_Time", "Hookshot", "Item_Hookshot",
    "Item_Longshot", "Item_Arrow_Ice", "Item_FaroreWind", "Item_Boomerang", "Item_GlassTruth", "Item_Hammer",
    "Item_Arrow_Light", "Item_NayruLove", "Item_Bottle", "Item_Bottle_Milk", "Item_Bottle_Letter", "Item_WeirdEgg",
    "Item_AlarmCucco", "Item_ZeldaLetter",
    "Item_Sword_Kokiri", "Item_Sword_Biggoron", "Item_Shield_Mirror", "Item_HeavyBoot", "Item_HoverBoot", "Strength",
    "Item_Gauntlet_Goron", "Item_Gauntlet_Silver", "Item_Gauntlet_Gold", "Scale", "Item_Scale_Silver",
    "Item_Scale_Gold", "Wallet", "Item_FairyBless_MP", "Item_FairyBless_MPDouble", "Item_Token_Gerudo",
    "Item_AgonyStone",
    "Item_Melody_EponaSong", "Item_Melody_SariaSong", "Item_Melody_SunSong", songs.TIME_SONG, "Item_Melody_StormSong",
    "Item_Melody_ForestMinuet", "Item_Melody_FireBolero", "Item_Melody_WaterSerenade", "Item_Melody_SpiritRequiem",
    "Item_Melody_ShadowNocturne", "Item_Melody_LightPrelude",
]
GEAR = ("Strength", "Scale", "Wallet", "Item_Sword_", "Item_Shield_", "Item_Gauntlet_", "Item_Scale_", "Item_Wallet_",
        "Item_FairyBless_", "Item_Armor_", "Item_HeavyBoot", "Item_HoverBoot", "Item_Token_Gerudo", "Item_AgonyStone")


def catalog():
    """The English phrases for gametext.catalog, with notes for translators."""
    out = {TEXT: "A button in the System menu, under Unstuck, that tells you where items are and can give them to "
                 "you. One or two short words."}
    for text in CHOICES.values():
        out[text] = "An answer to a question from the Item Help button. Keep it short."
    out["Items"] = "Item Help's menu: the kind of item, like the game's Items screen. One short word."
    out["Gear"] = "Item Help's menu: swords, shields, boots, upgrades and the like. One short word."
    out["Songs"] = "Item Help's menu: the ocarina songs. One short word."
    out["Next page"] = "Item Help's menu: shows the next two items. Keep it short."
    out["Go back"] = "Item Help's menu: back to the question before. Keep it short."
    out[ASK_TEXT] = ("Item Help's first question. It shows the answers 'The next item I need.', 'Pick an item.' and "
                     "'Never mind.'")
    out[KIND_TEXT] = "Item Help's menu. It shows the answers 'Items', 'Gear', 'Songs' and 'Go back'."
    out[PAGE_TEXT] = ("Item Help's menu, above a page of item names. {0} is the page's number, {1} how many pages "
                      "there are.")
    out[PAGE_TEXT_ONE] = "Item Help's menu, above a list of item names."
    out[WHERE_TEXT] = ("Item Help's menu: where an item was placed. {0} is the item's name, {1} an area's name, {2} a "
                       "list of details such as 'in a chest, near the Kokiri Shop, as child'.")
    out[WHERE_TEXT_PLAIN] = "Item Help's menu: where an item was placed. {0} is the item's name, {1} an area's name."
    out[MORE_TEXT] = ("Item Help's menu, after the sentence above, when the seed has more than one of that item: "
                      "where the next one is. {0} is an area's name, {1} a list of details.")
    out[MORE_TEXT_PLAIN] = ("Item Help's menu, after the sentence above, when the seed has more than one of that item: "
                            "where the next one is. {0} is an area's name.")
    out[HAVE_TEXT] = "Item Help's menu, instead of offering the item, when you have it already."
    out[HAVE_ALL_TEXT] = ("Item Help's menu, for an item that gets better each time you get it (like the Progressive "
                          "Hookshot), when you have every one already.")
    out[ITEM_TEXT] = ("Item Help's answer. {0} is an item's name, {1} an area's name, {2} a list of details such as "
                      "'in a chest, near the Kokiri Shop, as child'.")
    out[ITEM_TEXT_PLAIN] = "Item Help's answer. {0} is an item's name, {1} an area's name."
    out[TAKE_TEXT] = ("Item Help asks whether to give you that item. It shows the answers 'Take it.', 'More help.' and "
                      "'Not now.'")
    out.update(howto.catalog())
    out[REPORT_TEXT] = "Shown after Item Help gives you an item. {0} is the seed's number."
    out[NONE_TEXT] = "Shown when you already have every item Item Help could name. {0} is the seed's number."
    return out


def _owned_flags():
    """Logic token to the game data flag that turns on once you have the item, as the tracker and Save Fixer read them."""
    import tracker_pack as T
    out = {}
    for _, stages in T.PROGRESSIVE:
        for stage in stages:
            for token in stage[1]:
                out.setdefault(token, f"IsGet.{stage[0]}")
    for _, item, token in T.TOGGLES:
        out.setdefault(token, f"IsGet.{item}")
    for spot in [*songs.SPOTS.values(), songs.TIME_SPOT]:
        out.setdefault(spot["event"], f"IsGet.{spot['song']}")
    out.setdefault("BottleItem", "IsGet.Item_Bottle")
    return out


def steps(result, required, known_bools):
    """The items Item Help can name, in playthrough order: (location, owned check, gift) for each, where the check is
    ("flag", name) or ("tier", progressive tier) and the gift is ("item", actor) or ("chain", progressive chain)."""
    flags = _owned_flags()
    wanted = {id(l) for l in required} if required else None
    seen_tiers = {}
    out = []
    for sphere in result.spheres:
        for l in sphere:
            if wanted is not None and id(l) not in wanted:
                continue
            item = str(l.item)
            if keys.is_key(item):
                continue
            chain = progressive.chain_of(item)
            if chain:
                n = seen_tiers[chain] = seen_tiers.get(chain, 0) + 1
                tiers = progressive.CHAINS[chain]
                if n <= len(tiers):
                    out.append((l, ("tier", tiers[n - 1]), ("chain", chain)))
                continue
            if not item.startswith("Item_"):
                continue  # Shop_ and TBox_ items only come out of a shop or a chest
            flag = flags.get(logic.PROGRESSION.get(item))
            if flag is None and mmh3.hash(f"IsGet.{item}", signed=False) in known_bools:
                flag = f"IsGet.{item}"
            if flag:
                out.append((l, ("flag", flag), ("item", item)))
    return out


def kind_of(key):
    if key.startswith("Item_Melody_"):
        return "songs"
    return "gear" if key.startswith(GEAR) else "items"


class Entry:
    """One item of the menu: an item, or a progressive line. spots are where its copies are, check what says the
    player has them all (None: always offered), gift what Take it gives."""

    def __init__(self, key, gift):
        self.key, self.gift, self.kind = key, gift, kind_of(key)
        self.spots, self.checks, self.check = [], [], None


def menu(all_steps):
    """The menu's items, from every step Item Help could name, in the menu's order."""
    by_key = {}
    for l, check, gift in all_steps:
        if gift[1] not in by_key:
            by_key[gift[1]] = Entry(gift[1], gift)
        by_key[gift[1]].spots.append(l)
        by_key[gift[1]].checks.append(check)
    shared = collections.Counter(e.checks[0][1] for e in by_key.values() if e.checks[0][0] == "flag")
    for e in by_key.values():
        if e.gift[0] == "chain":
            tiers = progressive.CHAINS[e.key]
            e.check = ("tier", tiers[min(len(e.spots), len(tiers)) - 1])
        elif len(e.spots) == 1 and shared[e.checks[0][1]] == 1:
            e.check = e.checks[0]
        # Several copies, or a flag another item turns on too (any bottle sets IsGet.Item_Bottle): always offered.
    seen = {key: n for n, key in enumerate(by_key)}
    rank = {key: n for n, key in enumerate(ORDER)}
    kinds = list(KINDS)
    return sorted(by_key.values(), key=lambda e: (kinds.index(e.kind), rank.get(e.key, len(ORDER) + seen[e.key])))


def pages(entries):
    """(kind, pages) for each kind the menu has, where a page is a list of (index, entry) pairs: PER_PAGE of them, or
    the whole kind when it has ONE_PAGE or fewer."""
    out = []
    for kind in KINDS:
        items = [(n, e) for n, e in enumerate(entries) if e.kind == kind]
        if items:
            size = len(items) if len(items) <= ONE_PAGE else PER_PAGE
            out.append((kind, [items[i:i + size] for i in range(0, len(items), size)]))
    return out


class Plan:
    """What Item Help offers in one seed: steps for "The next item I need", entries for the menu. guide (a howto.Guide)
    explains the way to each spot for "More help."; without one (No Logic seeds have no known way), that answer is left
    out."""

    def __init__(self, result, required, known_bools, guide=None):
        every = steps(result, None, known_bools)
        self.steps = steps(result, required, known_bools) if required else every
        self.entries = menu(every)
        self._ways = {id(l): guide.steps(l) for l, _, _ in every} if guide else {}

    def way(self, l):
        """How to get to a spot, as howto.pages takes it, or None."""
        return self._ways.get(id(l))


def _talks(entry):
    """A menu item's copies, split over as many talks as it takes to name them all."""
    return [entry.spots[i:i + SPOTS_PER_TALK] for i in range(0, len(entry.spots), SPOTS_PER_TALK)]


def _item_text(l, tr):
    if tr is None or tr.english:
        return hints._wrap(f"The next item you need is {hints._item(l)}. It can be found {hints._spot(l)}.")
    area, room, details = l.parts
    where = ([tr("room {0}", room)] if room is not None else []) + [tr(d) for d in details]
    item = hints._local_item(l, tr)
    if where:
        return tr.wrap(tr(ITEM_TEXT, item, tr.place(area), tr.join(where)))
    return tr.wrap(tr(ITEM_TEXT_PLAIN, item, tr.place(area)))


def _where(l, tr, first):
    """Where one copy of a menu item is: "You can find..." for the first, "There's another one..." after it."""
    if tr is None or tr.english:
        if first:
            return hints._wrap(f"You can find {hints._item(l)} {hints._spot(l)}.")
        return hints._wrap(f"There's another one {hints._spot(l)}.")
    area, room, details = l.parts
    where = ([tr("room {0}", room)] if room is not None else []) + [tr(d) for d in details]
    args = ([hints._local_item(l, tr)] if first else []) + [tr.place(area)] + ([tr.join(where)] if where else [])
    if first:
        return tr.wrap(tr(WHERE_TEXT if where else WHERE_TEXT_PLAIN, *args))
    return tr.wrap(tr(MORE_TEXT if where else MORE_TEXT_PLAIN, *args))


def _name(entry, tr):
    """A menu item's name, as an answer."""
    item = progressive.item(entry.key, 1) if entry.gift[0] == "chain" else entry.key
    return places.item_name(item) if tr is None or tr.english else tr.item(item)


def texts(plan, seed, tr):
    """Item Help's messages in one language, for ActorMsg/PouchContent.msbt."""
    english = tr is None or tr.english

    def say(text, *args):
        return hints._wrap(text.format(*args)) if english else tr.wrap(tr(text, *args))

    out = {f"{n:04d}": (text if english else tr(text)) for n, text in CHOICES.items()}
    out[ASK] = say(ASK_TEXT)
    out[KIND] = say(KIND_TEXT)
    for _, kind_pages in pages(plan.entries):
        total = len(kind_pages)
        for i in range(1, total + 1):
            out[PAGE.format(i, total)] = say(PAGE_TEXT, i, total) if total > 1 else say(PAGE_TEXT_ONE)
    take = say(TAKE_TEXT)

    def how(l, first=()):
        """More help: the way to a spot, after the pages in first, then the question again."""
        room = howto.MOST_PAGES - len(first) - 1
        return howto.Paged([*first, *howto.pages(plan.way(l), tr, room), take])

    out[REPORT] = say(REPORT_TEXT, seed)
    out[NONE] = say(NONE_TEXT, seed)
    for n, (l, _, _) in enumerate(plan.steps):
        out[ITEM.format(n)] = howto.Paged([*howto.split(_item_text(l, tr)), take])
        if plan.way(l):
            out[ITEM_HOW.format(n)] = how(l)
    for n, e in enumerate(plan.entries):
        out[f"{FIRST_ENTRY + n:04d}"] = _name(e, tr)
        wheres = [howto.split(_where(l, tr, k == 0)) for k, l in enumerate(e.spots)]
        for k, l in enumerate(e.spots):
            if plan.way(l):  # with several copies, each one's place comes first
                out[WHERE_HOW.format(n, k)] = how(l, wheres[k] if len(wheres) > 1 else ())
        talks = [sum(wheres[i:i + SPOTS_PER_TALK], []) for i in range(0, len(wheres), SPOTS_PER_TALK)]
        for i, these in enumerate(talks[:-1]):
            out[WHERE.format(n, i)] = howto.Paged(these)
        out[WHERE.format(n, len(talks) - 1)] = howto.Paged([*talks[-1], take])
        if e.check:
            have = say(HAVE_ALL_TEXT if e.gift[0] == "chain" else HAVE_TEXT)
            out[WHERE_HAVE.format(n)] = howto.Paged([*talks[-1], have])
    return out


def _actor(fc, name):
    return next(a for a in fc.actors if str(a.identifier) == name)


def _switch(actor, query, params, cases):
    ev = Event()
    ev.data = SwitchEvent()
    ev.data.actor = make_rindex(actor)
    ev.data.actor_query = make_rindex(query)
    ev.data.params = params
    ev.data.cases = {k: make_index(v) for k, v in cases.items() if v is not None}
    return ev


def flow(game, plan):
    """The Rando_Help flowchart. It starts from GetPouchContent's, which has every actor it needs. Events are made from
    the end back, since each names the one after it."""
    f = evfl.EventFlow()
    f.read(game.read(keys.FLOW))
    fc = f.flowchart
    f.name = fc.name = FLOW_NAME
    fc.events, fc.entry_points = [], []
    talker = _actor(fc, "SystemTextNPC")
    _, talk_params = keys._talker(game)
    talk_action = keys._find_action(talker, "EventTalk")
    data = _actor(fc, "GameDataActor")
    is_bool = keys._find_query(data, "EventQueryIsGameDataBool")
    system = _actor(fc, "GameSystemActor")
    src = evfl.EventFlow()
    src.read(game.read(CHOICE_FLOW))
    choice_params = next(ev.data.params for ev in src.flowchart.events if isinstance(ev.data, SwitchEvent)
                         and ev.data.actor_query.v.v == "EventQueryTalkChoice2")
    skipper, skipped = progressive._actor(fc, game, "EventSystemActor", "EventQueryIsEventSkipedMostRecent", SKIP_FLOW)
    src.read(game.read(SKIP_FLOW))
    skipped_params = next(ev.data.params for ev in src.flowchart.events if isinstance(ev.data, SwitchEvent)
                          and ev.data.actor_query.v.v == "EventQueryIsEventSkipedMostRecent")
    skip_start = keys._find_action(skipper, "EventTriggerSkipAcceptStart")
    skip_end = keys._find_action(skipper, "EventTriggerSkipEnd")
    events = []

    def add(ev):
        events.append(ev)
        return ev

    def land(nxt=None):
        """Closes the skip window: after a skip it fades back in; otherwise nothing shows."""
        return add(progressive._do(skipper, skip_end, dict(SKIP_END), nxt))

    landed = land()  # where a skip ends Item Help

    def unless_skipped(nxt):
        return add(_switch(skipper, skipped, copy.deepcopy(skipped_params), {0: landed, 1: nxt}))

    def talk(label, nxt=None, choices=(), default=0):
        """A message; skipping it (X) ends Item Help right after it."""
        params = copy.deepcopy(talk_params)
        params.data["MessageId"] = f"{keys.MESSAGE_FILE}:{label}"
        if choices:
            params.data["ChoiceNumber"] = len(choices)
            params.data["ChoiceDefaultNo"] = default
            for k in range(4):
                params.data[f"ChoiceLabel{k + 1}"] = choices[k] if k < len(choices) else 0
        return add(keys._action(talker, talk_action, params, unless_skipped(nxt)))

    def question(label, choices, default=0):
        """A talk with up to four answers and the switch that reads them. Fill in where each answer goes with
        answer(); an answer left out ends Item Help. Questions are made first since the menu loops back to them."""
        query = keys._find_query(system, f"EventQueryTalkChoice{len(choices)}")
        switch = add(_switch(system, query, copy.deepcopy(choice_params), {}))
        return talk(label, switch, choices, default), switch

    def answer(switch, k, nxt):
        if nxt is not None:
            switch.data.cases[k] = make_index(nxt)

    report = talk(REPORT)

    def gift(item, nxt):
        ev = keys._sub("GetPouchContent", "GetPouchContentByActorName", nxt)
        ev.data.params = Container()
        ev.data.params.data["ActorName"] = item
        return add(ev)

    gifts = {}

    def give(what):
        if what not in gifts:
            kind, name = what
            if kind == "chain":
                tiers = []
                for tier in progressive.CHAINS[name]:
                    bags = progressive.bag_events(fc, game, tier, report)
                    events.extend(bags)
                    tiers.append(gift(tier, bags[0] if bags else report))
                switches = progressive.switch_chain(fc, game, name, tiers)
                events.extend(switches)
                gifts[what] = switches[0]
            else:
                gifts[what] = gift(name, report)
        return gifts[what]

    taken = {}

    def take(what):
        """Take it: the skip window closes first, so a skip never runs on into a gift."""
        if what not in taken:
            taken[what] = land(give(what))
        return taken[what]

    def offer(label, what, more=None, back=None):
        """A message that ends in "Do you want to take it now?". "More help." goes to more (None: that answer is left
        out), "Not now." goes back (None: ends Item Help)."""
        choices = [TAKE_IT] + ([MORE] if more else []) + [NOT_NOW]
        ask, switch = question(label, choices, default=len(choices) - 1)
        answer(switch, 0, take(what))
        if more:
            answer(switch, 1, more)
        answer(switch, len(choices) - 1, back)
        return ask

    def owned(check, yes, no):
        kind, target = check
        if kind == "tier":
            return add(progressive._has(fc, game, target, yes, no))
        params = Container()
        params.data.update({"GameDataName": target, "Index": -1})
        return add(_switch(data, is_bool, params, {0: yes, 1: no}))

    # The next item I need: each step is skipped when the player has it.
    check = talk(NONE)
    for n in reversed(range(len(plan.steps))):
        l, step_check, what = plan.steps[n]
        more = offer(ITEM_HOW.format(n), what) if plan.way(l) else None
        check = owned(step_check, check, offer(ITEM.format(n), what, more))

    # Pick an item: Items, Gear or Songs, then pages. "Go back" goes up a question; after an item's spots, "Not now."
    # and "You already have it" go back to its page. "More help." explains one copy at a time.
    kind_pages = pages(plan.entries)
    top_choices = [NEXT, PICK, NEVER] if kind_pages else [NEXT, NEVER]
    first, top = question(ASK, top_choices, default=len(top_choices) - 1)
    answer(top, 0, check)
    if kind_pages:
        kinds, kinds_switch = question(KIND, [KINDS[kind] for kind, _ in kind_pages] + [GO_BACK])
        answer(top, 1, kinds)
        answer(kinds_switch, len(kind_pages), first)
        for i, (kind, these) in enumerate(kind_pages):
            turns = int(len(these) > 1)
            made = [question(PAGE.format(j + 1, len(these)), ([NEXT_PAGE] if turns else [])
                             + [FIRST_ENTRY + n for n, _ in page] + [GO_BACK]) for j, page in enumerate(these)]
            for j, (page_talk, switch) in enumerate(made):
                if turns:
                    answer(switch, 0, made[(j + 1) % len(made)][0])  # the last page turns to the first
                for k, (n, e) in enumerate(these[j]):
                    more, last = None, len(_talks(e)) - 1
                    for spot in reversed(range(len(e.spots))):
                        if plan.way(e.spots[spot]):
                            more = offer(WHERE_HOW.format(n, spot), e.gift, more, page_talk)
                    after = offer(WHERE.format(n, last), e.gift, more, page_talk)
                    if e.check:
                        after = owned(e.check, talk(WHERE_HAVE.format(n), page_talk), after)
                    for i in reversed(range(last)):
                        after = talk(WHERE.format(n, i), after)
                    answer(switch, k + turns, after)
                answer(switch, len(these[j]) + turns, kinds)
            answer(kinds_switch, i, made[0][0])
    start = add(progressive._do(skipper, skip_start, dict(SKIP_START), first))
    for ev in events:
        if isinstance(ev.data, SwitchEvent):
            ev.data.cases = dict(sorted(ev.data.cases.items()))  # in order, as the game's own flows have them
    events.remove(start)
    keys._add_entry(fc, EVENT, [start] + events)
    out = io.BytesIO()
    f.write(out)
    return out.getvalue()


def help_module(game):
    """MenuToEvent without what only the shield needs: it waits for no equipment, plays Rando_Help whenever no other
    event is playing, and leaves Navi's shield hint alone."""
    a = AINB.from_binary(game.read(TEMPLATE_MODULE))
    a.filename = MODULE_NODE
    a.commands[0].guid = str(uuid.uuid4())
    nodes = a.nodes
    request = next(n for n in nodes if n.name == "SeqOneShotRequestEvent")
    next(p for p in request.params.string_inputs if p.name == "EventName").default_value = EVENT
    together = next(n for n in nodes if any(c.node_index == request.index for c in n.child_plugs))
    navi = {n.index for n in nodes if n.name == "SeqOneShotSetNonStructGameDataBool"
            and any(p.default_value == NAVI_FLAG for p in n.params.string_inputs)}
    together.child_plugs[:] = [c for c in together.child_plugs if c.node_index not in navi]
    playing = next(n.index for n in nodes if n.name == "SeqQueryIsPlayingMainEvent")
    gate = next(n for n in nodes if n.type.name == "Element_BoolSelector" and playing in n.queries)
    idle = next(c for c in gate.child_plugs if "False" in (getattr(c, "condition", None) or c.name))
    idle.node_index = together.index
    wait = {n.index for n in nodes if n.name == "WaitEquip.module"}
    for n in nodes:
        if any(c.node_index in wait for c in n.child_plugs):
            n.child_plugs[:] = [c for c in n.child_plugs if c.node_index not in wait]
    return a.to_binary()


def plus_menu(data):
    a = AINB.from_binary(data)
    nodes = a.nodes
    selectors = [n for n in nodes if n.type.name == "Element_StringSelector"
                 and any(c.condition == unstuck.DISPATCH_TEMPLATE for c in n.child_plugs)]
    dispatch = next(n for n in selectors
                    if nodes[unstuck._selector_target(n, unstuck.DISPATCH_TEMPLATE).node_index].name == "SeqOneShotEnd")
    press = next(n for n in selectors if n is not dispatch)
    end_node = copy.deepcopy(nodes[unstuck._selector_target(dispatch, unstuck.DISPATCH_TEMPLATE).node_index])
    run_node = copy.deepcopy(next(n for n in nodes if n.name == "MenuToEvent.module"))
    end_node.index, run_node.index = len(nodes), len(nodes) + 1
    end_node.guid, run_node.guid = str(uuid.uuid4()), str(uuid.uuid4())
    end_node.transition_plugs[0].node_index = run_node.index
    run_node.name = MODULE_NODE
    nodes += [end_node, run_node]

    def insert(selector, target):
        plug = copy.deepcopy(unstuck._selector_target(selector, unstuck.DISPATCH_TEMPLATE))
        plug.node_index, plug.condition = target, CONDITION
        kids = selector.child_plugs
        kids.insert(next(i for i, c in enumerate(kids) if c.is_default), plug)

    insert(dispatch, end_node.index)
    insert(press, unstuck._selector_target(press, "Pa_System_00/Pa_Button_00").node_index)
    module = next(m for m in a.modules if m.path == "MenuToEvent.module.ainb")
    a.modules.append(type(module)(f"{MODULE_NODE}.ainb", module.category, 1))
    return a.to_binary()


def event_rows(builder):
    for table in (keys.EVENT_TABLE, keys.ANALYZED_TABLE):
        rows = builder.placement(table)
        row = copy.deepcopy(next(r for r in rows if r["__RowId"] == TEMPLATE_EVENT))
        row["__RowId"] = EVENT
        if "EntryPointName" in row:
            row["EntryPointName"] = EVENT
            row["FlowchartFileName"] = f"Work/Event/EventFlow/{FLOW_NAME}.evfc"
        if "SubFlowList" in row:
            row["SubFlowList"] = ["GetPouchContent"]
        rows.append(row)
        rows.sort(key=lambda r: r["__RowId"])
    resident = builder.placement(RESIDENT)["GlobalResidentEventList"]
    resident.append({"EventName": f"Work/Event/EventSetting/{EVENT}.engine__event__EventSettingParam.gyml"})
    # The game parses each entry into an object it allocates from this file's RESTBL room, and an entry costs
    # several times its bytes (vanilla: 9288 for 2244 bytes and 20 entries). The builder only adds the bytes, so
    # the 21st entry failed to allocate and the game crashed on boot (black screen after shaders, seed 1,
    # 2026-12-21; sub_1903E0 called a null entry under sub_3C0E530). Double the room: enough for 40 entries.
    builder.restbl.set(RESIDENT, builder.restbl.get(RESIDENT) * 2)


def build(game, builder, plan):
    """Run after unstuck.build: the new button goes under Unstuck's."""
    builder.put(unstuck.LAYOUT_ARCHIVE, unstuck.replace_in_sarc(
        builder.current(unstuck.LAYOUT_ARCHIVE), unstuck.LAYOUT,
        lambda b: unstuck.add_button(b, PANE, PANE_HASH, unstuck.PANE)))
    builder.put(unstuck.PLUS_MENU, plus_menu(builder.current(unstuck.PLUS_MENU)))
    builder.put_new(MODULE, help_module(game), TEMPLATE_MODULE)
    data = flow(game, plan)
    builder.put_new(FLOW, data, keys.FLOW)
    # The room every edited event file gets (mod.ModBuilder._store_one), in case GetPouchContent's own gives less.
    builder.restbl.set(FLOW[:-3], max(builder.restbl.get(FLOW[:-3]), len(data) * 3 // 2))
    event_rows(builder)
