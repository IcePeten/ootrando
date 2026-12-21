import evfl
import sarc
from evfl.container import Container
from evfl.event import Event, SwitchEvent
from evfl.util import make_index, make_rindex

import keys
import pickups
import places
import progressive

PREFIX = "Obj_Rando_"
FLOW = "Event/EventFlow/GetPouchContent.bfevfl.zs"
TARGET = "UI_MessageTargetActorName"
MAP = "Item_Dungeon_Map"
COMPASS = "Item_Dungeon_Compass"
DUNGEON = {MAP: ("Map", "IsGetMap"), COMPASS: ("Compass", "IsGetCompass")}
GIVEN = ("Item_Wallet_", "Item_StickBag_", "Item_NutBag_", "Item_BulletBag_", "Item_Quiver_")
LOOKS = {
    "Strength": "Item_Gauntlet_Goron", "Scale": "Item_Scale_Silver", "Bombs": "Item_BombBag_Small",
    "Bow": "Item_Range_Bow", "Slingshot": "Item_Range_SlingShot", "Wallet": "Item_Wallet_Medium",
    "Ocarina": "Item_Ocarina_Fairy", "Hookshot": "Item_Hookshot",
}
DISPLAYED = {"Item_Ocarina_Fairy"}
POUCH_ROW = {"PouchCategory": "KeyItem", "PouchTabCategory": "KeyItem", "PouchSpecialDeal": "NotPushToPouch",
             "PouchGetType": "Large", "PouchStockable": None}


def is_standin(item):
    return progressive.is_prog(item) or keys.is_key(item) or item in DUNGEON or item.startswith(GIVEN)


def actor(item, area):
    chain = progressive.chain_of(item)
    if chain:
        return f"{PREFIX}Prog_{chain}"
    key = keys.parse(item)
    if key:
        return f"{PREFIX}{'SmallKey' if key[0] else 'BossKey'}_{key[1]}"
    if item in DUNGEON:
        return f"{PREFIX}{DUNGEON[item][0]}_{area}"
    if item.startswith(GIVEN):
        return f"{PREFIX}Give_{item.split('_', 1)[1]}"
    return None


def look(item):
    chain = progressive.chain_of(item)
    if chain:
        return LOOKS[chain]
    key = keys.parse(item)
    if key:
        return keys.SMALL_KEY if key[0] else keys.BOSS_KEY
    return item


def _pouch(name):
    return {"PouchActor": f"Work/Actor/{name}.engine__actor__ActorParam.gyml", "IsBundle": False,
            "Category": pickups.KEY_ITEM_HASH, "SpecialDeal": pickups.NOT_PUSH_TO_POUCH_HASH, "EnableStock": False,
            "PlayGetEventManyTimes": True, "IsAutoSaveAfterPlayGet": False, "IsOpenActionGuide": False}


def build(game, builder, made):
    if not made:
        return
    template = sarc.Sarc(game.read(pickups._pack_path(pickups.TEMPLATE)))
    tables = {k: builder.placement(p) for k, p in pickups.TABLES.items()}
    rows = {k: {r["__RowId"]: r for r in t} for k, t in tables.items()}
    for name, (item, _) in sorted(made.items()):
        source = look(item)
        if source in DISPLAYED:
            source = pickups.chest_name(source)
        pickups.floor_clone(game, builder, template, tables, rows, source, name,
                            pickups._pack_sarc(game, builder, source), pouch=_pouch(name), pouch_row=POUCH_ROW)
    for t in tables.values():
        t.sort(key=lambda r: r["__RowId"])


def _is(data, query, name, yes, no):
    ev = Event()
    ev.data = SwitchEvent()
    ev.data.actor = make_rindex(data)
    ev.data.actor_query = make_rindex(query)
    params = Container()
    params.data.update({"GameDataName": TARGET, "Index": -1, "Value": name})
    ev.data.params = params
    ev.data.cases = {0: make_index(yes), 1: make_index(no)}
    return ev


def _params(**values):
    params = Container()
    params.data.update(values)
    return params


def flows(game, builder, made):
    if not made:
        return
    f = evfl.EventFlow()
    f.read(builder.current(FLOW))
    fc = f.flowchart
    entry = next(e for e in fc.entry_points if e.name == "OpenGetWindow")
    start = entry.main_event.v
    data = keys._data_actor(game, fc)
    pouch, _ = progressive.pouch_actor(fc, game)
    is_string = keys._find_query(data, "EventQueryIsGameDataString64")
    add_int = keys._find_action(data, "EventTriggerAddOrSubGameDataInt")
    set_bool = keys._find_action(data, "EventTriggerSetGameDataBool")
    window = keys._find_action(pouch, "EventTriggerSetForGetWindow")
    add = keys._find_action(pouch, "EventTriggerAddOrRemovePouchContent")

    def give(tier):
        bag = progressive.bag_events(fc, game, tier, start)
        grant = keys._action(pouch, add, _params(Actor=tier, Num=1, IsEquipDIrect=False,
                                                 IsSetMessageTargetActorName=True, IsGetEvent=False),
                             bag[0] if bag else start)
        return [keys._action(pouch, window, _params(Actor=tier), grant), grant] + bag

    nxt = start
    for n, (name, (item, area)) in enumerate(sorted(made.items())):
        chain = progressive.chain_of(item)
        key = keys.parse(item)
        if chain:
            tiers = [give(tier) for tier in progressive.CHAINS[chain]]
            events = progressive.switch_chain(fc, game, chain, [t[0] for t in tiers]) + sum(tiers, [])
        elif key and key[0]:
            events = [keys._action(data, add_int, keys._game_data(f"DungeonInfo.{area}.SmallKeyNum", 1), start)]
        elif key:
            events = [keys._action(data, set_bool, keys._game_data(f"DungeonInfo.{area}.IsGetBossKey", True), start)]
        elif item in DUNGEON:
            flag = DUNGEON[item][1]
            events = [keys._action(data, set_bool, keys._game_data(f"DungeonInfo.{area}.{flag}", True), start)]
        else:
            events = give(item)
        events.insert(0, _is(data, is_string, name, events[0], nxt))
        for k, ev in enumerate(events):
            ev.name = f"Rando_Standin{n}_{k}"
            fc.events.append(ev)
        nxt = events[0]
    entry.main_event = make_index(nxt)
    builder.put(FLOW, keys._write(f))


def _place(area):
    return keys.place(area).removeprefix("the ")


def _where(area):
    where = _place(area)
    return where if where.startswith("Ganon") or "'s " in where else f"the {where}"


CAPTIONS = {
    "prog": "It upgrades to the next one in line.", "small": "It opens a locked door in {0}.",
    "boss": "It opens the boss door in {0}.", "map": "Its full layout now shows on the map screen.",
    "compass": "The map screen now shows where its treasure is.", "other": "It holds more than before.",
}
TITLES = {"small": "{0} Small Key", "boss": "{0} Boss Key", "map": "{0} Map", "compass": "{0} Compass"}
# The game's own item under each, whose name stands in when a translated title is too long to fit.
GENERIC = {"small": "Item_Dungeon_SmallKey", "boss": "Item_Dungeon_BossKey", "map": "Item_Dungeon_Map",
           "compass": "Item_Dungeon_Compass"}
GOT = {"prog": "You got a {0}!", "small": "You found a small key for {0}!", "boss": "You found the Boss Key for {0}!",
       "map": "You found the map for {0}!", "compass": "You found the compass for {0}!", "other": "You got the {0}!"}


def _local_texts(made, tr):
    out = {}
    for name, (item, area) in made.items():
        chain = progressive.chain_of(item)
        key = keys.parse(item)
        kind = ("prog" if chain else "small" if key and key[0] else "boss" if key else "map" if item == MAP
                else "compass" if item == COMPASS else "other")
        where = tr.dungeon(area) if kind in TITLES else None
        title = tr(TITLES[kind], where) if kind in TITLES else tr(progressive.NAMES[chain]) if chain else tr.item(item)
        if kind in GENERIC:
            title = tr.short_name(title, GENERIC[kind])
        caption = tr.caption(tr(CAPTIONS[kind], where))
        out.update({f"{name}_Name": title,
                    f"{name}_GetMessage": tr.fit("_GetMessage", tr(GOT[kind], where if where else title)),
                    f"{name}_GetCaption": caption, f"{name}_Caption": caption})
    return out


def texts(made, tr=None):
    if tr is not None and not tr.english:
        return _local_texts(made, tr)
    out = {}
    for name, (item, area) in made.items():
        chain = progressive.chain_of(item)
        key = keys.parse(item)
        if chain:
            title = progressive.NAMES[chain]
            got = f"You got a {title}!"
            caption = "It upgrades to the next one in line."
        elif key and key[0]:
            title = f"{_place(area)} Small Key"
            got = f"You found a small key for {_where(area)}!"
            caption = f"It opens a locked door in {_where(area)}."
        elif key:
            title = f"{_place(area)} Boss Key"
            got = f"You found the Boss Key for {_where(area)}!"
            caption = f"It opens the boss door in {_where(area)}."
        elif item == MAP:
            title = f"{_place(area)} Map"
            got = f"You found the map for {_where(area)}!"
            caption = "Its full layout now shows on the map screen."
        elif item == COMPASS:
            title = f"{_place(area)} Compass"
            got = f"You found the compass for {_where(area)}!"
            caption = "The map screen now shows where its treasure is."
        else:
            title = places.item_name(item)
            got = f"You got the {title}!"
            caption = "It holds more than before."
        out.update({f"{name}_Name": title, f"{name}_GetMessage": got, f"{name}_GetCaption": caption,
                    f"{name}_Caption": caption})
    return out
