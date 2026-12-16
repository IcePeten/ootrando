import copy
import math
import struct

import evfl
import numpy as np
from evfl.common import Argument
from evfl.container import Container
from evfl.event import ActionEvent, Event, ForkEvent, JoinEvent, SubFlowEvent, SwitchEvent
from evfl.util import make_index, make_rindex

import keys
import pickups

GET_FLOW = "Event/EventFlow/GetPouchContent.bfevfl.zs"
PICKUP_FLOW = "Event/EventFlow/Dm_SY_Get.bfevfl.zs"
GIFT_FLOW = "Event/EventFlow/Dm_SY_GetInEvent.bfevfl.zs"
GIFT_SHOW = "Item_Position"
GIFT_RAISE = "GetInEvent_Animation"
GIFT_POSES = ("DemoGet", "DemoGet_Smile")
NAMED_ENTRIES = ((GET_FLOW, ("GetPouchContent", "DisplayGetByActorName")), (GIFT_FLOW, (GIFT_RAISE, GIFT_SHOW)))
WINDOW_FLOWS = (GIFT_FLOW, "Event/EventFlow/SubEvent_AllBossBattle.bfevfl.zs")
ITEM_ARG = "ActorName"
AS_FLOW = "Event/EventFlow/Dm_SY_TreasureboxSmall.bfevfl.zs"
JINGLE_FLOW = "Event/EventFlow/DmF_SY_GameOver.bfevfl.zs"
JINGLE = "BGM_GameOver"
JINGLE_STOP_FLOW = "Event/EventFlow/SageOfSpirit.bfevfl.zs"
JINGLE_FRAMES = 52
JINGLE_FADE = 0.25
CHEST_FLOWS = ("Event/EventFlow/Dm_SY_TreasureboxSmall.bfevfl.zs", "Event/EventFlow/Dm_SY_Treasurebox.bfevfl.zs")
HOLD_POSES = ("DemoGetLoop", "DemoGetLoop_Smile")
HELD_ACTION = "EventTriggerModelBindForItemGetDemo"
NAME_SETTLE_FRAMES = 2
TARGET = "UI_MessageTargetActorName"
GRIMACE = "FaceDown"
FACE_ANIMS = ("Model/Player_Child_01_Animation.anim.bfres.zs", "Model/Player_Adult_01_Animation.anim.bfres.zs")
FROWN = 2.0
SQUINT = 0.5
LOOPING = 0x04
FULL_BASE = 0x38
DONOR = "Face_Talk_Angry"
FSKA_SIZE = 0x50
SCOWL_FRAMES = 18
SCOWL_STEPS = 9
HOLD_FRAMES = 30000
PACKED = 0x4000
TARGET_TO_BASE = {4: 0, 8: 1, 12: 2, 16: 7, 20: 8, 24: 9, 32: 3, 36: 4, 40: 5, 44: 6}


def _is_rupoor(game, fc, yes, no):
    data = keys._data_actor(game, fc)
    ev = Event()
    ev.data = SwitchEvent()
    ev.data.actor = make_rindex(data)
    ev.data.actor_query = make_rindex(keys._find_query(data, "EventQueryIsGameDataString64"))
    params = Container()
    params.data.update({"GameDataName": TARGET, "Index": -1, "Value": pickups.RUPOOR})
    ev.data.params = params
    ev.data.cases = {0: make_index(yes), 1: make_index(no)}
    return ev


def _actor(fc, name):
    return next(a for a in fc.actors if str(a.identifier) == name)


def _add(fc, prefix, events):
    for n, ev in enumerate(events):
        ev.name = f"{prefix}_{n}"
        fc.events.append(ev)
    return events[0]


def _penalty(game, builder):
    f = evfl.EventFlow()
    f.read(builder.current(GET_FLOW))
    fc = f.flowchart
    pouch = _actor(fc, "PouchSystemActor")
    ui = _actor(fc, "UISystemActor")

    def ui_action(name, params, nxt):
        container = Container()
        container.data.update(params)
        return keys._action(ui, keys._find_action(ui, name), container, nxt)

    entry = next(e for e in fc.entry_points if e.name == "OpenGetWindow")
    start = entry.main_event.v
    params = Container()
    params.data["Value"] = -pickups.RUPOOR_COST
    pay = keys._action(pouch, keys._find_action(pouch, "EventTriggerIncreaseRupee"), params, start)
    show = ui_action("EventOpenRupeeDisplay", {"IsNeedMaxNum": False, "IsWaitChoiceBtnIn": False,
                                               "IsWaitEnd": True, "IsWaitOpenAnim": True}, pay)
    entry.main_event = make_index(_add(fc, "Rando_Rupoor_Pay", [_is_rupoor(game, fc, show, start), show, pay]))

    end = next(e for e in fc.entry_points if e.name == "OpenGetWindow_End")
    finish = end.main_event.v
    close = ui_action("EventCloseRupeeDisplay", {"IsWaitEnd": True}, finish)
    settle = ui_action("EventWaitStableNumDisplay", {"IsWaitEnd": True}, close)
    end.main_event = make_index(_add(fc, "Rando_Rupoor_Paid", [_is_rupoor(game, fc, settle, finish), settle, close]))
    builder.put(GET_FLOW, keys._write(f))


def _play_as(template, player, play, command, wait, all_slot, nxt):
    params = copy.deepcopy(template)
    params.data.update({"ASCommand": command, "IsWaitEnd": wait, "IsAllSlot": all_slot, "UseAnmDriven": False,
                        "KeepOneTimeAnm": False})
    return keys._action(player, play, params, nxt)


def _name_at(data, ptr):
    if not 0 < ptr < len(data) - 2:
        return None
    n = struct.unpack_from("<H", data, ptr)[0]
    return bytes(data[ptr + 2:ptr + 2 + n])


def _fska(data, name):
    want = name.encode()
    p = data.find(b"FSKA")
    while p >= 0:
        if _name_at(data, struct.unpack_from("<Q", data, p + 8)[0]) == want:
            return p
        p = data.find(b"FSKA", p + 4)
    raise ValueError(f"animation {name} not found")


def _bases(data, fska):
    table = struct.unpack_from("<Q", data, fska + 0x28)[0]
    count = struct.unpack_from("<H", data, fska + 0x4C)[0]
    bones = {}
    for i in range(count):
        o = table + i * 0x38
        name = _name_at(data, struct.unpack_from("<Q", data, o)[0]).decode()
        base = struct.unpack_from("<Q", data, o + 0x10)[0]
        flags = struct.unpack_from("<I", data, o + 0x28)[0]
        bones[name] = (base, flags & FULL_BASE == FULL_BASE and data[o + 0x2E] == 0)
    return bones


def _quat(x, y, z):
    cx, sx = math.cos(x / 2), math.sin(x / 2)
    cy, sy = math.cos(y / 2), math.sin(y / 2)
    cz, sz = math.cos(z / 2), math.sin(z / 2)
    return (cx * cy * cz + sx * sy * sz, sx * cy * cz - cx * sy * sz,
            cx * sy * cz + sx * cy * sz, cx * cy * sz - sx * sy * cz)


def _euler(q):
    w, x, y, z = q
    return (math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)),
            math.asin(max(-1.0, min(1.0, 2 * (w * y - z * x)))),
            math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))


def _mul(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw)


def _pow(q, t):
    w, x, y, z = q if q[0] >= 0 else tuple(-c for c in q)
    angle = 2 * math.acos(min(1.0, w))
    s = math.sqrt(max(0.0, 1 - w * w))
    if s < 1e-9:
        return (1.0, 0.0, 0.0, 0.0)
    half = angle * t / 2
    return (math.cos(half),) + tuple(c / s * math.sin(half) for c in (x, y, z))


def _push(now, hi, lo, scale):
    inv = (lo[0], -lo[1], -lo[2], -lo[3])
    return _euler(_mul(_pow(_mul(hi, inv), scale), now))


def _frown(game, builder):
    for path in FACE_ANIMS:
        data = bytearray(builder.current(path))
        down = _fska(data, "Face_Down")
        if not data[down + 4] & LOOPING:
            raise ValueError(f"{path}: Face_Down is not looping")
        poses = {name: _bases(data, _fska(data, name)) for name in ("Face_Down", "Face_Battle", "Face_Default")}
        for bone, (base, static) in poses["Face_Down"].items():
            if bone.startswith("Eyebrow"):
                source, scale = ("Face_Battle", "Face_Default"), FROWN
            elif bone.startswith("Eyelid_Up"):
                source, scale = ("Face_Down", "Face_Default"), SQUINT
            else:
                continue
            refs = [poses[name].get(bone) for name in source]
            if not static or not all(r and r[1] for r in refs):
                raise ValueError(f"{path}: {bone} is not a static pose")
            now = list(struct.unpack_from("<10f", data, base))
            hi, lo = (struct.unpack_from("<10f", data, r[0]) for r in refs)
            now[3:6] = _push(_quat(*now[3:6]), _quat(*hi[3:6]), _quat(*lo[3:6]), scale)
            for k in (7, 8, 9):
                now[k] += scale * (hi[k] - lo[k])
            struct.pack_into("<10f", data, base, *now)
        builder.put(path, bytes(data))


def _miss(rot, want):
    q = _mul(_quat(*rot), (want[0], -want[1], -want[2], -want[3]))
    return q[1:] if q[0] >= 0 else tuple(-c for c in q[1:])


def _fit_rotation(rot, free, want):
    rot = list(rot)
    for _ in range(12):
        miss = _miss(rot, want)
        if max(map(abs, miss)) < 1e-7:
            break
        jac = []
        for i in free:
            nudged = list(rot)
            nudged[i] += 1e-5
            jac.append([(n - m) / 1e-5 for n, m in zip(_miss(nudged, want), miss)])
        jtj = np.array([[sum(p * q for p, q in zip(ja, jb)) for jb in jac] for ja in jac])
        jtr = np.array([sum(p * q for p, q in zip(ja, miss)) for ja in jac])
        step = np.linalg.lstsq(jtj + 1e-9 * np.eye(len(free)), -jtr, rcond=None)[0]
        for i, d in zip(free, step):
            rot[i] += float(max(-0.2, min(0.2, d)))
    return rot


def _scowl_path(a, b, free):
    qa = _quat(*a[3:6])
    qb = _quat(*b[3:6])
    if sum(p * q for p, q in zip(qa, qb)) < 0:
        qb = tuple(-c for c in qb)
    turn = _mul(qb, (qa[0], -qa[1], -qa[2], -qa[3]))
    fixed = [b[i] if i - 3 not in free else a[i] for i in range(3, 6)]
    per_frame = 8
    table = []
    rot = _fit_rotation(fixed, free, qa)
    for s in range(SCOWL_FRAMES * per_frame + 1):
        x = s / (SCOWL_FRAMES * per_frame)
        u = x * x * (3 - 2 * x)
        rot = _fit_rotation(rot, free, _mul(_pow(turn, u), qa))
        pose = [p + (q - p) * u for p, q in zip(a, b)]
        pose[3:6] = rot
        table.append(pose)

    def at(frame):
        pos = min(max(frame, 0.0), float(SCOWL_FRAMES)) * per_frame
        i = min(int(pos), len(table) - 2)
        t = pos - i
        return [p + (q - p) * t for p, q in zip(table[i], table[i + 1])]
    return at


def _quantize(values, top):
    lo, hi = min(values), max(values)
    step = (hi - lo) / top
    if not step:
        return 0.0, lo, [0] * len(values)
    if lo < 0 < hi:
        zero = round(-lo / step)
        lo = -zero * step
    return step, lo, [min(top, max(0, round((v - lo) / step))) for v in values]


def _write_packed(data, c, path, index):
    frames_at, keys_at = struct.unpack_from("<QQ", data, c)
    flags, count = struct.unpack_from("<HH", data, c + 0x10)
    if not flags & PACKED or flags & 0x400 or flags & 3 != 2 or (flags >> 4) & 0xF or (flags >> 2) & 3 not in (1, 2):
        raise ValueError(f"curve at {c:#x} has unsupported flags {flags:#x}")
    steps = min(count - 1, SCOWL_STEPS)
    frames = [round(SCOWL_FRAMES * j / steps) for j in range(steps + 1)]
    frames += [SCOWL_FRAMES + j for j in range(1, count - steps)]
    values = [path(f)[index] for f in frames]
    slopes = [(path(f + 0.25)[index] - path(f - 0.25)[index]) / 0.5 if 0 < f < SCOWL_FRAMES else 0.0
              for f in frames]
    top = 0xFFFF if (flags >> 2) & 3 == 1 else 0xFF
    vstep, vlo, vq = _quantize(values, top)
    sstep, slo, sq = _quantize(slopes, top)
    keys = [x for pair in zip(vq, sq) for x in pair]
    struct.pack_into(f"<{count}B", data, frames_at, *frames)
    struct.pack_into("<2f", data, keys_at, sstep, slo)
    struct.pack_into(f"<{2 * count}{'H' if top == 0xFFFF else 'B'}", data, keys_at + 8, *keys)
    struct.pack_into("<2f", data, c + 0x18, 0.0, float(frames[-1]))
    struct.pack_into("<2f", data, c + 0x24, vstep, vlo)


def _animate_scowl(game, builder):
    for path in FACE_ANIMS:
        data = bytearray(builder.current(path))
        down, donor = _fska(data, "Face_Down"), _fska(data, DONOR)
        neutral = {bone: struct.unpack_from("<10f", data, base)
                   for bone, (base, static) in _bases(data, _fska(data, "Face_Default")).items() if static}
        scowl = {bone: struct.unpack_from("<10f", data, base)
                 for bone, (base, static) in _bases(data, down).items() if static}
        for lo, hi in ((0, 8), (0x10, FSKA_SIZE)):
            a, b = data[down + lo:down + hi], data[donor + lo:donor + hi]
            data[down + lo:down + hi], data[donor + lo:donor + hi] = b, a
        data[down + 4] |= LOOPING
        struct.pack_into("<i", data, down + 0x40, HOLD_FRAMES)
        table = struct.unpack_from("<Q", data, down + 0x28)[0]
        for i in range(struct.unpack_from("<H", data, down + 0x4C)[0]):
            o = table + i * 0x38
            bone = _name_at(data, struct.unpack_from("<Q", data, o)[0]).decode()
            curves, base = struct.unpack_from("<QQ", data, o + 8)
            flags = struct.unpack_from("<I", data, o + 0x28)[0]
            if bone not in scowl:
                raise ValueError(f"{path}: Face_Down has no static pose for {bone}")
            target = scowl[bone]
            at = base
            for bit, first, size in ((0x08, 0, 3), (0x10, 3, 4), (0x20, 7, 3)):
                if flags & bit:
                    struct.pack_into(f"<{size}f", data, at, *target[first:first + size])
                    at += size * 4
            if not data[o + 0x2E]:
                continue
            channels = [TARGET_TO_BASE[struct.unpack_from("<I", data, curves + k * 0x30 + 0x14)[0]]
                        for k in range(data[o + 0x2E])]
            path_of = _scowl_path(neutral.get(bone, target), target, [i - 3 for i in channels if 3 <= i <= 5])
            for k, index in enumerate(channels):
                _write_packed(data, curves + k * 0x30, path_of, index)
        builder.put(path, bytes(data))


def _reaction(game, builder):
    src = evfl.EventFlow()
    src.read(game.read(AS_FLOW))
    template = next(ev.data.params for ev in src.flowchart.events if isinstance(ev.data, ActionEvent)
                    and ev.data.actor_action.v.v == "EventPlayerPlayASForFlowchart")
    f = evfl.EventFlow()
    f.read(builder.current(PICKUP_FLOW))
    fc = f.flowchart
    player = _actor(fc, "Player_Event")
    play = keys._find_action(player, "EventPlayerPlayASForFlowchart")
    hold = next(ev for ev in fc.events if isinstance(ev.data, SubFlowEvent)
                and ev.data.entry_point_name == "GetAnimationAction")
    held = hold.data.nxt.v
    if held is None:
        wait = next(ev for ev in fc.events if isinstance(ev.data, ActionEvent)
                    and ev.data.actor_action.v.v == "EventWait")
        params = copy.deepcopy(wait.data.params)
        params.data["Frames"] = 1
        held = _add(fc, "Rando_Rupoor_Held", [keys._action(wait.data.actor.v, wait.data.actor_action.v, params)])
    scowl = _play_as(template, player, play, GRIMACE, False, False, held)
    hold.data.nxt = make_index(_add(fc, "Rando_Rupoor_Grimace", [_is_rupoor(game, fc, scowl, held), scowl]))
    builder.put(PICKUP_FLOW, keys._write(f))


def _templates(game):
    src = evfl.EventFlow()
    src.read(game.read(JINGLE_FLOW))
    start = next(ev.data.params for ev in src.flowchart.events if isinstance(ev.data, ActionEvent)
                 and ev.data.actor_action.v.v == "EventTriggerStartBgmSimple")
    src = evfl.EventFlow()
    src.read(game.read(JINGLE_STOP_FLOW))
    stop = next(ev.data.params for ev in src.flowchart.events if isinstance(ev.data, ActionEvent)
                and ev.data.actor_action.v.v == "EventTriggerSoundStopBgmWithFade")
    src = evfl.EventFlow()
    src.read(game.read(PICKUP_FLOW))
    own = next(ev.data.params for ev in src.flowchart.events if isinstance(ev.data, ActionEvent)
               and ev.data.actor_action.v.v == "EventTriggerSetOwnNameToMessage")
    wait = next(ev.data.params for ev in src.flowchart.events if isinstance(ev.data, ActionEvent)
                and ev.data.actor_action.v.v == "EventWait")
    src = evfl.EventFlow()
    src.read(game.read(AS_FLOW))
    play = next(ev.data.params for ev in src.flowchart.events if isinstance(ev.data, ActionEvent)
                and ev.data.actor_action.v.v == "EventPlayerPlayASForFlowchart")
    return {"start": start, "stop": stop, "own": own, "wait": wait, "play": play}


def _redirect(fc, target, new, skip):
    skip = {id(ev) for ev in skip}
    for ev in fc.events:
        if id(ev) in skip:
            continue
        d = ev.data
        if isinstance(getattr(d, "cases", None), dict):
            for k, v in list(d.cases.items()):
                if v.v is target:
                    d.cases[k] = make_index(new)
        elif isinstance(d, ForkEvent):
            d.forks = [make_index(new) if b.v is target else b for b in d.forks]
        nxt = getattr(d, "nxt", None)
        if nxt is not None and nxt.v is target:
            d.nxt = make_index(new)
    for ep in fc.entry_points:
        if ep.main_event.v is target:
            ep.main_event = make_index(new)


def _wait(fc, t, frames, nxt=None):
    actor = next((ev.data.actor.v for ev in fc.events if isinstance(ev.data, ActionEvent)
                  and ev.data.actor_action.v.v == "EventWait"), None) or _actor(fc, "EventSystemActor")
    params = copy.deepcopy(t["wait"])
    params.data["Frames"] = frames
    return keys._action(actor, keys._find_action(actor, "EventWait"), params, nxt)


def _sad_jingle(game, fc, t, fanfare, prefix, keep_going=False):
    sound = _actor(fc, "SoundSystemActor")
    params = copy.deepcopy(t["start"])
    params.data["BGMName"] = JINGLE
    stop_params = copy.deepcopy(t["stop"])
    stop_params.data.update({"BGMName": JINGLE, "FadeTime": JINGLE_FADE})
    cut = keys._action(sound, keys._find_action(sound, "EventTriggerSoundStopBgmWithFade"), stop_params)
    hold = _wait(fc, t, JINGLE_FRAMES, cut)
    sad = keys._action(sound, keys._find_action(sound, "EventTriggerStartBgmSimple"), params, hold)
    rest = fanfare.data.nxt.v
    if not keep_going or rest is None:
        return _add(fc, prefix, [_is_rupoor(game, fc, sad, fanfare), sad, hold, cut])
    join = Event()
    join.data = JoinEvent()
    split = Event()
    split.data = ForkEvent()
    split.data.forks = [make_index(sad), make_index(rest)]
    split.data.join = make_index(join)
    return _add(fc, prefix, [_is_rupoor(game, fc, split, fanfare), split, sad, hold, cut, join])


def _jingle(game, builder, t):
    f = evfl.EventFlow()
    f.read(builder.current(PICKUP_FLOW))
    fc = f.flowchart
    fanfares = [ev for ev in fc.events if isinstance(ev.data, ActionEvent)
                and ev.data.actor_action.v.v == "EventTriggerSoundStartFanfare"]
    for n, fanfare in enumerate(fanfares):
        check = _sad_jingle(game, fc, t, fanfare, f"Rando_Rupoor_Jingle{n}")
        _redirect(fc, fanfare, check, [check])
    builder.put(PICKUP_FLOW, keys._write(f))


def _reachable(start):
    seen, stack, out = set(), [start], []
    while stack:
        ev = stack.pop()
        if ev is None or id(ev) in seen:
            continue
        seen.add(id(ev))
        out.append(ev)
        d = ev.data
        refs = [getattr(d, "nxt", None), getattr(d, "join", None), *(getattr(d, "forks", None) or [])]
        refs += list((getattr(d, "cases", None) or {}).values())
        stack.extend(r.v for r in refs if r is not None)
    return out


def _item_arg(start):
    for ev in _reachable(start):
        params = getattr(ev.data, "params", None)
        for key in ("Actor", "ActorName"):
            value = params.data.get(key) if params is not None else None
            if isinstance(value, Argument) and str(value) == ITEM_ARG:
                return value
    raise ValueError(f"no {ITEM_ARG} argument reachable from {start.name}")


def _set_target(game, fc, value, nxt):
    data = keys._data_actor(game, fc)
    params = Container()
    params.data.update({"GameDataName": TARGET, "Index": -1, "Value": copy.deepcopy(value)})
    return keys._action(data, keys._find_action(data, "EventTriggerSetGameDataString64"), params, nxt)


def target_names(game, builder):
    f = evfl.EventFlow()
    f.read(builder.current(PICKUP_FLOW))
    fc = f.flowchart
    guest = _actor(fc, "PouchContentGuestPerformer")
    entry = next(e for e in fc.entry_points if e.name == "Dm_SY_Get")
    name = keys._action(guest, keys._find_action(guest, "EventTriggerSetOwnNameToMessage"),
                        copy.deepcopy(_templates(game)["own"]), entry.main_event.v)
    entry.main_event = make_index(_add(fc, "Rando_Rupoor_Name", [name]))
    builder.put(PICKUP_FLOW, keys._write(f))
    for path, names in NAMED_ENTRIES:
        f = evfl.EventFlow()
        f.read(builder.current(path))
        fc = f.flowchart
        for n, entry in enumerate(e for e in fc.entry_points if e.name in names):
            start = entry.main_event.v
            entry.main_event = make_index(_add(fc, f"Rando_Target{n}",
                                               [_set_target(game, fc, _item_arg(start), start)]))
        builder.put(path, keys._write(f))
    for path in WINDOW_FLOWS:
        f = evfl.EventFlow()
        f.read(builder.current(path))
        fc = f.flowchart
        for n, setup in enumerate(window_setups(fc)):
            named = _add(fc, f"Rando_WindowTarget{n}", [_set_target(game, fc, setup.data.params.data["Actor"], setup)])
            _redirect(fc, setup, named, [named])
        builder.put(path, keys._write(f))


def window_setups(fc):
    out = []
    for ev in fc.events:
        d = ev.data
        if not isinstance(d, ActionEvent) or d.actor_action.v.v != "EventTriggerSetForGetWindow" or d.nxt.v is None:
            continue
        nxt = d.nxt.v.data
        if isinstance(nxt, SubFlowEvent) and nxt.res_flowchart_name == "GetPouchContent" \
                and nxt.entry_point_name == "OpenGetWindow":
            out.append(ev)
    return out


def _gifts(game, builder, t):
    f = evfl.EventFlow()
    f.read(builder.current(GIFT_FLOW))
    fc = f.flowchart
    entries = {e.name: e.main_event.v for e in fc.entry_points}
    player = _actor(fc, "Player_Event")
    play = keys._find_action(player, "EventPlayerPlayASForFlowchart")
    fanfares = [ev for ev in _reachable(entries[GIFT_SHOW]) if isinstance(ev.data, ActionEvent)
                and ev.data.actor_action.v.v == "EventTriggerSoundStartFanfare"]
    for n, fanfare in enumerate(fanfares):
        check = _sad_jingle(game, fc, t, fanfare, f"Rando_Rupoor_GiftJingle{n}", keep_going=True)
        _redirect(fc, fanfare, check, [check])
    poses = [ev for ev in _reachable(entries[GIFT_RAISE]) if isinstance(ev.data, ActionEvent)
             and ev.data.actor.v is player and ev.data.params
             and ev.data.params.data.get("ASCommand") in GIFT_POSES]
    for n, pose in enumerate(poses):
        after = pose.data.nxt.v or _add(fc, f"Rando_Rupoor_GiftHeld{n}", [_wait(fc, t, 1)])
        scowl = _play_as(t["play"], player, play, GRIMACE, False, False, after)
        pose.data.nxt = make_index(_add(fc, f"Rando_Rupoor_GiftGrimace{n}",
                                        [_is_rupoor(game, fc, scowl, after), scowl]))
    builder.put(GIFT_FLOW, keys._write(f))


def _chests(game, builder, t):
    for path in CHEST_FLOWS:
        f = evfl.EventFlow()
        f.read(builder.current(path))
        fc = f.flowchart
        guest = _actor(fc, "PouchContentGuestPerformer")
        set_name = keys._find_action(guest, "EventTriggerSetOwnNameToMessage")
        data = keys._data_actor(game, fc)
        set_string = keys._find_action(data, "EventTriggerSetGameDataString64")

        def name_from(source, nxt):
            settle = _wait(fc, t, NAME_SETTLE_FRAMES, nxt)
            own = keys._action(guest, set_name, copy.deepcopy(t["own"]), settle)
            params = Container()
            params.data.update({"GameDataName": TARGET, "Index": -1,
                                "Value": copy.deepcopy(source.data.params.data["ActorName"])})
            return [keys._action(data, set_string, params, own), own, settle]

        def held_after(event):
            seen = set()
            while event is not None and id(event) not in seen:
                seen.add(id(event))
                d = event.data
                if isinstance(d, ActionEvent) and d.actor_action.v.v == HELD_ACTION:
                    return event
                nxt = getattr(d, "nxt", None)
                event = nxt.v if nxt is not None else None
            return None

        player = _actor(fc, "Player_Event")
        play = keys._find_action(player, "EventPlayerPlayASForFlowchart")
        fanfares = [ev for ev in fc.events if isinstance(ev.data, ActionEvent)
                    and ev.data.actor_action.v.v == "EventTriggerSoundStartFanfare"]
        windows = [ev for ev in fc.events if isinstance(ev.data, SubFlowEvent)
                   and ev.data.res_flowchart_name == "GetPouchContent" and ev.data.entry_point_name == "DisplayGetByActorName"]
        poses = [ev for ev in fc.events if isinstance(ev.data, ActionEvent) and ev.data.actor.v is player
                 and ev.data.params and ev.data.params.data.get("ASCommand") in HOLD_POSES]
        for n, fanfare in enumerate(fanfares):
            held = held_after(fanfare.data.nxt.v)
            if held is not None:
                _redirect(fc, fanfare, fanfare.data.nxt.v, [])
                fanfare.data.nxt = make_index(held.data.nxt.v)
                check = _sad_jingle(game, fc, t, fanfare, f"Rando_Rupoor_ChestJingle{n}", keep_going=True)
                held.data.nxt = make_index(_add(fc, f"Rando_Rupoor_ChestName{n}", name_from(fanfare, check)))
            else:
                check = _sad_jingle(game, fc, t, fanfare, f"Rando_Rupoor_ChestJingle{n}", keep_going=True)
                chain = name_from(fanfare, check)
                _redirect(fc, fanfare, _add(fc, f"Rando_Rupoor_ChestName{n}", chain), [check, *chain])
        for n, window in enumerate(windows):
            chain = name_from(window, window)
            _redirect(fc, window, _add(fc, f"Rando_Rupoor_WindowName{n}", chain), chain)
        for n, pose in enumerate(poses):
            after = pose.data.nxt.v or _add(fc, f"Rando_Rupoor_ChestHeld{n}", [_wait(fc, t, 1)])
            scowl = _play_as(t["play"], player, play, GRIMACE, False, False, after)
            pose.data.nxt = make_index(_add(fc, f"Rando_Rupoor_ChestGrimace{n}",
                                            [_is_rupoor(game, fc, scowl, after), scowl]))
        builder.put(path, keys._write(f))


def flows(game, builder):
    t = _templates(game)
    _penalty(game, builder)
    _reaction(game, builder)
    _jingle(game, builder, t)
    _chests(game, builder, t)
    _gifts(game, builder, t)
    _frown(game, builder)
    _animate_scowl(game, builder)
