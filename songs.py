import io
import struct

import evfl
from evfl.container import Container
from evfl.event import ActionEvent, SubFlowEvent
from evfl.util import make_index

import bfres
import bntx
import cosmetics

SPOTS = {
    "Saria": {"song": "Item_Melody_SariaSong", "type": 2, "event": "SariasSong",
              "rule": "C_SFM & ZeldasLetter", "where": "Saria in Sacred Forest Meadow"},
    "Epona": {"song": "Item_Melody_EponaSong", "type": 1, "event": "EponasSong",
              "rule": "C_Field & ZeldasLetter & Ocarina", "where": "Malon at Lon Lon Ranch"},
    "Storm": {"song": "Item_Melody_StormSong", "type": 5, "event": "SongOfStorms",
              "rule": "A_Kak & Ocarina", "where": "the Windmill in Kakariko"},
    "Sun": {"song": "Item_Melody_SunSong", "type": 3, "event": "SunsSong",
            "rule": "(C_Graveyard | A_Graveyard) & Lullaby", "where": "the Royal Family's Tomb"},
    "Forest": {"song": "Item_Melody_ForestMinuet", "type": 6, "event": "MinuetOfForest",
               "rule": "A_LW & Saria", "where": "Sheik in Sacred Forest Meadow"},
    "Fire": {"song": "Item_Melody_FireBolero", "type": 7, "event": "BoleroOfFire",
             "rule": "A_DMCUpper | (A_GCDarunia & Tunic_Goron)", "where": "Sheik in Death Mountain Crater"},
    "Water": {"song": "Item_Melody_WaterSerenade", "type": 8, "event": "SerenadeOfWater",
              "rule": "A_ZF & Bottle", "where": "Sheik in the Ice Cavern"},
    "Shadow": {"song": "Item_Melody_ShadowNocturne", "type": 10, "event": "NocturneOfShadow",
               "rule": "A_Kak & ForestMedallion & FireMedallion & WaterMedallion",
               "where": "Sheik in Kakariko Village"},
    "Spilit": {"song": "Item_Melody_SpiritRequiem", "type": 9, "event": "RequiemOfSpirit",
               "rule": "A_Wasteland & LensUse", "where": "Sheik at the Desert Colossus"},
    "Shine": {"song": "Item_Melody_LightPrelude", "type": 11, "event": "PreludeOfLight",
              "rule": "adult & ForestMedallion", "where": "Sheik in the Temple of Time"},
}
SONG_NAMES = {
    "Item_Melody_SariaSong": "Saria's Song", "Item_Melody_EponaSong": "Epona's Song",
    "Item_Melody_StormSong": "Song of Storms", "Item_Melody_SunSong": "Sun's Song",
    "Item_Melody_ForestMinuet": "Minuet of Forest", "Item_Melody_FireBolero": "Bolero of Fire",
    "Item_Melody_WaterSerenade": "Serenade of Water", "Item_Melody_ShadowNocturne": "Nocturne of Shadow",
    "Item_Melody_SpiritRequiem": "Requiem of Spirit", "Item_Melody_LightPrelude": "Prelude of Light",
}
BY_SONG = {spot["song"]: spot for spot in SPOTS.values()}
GIFTS = {
    "Saria": ("SacredForestMeadow", "Dm_MelodyGet_Saria", "Event109", "SacredForestMeadow_Field_MelodyGet_Saria"),
    "Epona": ("LonLonRanch", "Dm_MelodyGet_Epona", "Event11", None),
    "Storm": ("KakarikoVillage", "Dm_MelodyGet_Storm", "Event29", None),
    "Sun": ("Graveyard", "Dm_MelodyGet_Sun_03", "Event34", None),
    "Forest": ("SacredForestMeadow", "Dm_MelodyGet_Forest", "Event22", "ForestTemple_SageOfForest_MelodyGet"),
    "Fire": ("DeathMountainCrater", "Dm_MelodyGet_Fire", "Event192", "SageOfFire_MelodyGetFire"),
    "Water": ("IceCavern", "Dm_MelodyGet_Water", "Event29", "SageOfWater_MelodyGet_Water"),
    "Shadow": ("KakarikoVillage", "Dm_MelodyGet_Shadow", "Event21", None),
    "Spilit": ("DesertColossus", "Dm_MelodyGet_Spilit", "Event17", "Dm_MelodyGet_Spilit"),
    "Shine": ("TimeTemple", "Dm_MelodyGet_Shine", "Event53", None),
}
LESSON_FLOW = "Dm_SY_Ocarina"
LESSON_PREFIX = "LearningOcarina"
SONG_FLAG = "IsGet.Item_Melody_"
NOTE_INFO = "Item_Ocarina_Fairy"
NOTE_MODEL = f"Model/{NOTE_INFO}.{NOTE_INFO}.bfres.zs"
NOTE_TEXTURE = "Mt_Item_Ocarina_Fairy_Alb.00"
NOTE_SCALE = 1.6
NOTE_CLAY = ((36, 30), (140, 111, 68))
NOTE_COLORS = {
    "Item_Melody_SariaSong": (0x30, 0xD0, 0xB0), "Item_Melody_EponaSong": (0xF0, 0x80, 0xB0),
    "Item_Melody_StormSong": (0x60, 0x68, 0x78), "Item_Melody_SunSong": (0xF8, 0xF0, 0xD8),
    "Item_Melody_ForestMinuet": (0x28, 0xA8, 0x38), "Item_Melody_FireBolero": (0xD0, 0x28, 0x18),
    "Item_Melody_WaterSerenade": (0x20, 0x60, 0xE0), "Item_Melody_ShadowNocturne": (0x80, 0x30, 0xC0),
    "Item_Melody_SpiritRequiem": (0xF0, 0x80, 0x20), "Item_Melody_LightPrelude": (0xF8, 0xD8, 0x30),
}
HALF4 = 0x1505


def items():
    return [spot["song"] for spot in SPOTS.values()]


def note_model(song):
    return f"Item_Ocarina_Song{items().index(song)}"


def note_texture(song):
    return f"{NOTE_TEXTURE[:-2]}{items().index(song) + 2:02d}"


def note_looks():
    return {song: {"fmdb": note_model(song), "scale": NOTE_SCALE} for song in items()}


def notes(game, builder, wanted):
    for song in sorted(set(wanted) & set(BY_SONG)):
        builder.put_new(f"Model/{NOTE_INFO}.{note_model(song)}.bfres.zs", _note_model(game, song), NOTE_MODEL)
        builder.put_new(f"Tex/{note_texture(song)}.bntx.zs", _note_texture(game, song), f"Tex/{NOTE_TEXTURE}.bntx.zs")


def _note_model(game, song):
    name = note_model(song)
    d = _rename(game.read(NOTE_MODEL), {NOTE_INFO: name, f"{NOTE_INFO}.{NOTE_INFO}": f"{NOTE_INFO}.{name}",
                                        NOTE_TEXTURE: note_texture(song)})
    _rekey(d, struct.unpack_from("<Q", d, 0x30)[0], name)
    _scale(d, NOTE_SCALE)
    return bytes(d)


def _note_texture(game, song):
    name = note_texture(song)
    d = _rename(game.read(f"Tex/{NOTE_TEXTURE}.bntx.zs"), {NOTE_TEXTURE: name})
    _rekey(d, d.find(b"_DIC"), name)
    texture = bntx.Texture(d)
    texture.recolor(cosmetics.hue_shift_fn(*NOTE_CLAY, NOTE_COLORS[song]))
    return texture.dumps()


def _rename(data, names):
    d = bytearray(data)
    for old, new in names.items():
        a, b = old.encode(), new.encode()
        if len(a) != len(b):
            raise ValueError(f"{new} must be the same length as {old}")
        needle = struct.pack("<H", len(a)) + a + b"\0"
        at = d.find(needle)
        if at < 0:
            raise ValueError(f"{old} is not in the file")
        while at >= 0:
            d[at + 2:at + 2 + len(b)] = b
            at = d.find(needle, at + 1)
    return d


def _rekey(d, dic, key):
    if struct.unpack_from("<i", d, dic + 4)[0] != 1:
        raise ValueError(f"expected a single entry dictionary for {key}")
    raw = key.encode()
    ref = next(n for n in range(len(raw) * 8) if (raw[len(raw) - 1 - (n >> 3)] >> (n & 7)) & 1)
    struct.pack_into("<IHH", d, dic + 24, ref, 0, 1)


def _scale(d, k):
    for shape in bfres.shapes(d):
        fmt, off = shape["attrs"]["_p0"]
        if fmt != HALF4:
            raise ValueError(f"unexpected position format {fmt:#x} in {shape['name']}")
        for j in range(shape["count"]):
            at = shape["start"] + j * shape["stride"] + off
            x, y, z, w = struct.unpack_from("<4e", d, at)
            struct.pack_into("<4e", d, at, x * k, y * k, z * k, w)
        boxes = struct.unpack_from("<Q", d, shape["fshp"] + 0x38)[0]
        for i in range(sum(1 + struct.unpack_from("<H", d, lod["offset"] + 0x34)[0] for lod in shape["lods"])):
            at = boxes + 24 * i
            struct.pack_into("<6f", d, at, *(v * k for v in struct.unpack_from("<6f", d, at)))
        spheres = struct.unpack_from("<Q", d, shape["fshp"] + 0x40)[0]
        for i in range(len(shape["lods"])):
            at = spheres + 16 * i
            struct.pack_into("<4f", d, at, *(v * k for v in struct.unpack_from("<4f", d, at)))


def tokens():
    return {spot["song"]: spot["event"] for spot in SPOTS.values()}


def gift_npcs():
    out = []
    for spot, (area, flow, event, _) in GIFTS.items():
        out.append({"id": f"Song{spot}", "name": f"Song from {SPOTS[spot]['where']}", "area": area,
                    "item": SPOTS[spot]["song"], "flow": flow, "events": {event: ["ActorName"]},
                    "rule": SPOTS[spot]["rule"], "accepts": "pouch"})
    return out


def marker_actors():
    return {f"Song{spot}": (marker, area) for spot, (area, _, _, marker) in GIFTS.items() if marker}


def _is_lesson(ev):
    d = ev.data
    if isinstance(d, SubFlowEvent):
        return d.res_flowchart_name == LESSON_FLOW and d.entry_point_name.startswith(LESSON_PREFIX)
    if isinstance(d, ActionEvent) and d.params is not None:
        return str(d.params.data.get("GameDataName", "")).startswith(SONG_FLAG) and \
            d.actor_action.v.v == "EventTriggerSetGameDataBool"
    return False


def strip_lessons(game, builder):
    import skips
    for spot in SPOTS:
        for path in game.glob(f"Event/EventFlow/Dm_MelodyGet_{spot}*.bfevfl.zs"):
            f = evfl.EventFlow()
            f.read(builder.current(path))
            fc = f.flowchart
            changed = False
            for ev in [e for e in fc.events if _is_lesson(e)]:
                if ev.data.nxt.v is not None:
                    skips._redirect(fc, ev, ev.data.nxt.v)
                else:
                    wait = Container()
                    wait.data.update({"Frames": 1, "IsWaitEnd": True})
                    ev.data = _wait_like(fc, wait) or ev.data
                changed = True
            if changed:
                out = io.BytesIO()
                f.write(out)
                builder.put(path, out.getvalue())


def _wait_like(fc, params):
    for ev in fc.events:
        d = ev.data
        if isinstance(d, ActionEvent) and d.actor_action.v.v == "EventWait":
            new = ActionEvent()
            new.actor = d.actor
            new.actor_action = d.actor_action
            new.params = params
            new.nxt = make_index(None)
            return new
    return None


def shuffle(rng):
    songs = [spot["song"] for spot in SPOTS.values()]
    rng.shuffle(songs)
    return dict(zip(SPOTS, songs))


def event_rules(mapping):
    return {BY_SONG[song]["event"]: SPOTS[spot]["rule"] for spot, song in mapping.items()}


def _swap(params, old, new):
    for key, value in list(params.data.items()):
        raw = value.v if hasattr(value, "v") else value
        text = str(raw)
        if key == "MelodyType" and text == str(old["type"]):
            replacement = type(raw)(new["type"]) if not isinstance(raw, str) else str(new["type"])
        elif key in ("ActorName", "GameDataName") and old["song"] in text:
            replacement = text.replace(old["song"], new["song"])
        else:
            continue
        if hasattr(value, "v"):
            value.v = replacement
        else:
            params.data[key] = replacement


def build(game, mapping):
    files = {}
    for spot, song in mapping.items():
        old, new = SPOTS[spot], BY_SONG[song]
        if old is new:
            continue
        for path in game.glob(f"Event/EventFlow/Dm_MelodyGet_{spot}*.bfevfl.zs"):
            f = evfl.EventFlow()
            f.read(game.read(path))
            for event in f.flowchart.events:
                params = getattr(event.data, "params", None)
                if params is not None:
                    _swap(params, old, new)
            out = io.BytesIO()
            f.write(out)
            files[path] = out.getvalue()
    return files
