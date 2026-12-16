import copy
import io
import random

import byml
import evfl
from evfl.container import Container
from evfl.event import ActionEvent, ForkEvent, JoinEvent, SubFlowEvent, SwitchEvent
from evfl.util import make_index

import keys
import progressive

SKIP_FLAG = "Rando_SkippedTrigger"
BRIDGE_FLOW = "Goto_HyruleCastle"
SARIA_SCENES = ["Dm_Kokiri_0150", "Dm_Kokiri_0155"]
GIFT_FLOW, GIFT_AFTER = "Dm_SY_BancChange_EscapeDungeon", "Event4"
POTION_FLOW = "Npc_Hylia_020_Shop_Child"
POTION_LINKS = {"Event50": "Event36", "Event131": "Event38", "Event75": "Event58"}
# The game's own steps for him calming down: fade out, the bug is gone, he's calm, stand still, back to the counter,
# fade in. They run after his gift, and after the two lines he repeats if an older mod left him dancing.
POTION_CALM = ["Event61", "Event46", "Event134", "Event45", "Event64", "Event65", "Event63", "Event62", "Event40",
               "Event52"]
POTION_CALM_AFTER = ["Event76", "Event42", "Event81"]
OWL_CUTS = {BRIDGE_FLOW: ["Dm_HrlField_0005", "Dm_HrlField_0010"], "Get_StoneOfWater": ["Dm_ZoraRiver_0000"]}
OWL_FADE_IN = {BRIDGE_FLOW: ["Dm_HrlField_0000"]}
OWL_PLAYED = ["Dm_LostWood_0000", "Dm_LostWood_0010"]
OWL_TRIGGERS = {
    "HyruleField_Child_Static": {"Dm_HrlField_0030", "Dm_HrlField_0040", "Dm_HrlField_0050"},
    "ZoraRiver_Child_Static": {"Dm_ZoraRiver_0005"},
}
SIGN_STEM = "KokiriForest_Child_Static"
SIGN_TEMPLATE = "KokiriForest_006"
SIGN_LABEL = "Rando_SariaSign"
SIGN_MSBT = "EventFlowMsg/SignboardWood.msbt"
SIGN_TEXT = "             Saria's Bridge\nBeat the Deku Tree for Saria's gift!"
SIGN_TITLE, SIGN_BODY = "Saria's Bridge", "Beat the Deku Tree for Saria's gift!"


def sign_text(tr=None):
    """The sign by Saria's bridge, its title centered over the line below the way the English one is."""
    if tr is None or tr.english:
        return SIGN_TEXT
    return tr.centered(tr(SIGN_TITLE), tr(SIGN_BODY))
SIGN_POS = [-128.0, 114.7, -36.9]
SIGN_ROTATE = [0.0, 1.570796, 0.0]
SIGN_FLOW = "SignboardWood"
SIGN_ENTRY = "Talk_RandoSariaSign"
SIGN_EVENT = "SignboardCheck_RandoSariaSign"
SIGN_EVENT_TEMPLATE = "SignboardCheck_GoronCity_SecretHole_00"
SIGN_LOOK, SIGN_TALK = "Event47", "Event128"
DEKU_DONE = "Get_StoneOfForest_IsCompleted_Exp"
TUTORIAL_TRIGGERS = {
    "KokiriForest_Child_Static": {"Npc_Kokiri_010_FocusOnAttentionRock_ShieldDeku",
                                  "FocusOnAttentionRock_ShieldDeku_Short"},
}
BED_FLOW = "LinkSleepInBed"
BED_GATE = "HavePlayedEvent.HyruleCastle_Goto_HyruleCastle_MeetZelda"


def _path(flow):
    return f"Event/EventFlow/{flow}.bfevfl.zs"


def _read(builder, flow):
    f = evfl.EventFlow()
    f.read(builder.current(_path(flow)))
    return f


def _write(f):
    out = io.BytesIO()
    f.write(out)
    return out.getvalue()


def _redirect(fc, old, new):
    for ev in fc.events:
        d = ev.data
        if isinstance(d, (ActionEvent, SubFlowEvent, JoinEvent)) and d.nxt.v is old:
            d.nxt = make_index(new)
        elif hasattr(d, "cases"):  # a check, or a call to another conversation that goes on by its answer
            for case, target in list(d.cases.items()):
                if target.v is old:
                    d.cases[case] = make_index(new)
        elif isinstance(d, ForkEvent):
            d.forks = [make_index(new) if b.v is old else b for b in d.forks]
    for entry in fc.entry_points:
        if entry.main_event.v is old:
            entry.main_event = make_index(new)


def _transition(fc, event_name):
    for ev in fc.events:
        d = ev.data
        if (isinstance(d, ActionEvent) and d.actor_action.v.v == "EventTransition" and d.params
                and str(d.params.data.get("EventName")) == event_name):
            return ev
    raise KeyError(event_name)


def _drop_transition(fc, event_name):
    ev = _transition(fc, event_name)
    _redirect(fc, ev, ev.data.nxt.v)


def _next(ev):
    d = ev.data
    out = []
    if isinstance(d, (ActionEvent, SubFlowEvent, JoinEvent)) and d.nxt.v is not None:
        out.append(d.nxt.v)
    elif hasattr(d, "cases"):
        out += [c.v for c in d.cases.values() if c.v is not None]
    elif isinstance(d, ForkEvent):
        out += [b.v for b in d.forks if b.v is not None]
        if d.join.v is not None:
            out.append(d.join.v)
    return out


def _register_subflow(fc, ev):
    """Records the new subflow call on every entry point that reaches it; returns those entry points' names."""
    index = fc.events.index(ev)
    reached = []
    for entry in fc.entry_points:
        seen, stack = set(), [entry.main_event.v]
        while stack:
            cur = stack.pop()
            if cur is None or id(cur) in seen:
                continue
            seen.add(id(cur))
            stack += _next(cur)
        if id(ev) in seen:
            reached.append(entry.name)
            if index not in entry._sub_flow_event_indices:
                entry._sub_flow_event_indices.append(index)
    return reached


def _list_subflow(builder, flow, entries, subflow):
    """Adds subflow to the SubFlowList of each event that runs one of these entry points of flow.

    Every vanilla event lists each flowchart it calls there, so a call we add is listed too. Saria's gift makes the
    blue warp out of the Deku Tree call GetPouchContent, which that event's row didn't list."""
    events = {r["__RowId"] for r in builder.placement(keys.EVENT_TABLE)
              if r.get("EntryPointName") in entries and r.get("FlowchartFileName", "").endswith(f"/{flow}.evfc")}
    for row in builder.placement(keys.ANALYZED_TABLE):
        if row["__RowId"] in events:
            subs = row.setdefault("SubFlowList", [])
            if subflow not in subs:
                subs.append(subflow)
                subs.sort(key=str.lower)


def _saria_gift(fc, game, item, got_flag=None):
    anchor = next(ev for ev in fc.events if ev.name == GIFT_AFTER)
    data = keys._data_actor(game, fc)
    set_bool = keys._find_action(data, "EventTriggerSetGameDataBool")
    pouch, _ = progressive.pouch_actor(fc, game)
    show = keys._sub("GetPouchContent", "DisplayGetByActorName", anchor.data.nxt.v)
    show.name = "Rando_SariaShow"
    show.data.params = Container()
    show.data.params.data["ActorName"] = item
    give = keys._action(pouch, keys._find_action(pouch, "EventTriggerAddOrRemovePouchContent"), Container(), show)
    give.name = "Rando_SariaGift"
    give.data.params.data.update({"Actor": item, "Num": 1, "IsSetMessageTargetActorName": True,
                                  "IsEquipDIrect": False, "IsGetEvent": False})
    chain = [give, show]
    flags = [f"HavePlayedEvent.{scene}" for scene in reversed(SARIA_SCENES)] + ([got_flag] if got_flag else [])
    for n, flag in enumerate(flags):
        ev = keys._action(data, set_bool, keys._game_data(flag, True), chain[0])
        ev.name = f"Rando_SariaPlayed{n}"
        chain.insert(0, ev)
    fc.events += chain
    anchor.data.nxt = make_index(chain[0])
    return _register_subflow(fc, show)


def _potion_shop(fc):
    """The potion shop owner hands over his gift without the bug being caught, then calms down so you can shop."""
    events = {ev.name: ev for ev in fc.events}
    for src, dst in POTION_LINKS.items():
        events[src].data.nxt = make_index(events[dst])
    calm = [keys._copy_event(events[name]) for name in POTION_CALM]
    for n, ev in enumerate(calm):
        ev.name = f"Rando_PotionCalm{n}"
        ev.data.nxt = make_index(calm[n + 1] if n + 1 < len(calm) else None)
    fc.events += calm
    for name in POTION_CALM_AFTER:
        events[name].data.nxt = make_index(calm[0])


def _bed_any_time(fc):
    for ev in fc.events:
        d = ev.data
        if isinstance(d, SwitchEvent) and d.params and str(d.params.data.get("GameDataName")) == BED_GATE:
            d.cases[1] = d.cases[0]


def _hide_triggers(builder, game, triggers):
    for stem, names in triggers.items():
        path = next(p for p in game.glob(f"Banc/*/{stem}.bcett.byml.zs"))
        for actor in builder.placement(path).get("Actors", []):
            if (actor.get("Dynamic") or {}).get("RequestEventName") in names:
                actor["Presence"] = {"FlagName": SKIP_FLAG, "IsCheckLazy": False, "IsNegation": True}


def _saria_sign(builder, game):
    path = next(p for p in game.glob(f"Banc/*/{SIGN_STEM}.bcett.byml.zs"))
    actors = builder.placement(path)["Actors"]
    if any(a.get("Name") == SIGN_LABEL for a in actors):
        return
    sign = copy.deepcopy(next(a for a in actors if a.get("Name") == SIGN_TEMPLATE))
    rng = random.Random(SIGN_LABEL)
    h = rng.getrandbits(64)
    sign.update({"Name": SIGN_LABEL, "Hash": byml.U64(h), "SRTHash": byml.U32(rng.getrandbits(32)),
                 "Phive": {"Placement": {"ID": byml.U64(h)}}, "Translate": list(SIGN_POS),
                 "Rotate": list(SIGN_ROTATE),
                 "Dynamic": {"EventNameFromInstanceParam": SIGN_EVENT, "IsUseEventNameInstanceParam": True},
                 "Presence": {"FlagName": DEKU_DONE, "IsCheckLazy": True, "IsNegation": True}})
    sign.pop("Links", None)
    actors.append(sign)


def _saria_sign_flow(fc):
    if any(e.name == SIGN_ENTRY for e in fc.entry_points):
        return
    events = {ev.name: ev for ev in fc.events}
    talk = keys._copy_event(events[SIGN_TALK])
    talk.data.params.data["MessageId"] = f"EventFlowMsg/{SIGN_FLOW}:{SIGN_LABEL}"
    look = keys._copy_event(events[SIGN_LOOK])
    look.data.nxt = make_index(talk)
    keys._add_entry(fc, SIGN_ENTRY, [look, talk])


def _saria_sign_event(builder):
    for table in (keys.EVENT_TABLE, keys.ANALYZED_TABLE):
        rows = builder.placement(table)
        if any(r["__RowId"] == SIGN_EVENT for r in rows):
            continue
        row = copy.deepcopy(next(r for r in rows if r["__RowId"] == SIGN_EVENT_TEMPLATE))
        row["__RowId"] = SIGN_EVENT
        if "EntryPointName" in row:
            row["EntryPointName"] = SIGN_ENTRY
        rows.append(row)
        rows.sort(key=lambda r: r["__RowId"])


def build(game, builder, settings, saria_item=None, saria_flag=None):
    flows = {}

    def flow(name):
        if name not in flows:
            flows[name] = _read(builder, name)
        return flows[name].flowchart

    _potion_shop(flow(POTION_FLOW))
    _bed_any_time(flow(BED_FLOW))
    _saria_sign(builder, game)
    _saria_sign_flow(flow(SIGN_FLOW))
    _saria_sign_event(builder)
    if settings.skip_saria_gift and saria_item:
        entries = _saria_gift(flow(GIFT_FLOW), game, saria_item, saria_flag)
        _list_subflow(builder, GIFT_FLOW, entries, "GetPouchContent")
    if settings.skip_owls:
        for name, scenes in OWL_CUTS.items():
            for scene in scenes:
                _drop_transition(flow(name), scene)
        for name, scenes in OWL_FADE_IN.items():
            for scene in scenes:
                _transition(flow(name), scene).data.params.data["FadeInTypeEventEnd"] = 0
    for name, f in flows.items():
        builder.put(_path(name), _write(f))
    triggers = {}
    if settings.skip_owls:
        triggers.update(OWL_TRIGGERS)
    if settings.skip_tutorials:
        for stem, names in TUTORIAL_TRIGGERS.items():
            triggers[stem] = triggers.get(stem, set()) | names
    _hide_triggers(builder, game, triggers)
    return {f"HavePlayedEvent.{scene}": True for scene in OWL_PLAYED} if settings.skip_owls else {}
