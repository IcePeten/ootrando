import copy
import struct

from evfl.container import Container
from evfl.event import ActionEvent, Event, SwitchEvent
from evfl.util import make_index, make_rindex

import gametext
import keys
import places
import skips

FLOW = "Enemy_Scrub_Business_Common"
MSBT = "EventFlowMsg/Enemy_Event.msbt"
TEMPLATE = "Enemy_Scrub_Business_Heart_01"
NATIVE = {"Obj_Heart_Piece", "Item_StickBag_Medium", "Item_NutBag_Medium"}
LAST_SWITCH, SALE_TEMPLATE = "Event316", "Event326"
HEARTS = ("Obj_Heart_Piece", "Obj_Heart_Container")
BOUGHT = "Rando_ScrubBought_"
CURRENT = "Rando_ScrubCurrent"
CURRENT_LIKE = "Scrub_Business_TempItemName_00"
ESCAPE_ACTION = "EventTriggerRequestDeath"
SCRUB_ACTOR = "Enemy_Scrub_Business"


def _current_entry(builder):
    import mmh3
    import randomizer
    entries = builder.placement(randomizer.GAMEDATA)["Data"]["String64"]
    h = mmh3.hash(CURRENT, signed=False)
    if any(int(e["Hash"]) == h for e in entries):
        return
    like = next(e for e in entries if int(e["Hash"]) == mmh3.hash(CURRENT_LIKE, signed=False))
    entry = copy.deepcopy(like)
    entry["Hash"] = type(like["Hash"])(h)
    entries.append(entry)


def price(item):
    if item in HEARTS:
        return 100
    if "Bundle" in item:
        return 20
    return 40


def label(n):
    return f"Rando_Scrub_{n:02d}"


def bought_flag(hash_):
    return f"{BOUGHT}{hash_}"


def entry_name(flag):
    return "Rando_ScrubTalk_" + flag.removeprefix(BOUGHT)


PITCH = "Ohhh, look! "


def _tags(m, raw):
    """(start, end, group, type, params) of every tag in a message."""
    out, i = [], 0
    if m.utf8:
        while i < len(raw):
            if raw[i] == 0x0E:
                group, typ, size = struct.unpack_from(m.e + "HHH", raw, i + 1)
                out.append((i, i + 7 + size, group, typ, raw[i + 7:i + 7 + size]))
                i += 7 + size
            else:
                i += 5 if raw[i] == 0x0F else 1
        return out
    while i + 1 < len(raw):
        u = struct.unpack_from(m.e + "H", raw, i)[0]
        if u == 0x0E:
            group, typ, size = struct.unpack_from(m.e + "HHH", raw, i + 2)
            out.append((i, i + 8 + size, group, typ, raw[i + 8:i + 8 + size]))
            i += 8 + size
        else:
            i += 6 if u == 0x0F else 2
    return out


def _local_pitch(m, raw, opener, name, korean=False):
    """The Heart Piece pitch with the item swapped in, for a language the English replacements don't fit.

    The opening words agree with "Piece of Heart" in gender, so they're replaced too; the colored name in between
    becomes the item, and the price and the question after it stay as the game wrote them. In Korean the particle
    right after the name is picked again to fit the new name."""
    colors = [t for t in _tags(m, raw) if t[2] == 0 and t[3] == 3]
    on = next((t for t in colors if t[4] != b"\xff\xff"), None)
    off = next((t for t in colors if on and t[0] > on[0] and t[4] == b"\xff\xff"), None)
    if not on or not off:
        return raw
    enc = m.encoding
    rest = raw[off[0]:]
    if korean:
        after = raw[off[1]:]
        for pair in (("은", "는"), ("이", "가"), ("을", "를"), ("과", "와")):
            used = next((p for p in pair if after.startswith(p.encode(enc))), None)
            form = used and gametext.ko_pick(name, *pair)
            if form:
                rest = raw[off[0]:off[1]] + form.encode(enc) + after[len(used.encode(enc)):]
                break
    return m.leading_tags(raw) + opener.encode(enc) + raw[on[0]:on[1]] + name.encode(enc) + rest


def pitch(m, item, tr=None):
    raw = m.text(TEMPLATE)
    if tr is not None and not tr.english:
        return _local_pitch(m, raw, tr(PITCH), tr.item(item), korean=tr.lang == "ko")
    return (raw.replace(b"Ohhh, a ", b"Ohhh, look! ")
               .replace(b"Piece of Heart", places.item_name(item).encode())
               .replace(b". Shimmery glimmery! It's\n", b"! Special deal! It's\n"))


def _sales(fc, items):
    extra = sorted(set(items) - NATIVE)
    events = {ev.name: ev for ev in fc.events}
    last = events[LAST_SWITCH]
    head = last.data.cases[1]
    texts = {}
    for n, item in reversed(list(enumerate(extra))):
        sale = keys._copy_event(events[SALE_TEMPLATE])
        sale.name = f"Rando_ScrubSale{n}"
        sale.data.params.data.update({"ActorName": item, "Price": price(item),
                                      "SellerMessageId": f"{MSBT.removesuffix('.msbt')}:{label(n)}"})
        check = keys._copy_event(last)
        check.name = f"Rando_ScrubCheck{n}"
        check.data.params.data["Value"] = item
        check.data.cases = {0: make_index(sale), 1: head}
        fc.events += [check, sale]
        head = make_index(check)
        texts[label(n)] = lambda m, tr=None, item=item: pitch(m, item, tr)
    last.data.cases[1] = head
    for ev in fc.events:
        if ev.name.startswith("Rando_ScrubSale"):
            skips._register_subflow(fc, ev)
    return texts


def _string_params(value):
    params = Container()
    params.data.update({"GameDataName": CURRENT, "Index": -1, "Value": value})
    return params


def _talk(game, fc, original, flag):
    entry = next(e for e in fc.entry_points if e.name == original)
    shop = entry.main_event.v
    check = shop.data.nxt.v
    done = check.data.cases[0].v
    data = keys._data_actor(game, fc)
    remember = keys._action(data, keys._find_action(data, "EventTriggerSetGameDataString64"), _string_params(flag))
    chain = [remember] + [keys._copy_event(ev) for ev in (shop, check, done)]
    chain[3].data.params.data["GameDataName"] = flag
    chain[3].data.nxt = make_index(None)
    chain[2].data.cases = {0: make_index(chain[3])}
    chain[1].data.nxt = make_index(chain[2])
    chain[0].data.nxt = make_index(chain[1])
    keys._add_entry(fc, entry_name(flag), chain)


def _mark_before_escape(game, fc, flags):
    data = keys._data_actor(game, fc)
    set_bool = keys._find_action(data, "EventTriggerSetGameDataBool")
    is_string = keys._find_query(data, "EventQueryIsGameDataString64")
    deaths = [ev for ev in fc.events if isinstance(ev.data, ActionEvent)
              and ev.data.actor_action.v.v == ESCAPE_ACTION and ev.data.actor.v.identifier.name == SCRUB_ACTOR]
    for n, death in enumerate(deaths):
        head = death
        for k, flag in enumerate(reversed(sorted(flags))):
            params = Container()
            params.data.update({"GameDataName": flag, "Index": -1, "Value": True})
            mark = keys._action(data, set_bool, params, death)
            test = Event()
            test.data = SwitchEvent()
            test.data.actor = make_rindex(data)
            test.data.actor_query = make_rindex(is_string)
            test.data.params = _string_params(flag)
            test.data.cases = {0: make_index(mark), 1: make_index(head)}
            mark.name, test.name = f"Rando_ScrubMark{n}_{k}", f"Rando_ScrubIs{n}_{k}"
            fc.events += [test, mark]
            head = test
        for ev in fc.events:
            if ev is head or ev.name.startswith(("Rando_ScrubIs", "Rando_ScrubMark")):
                continue
            nxt = getattr(ev.data, "nxt", None)
            if nxt is not None and nxt.v is death:
                ev.data.nxt = make_index(head)
            cases = getattr(ev.data, "cases", None)
            if isinstance(cases, dict):
                for c, v in list(cases.items()):
                    if v.v is death:
                        cases[c] = make_index(head)


def _talk_rows(builder, talks):
    for table in (keys.EVENT_TABLE, keys.ANALYZED_TABLE):
        rows = builder.placement(table)
        by_id = {r["__RowId"]: r for r in rows}
        for flag, original in talks.items():
            name = entry_name(flag)
            if name in by_id or original not in by_id:
                continue
            row = copy.deepcopy(by_id[original])
            row["__RowId"] = name
            if "EntryPointName" in row:
                row["EntryPointName"] = name
            rows.append(row)
        rows.sort(key=lambda r: r["__RowId"])


def build(builder, items, talks):
    if not items and not talks:
        return {}
    f = skips._read(builder, FLOW)
    fc = f.flowchart
    texts = _sales(fc, items)
    rows = {r["__RowId"]: r for r in builder.placement(keys.EVENT_TABLE)}
    for flag, original in sorted(talks.items()):
        _talk(builder.game, fc, rows[original].get("EntryPointName", original), flag)
    if talks:
        _mark_before_escape(builder.game, fc, talks)
        _current_entry(builder)
    builder.put(skips._path(FLOW), skips._write(f))
    _talk_rows(builder, talks)
    return {MSBT: texts} if texts else {}
