import pickle
import re
import struct
from pathlib import Path

import numpy as np
from numba import njit

import bars

RESOURCE = "Sound/Resource"
STREAM = f"{RESOURCE}/Stream"
VOICE_RESOURCE = "Voice/Resource"
NAVI_LANG = "USen"
RATE = 48000
STEPS = 20
LOW = [16000 + 100 * k for k in range(STEPS)]
HIGH = [18100 + 100 * k for k in range(STEPS)]
PAGES = 16
SINGLE = STEPS * STEPS - PAGES
TONE_SECONDS = 0.15
PAGE_SECONDS = 0.08
PAGE_GAP = 0.05
TONE_LEVEL = 0.12
SUSTAIN_LEVEL = 0.05
CACHE = Path(__file__).resolve().parent / "cache" / "controller_markers.pkl"
CUTSCENE = re.compile(r"(^|_)(Dm|Demo)_")
LOCALIZED = {
    "navi": (f"{STREAM}/NV_*_Custom_Navi_*.bwav", f"{RESOURCE}/NV_*_Custom_Navi.bars.zs",
             re.compile(r"NV_(\w+?)_Custom_Navi_(\w+)\.bwav$")),
    "message": (f"{VOICE_RESOURCE}/Stream/*_LayoutMsg-_MessageInGame_00--*.bwav",
                f"{VOICE_RESOURCE}/*_LayoutMsg-_MessageInGame_00*.bars.zs",
                re.compile(r"(\w+?)_LayoutMsg-_MessageInGame_00--(\w+)\.bwav$")),
}
SPOKEN = ("message",)


UI = (f"{RESOURCE}/UI_Static.Product.100.bars.zs", f"{RESOURCE}/UI_Static.Product.111.bars.zs")
BANKS = {
    "skulltula": (f"{RESOURCE}/Enemy_Skulltula_Gold.bars.zs", re.compile(r".")),
    "chest": (f"{RESOURCE}/Player.bars.zs", re.compile(r"OpenTreasureBox")),
    "chest_adult": (f"{RESOURCE}/Player_Adult.bars.zs", re.compile(r"OpenTreasureBox")),
    "fanfare": (f"{RESOURCE}/BGM_Static.bars.zs", re.compile(r"^BGM_(ItemGet_|HeartGet)")),
    "ocarina": (f"{RESOURCE}/Ocarina.bars.zs", re.compile(r"^(Ocarina_|ExampleMelody_)")),
    "heart": (UI, re.compile(r"^SE_Sys_(HeartMax_Up|PieceofHeart|PeaceOfHeart)")),
    "alert": (f"{RESOURCE}/Player.bars.zs", re.compile(r"^SE_Sys_HeartAlert")),
    "menu": (UI, re.compile(r"^(?!Dm_|SE_Sys_(HeartMax_Up|PieceofHeart|PeaceOfHeart)|.*Loop)")),
    "pickup": ((f"{RESOURCE}/Obj_Token_Gold.bars.zs", f"{RESOURCE}/Obj_RupeeToken_Silver.bars.zs",
                f"{RESOURCE}/Obj_Bottle_Letter.bars.zs"), re.compile(r"_Get\d")),
    "navi_se": (f"{RESOURCE}/Npc_Navi.bars.zs", re.compile(r"^SE_Navi_(Emote|LockOn|LockOff)")),
    "rupoor": (f"{RESOURCE}/BGM_Static.bars.zs", re.compile(r"^BGM_GameOver$")),
}
VOICES = {}
POSITIONAL = {"skulltula"}
SUSTAIN = {"ocarina"}
CUE_EVERY = 2.0
LIGHTS = [
    ("burning", "Player.bars", r"^SE_Player_Damage_(Scorching|ChemicalFire|HotStoneLava)"),
    ("burning", "Player_Adult.bars", r"^SE_Player_Adult_LavaDead"),
    ("dins_fire", "Player.bars", r"DinFire_(Charge|Shoot)"),
    ("nayrus_love", "Player.bars", r"NayruLove"),
    ("farores_wind", "Player.bars", r"FaroreWind_(Warp|Start)"),
    ("frozen", "Player.bars", r"^SE_Player_Damage_Frozen\d"),
    ("shock", "Player.bars", r"^SE_Player_Damage_ElectricShock"),
    ("hurt", "Player.bars", r"^SE_ReactionHit_PlDamage|^SE_Pl_InnerDamage|^SE_Player_FallDamage"),
    ("heal", "Player.bars", r"^SE_Pl_HeartRecover"),
    ("fire_arrow", "Obj_Arrow_Fire.bars", r"."),
    ("ice_arrow", "Item_Arrow_Ice.bars", r"."),
    ("light_arrow", "Item_Arrow_Light.bars", r"."),
    ("thunder", "EftLoc_BasicThunder_00.bars", r"Thunder"),
    ("thunder", "EftLoc_GanonCastleThunder_00.bars", r"Thunder"),
    ("thunder", "FieldEnvSound.bars", r"^SE_Env_ThunderStart"),
    ("rain", "FieldEnvSound.bars", r"^SE_Env_RainLv"),
    ("storm_song", "SongOfTheStormSensorActor.bars", r"."),
]
LIGHT_EFFECTS = list(dict.fromkeys(effect for effect, _, _ in LIGHTS))


def tones(symbol):
    return LOW[symbol // STEPS], HIGH[symbol % STEPS]


def symbols(index):
    if index < SINGLE:
        return (index,)
    page, symbol = divmod(index - SINGLE, SINGLE)
    return SINGLE + page, symbol


def code(index):
    return tuple(tones(s) for s in symbols(index))


def _tone(symbol, n, level):
    t = np.arange(n) / RATE
    f1, f2 = tones(symbol)
    ramp = np.minimum(1, np.minimum(t, t[::-1]) / 0.01)
    return level * ramp * (np.sin(2 * np.pi * f1 * t) + np.sin(2 * np.pi * f2 * t))


def marker(index, samples, sustain=False):
    out = np.zeros(samples)
    parts = symbols(index)
    if len(parts) == 1:
        n = samples if sustain else min(int(TONE_SECONDS * RATE), samples)
        out[:n] = _tone(parts[0], n, SUSTAIN_LEVEL if sustain else TONE_LEVEL)
    else:
        n = int(PAGE_SECONDS * RATE)
        step = n + int(PAGE_GAP * RATE)
        for k, symbol in enumerate(parts):
            m = max(0, min(n, samples - k * step))
            out[k * step:k * step + m] = _tone(symbol, m, TONE_LEVEL)
    return np.round(out * 32767).astype(np.int64)


@njit(cache=True)
def _encode(samples, coefs, h1, h2):
    frames = np.zeros(len(samples) // 14 * 8, np.uint8)
    best_nibs = np.zeros(14, np.int64)
    nibs = np.zeros(14, np.int64)
    for f in range(len(samples) // 14):
        block = samples[f * 14:f * 14 + 14]
        if h1 == 0 and h2 == 0 and not block.any():
            continue
        best_err = -1
        best = 0
        best_h1 = best_h2 = 0
        for p in range(8):
            c1, c2 = coefs[2 * p], coefs[2 * p + 1]
            for shift in range(16):
                a1, a2 = h1, h2
                err = 0
                scale = 1 << shift
                for i in range(14):
                    pred = c1 * a1 + c2 * a2
                    n = np.int64(np.rint(((block[i] << 11) - pred - 1024) / (2048.0 * scale)))
                    n = min(7, max(-8, n))
                    s = min(32767, max(-32768, (((n * scale) << 11) + 1024 + pred) >> 11))
                    err += (s - block[i]) ** 2
                    nibs[i] = n
                    a2, a1 = a1, s
                if best_err < 0 or err < best_err:
                    best_err, best = err, p * 16 + shift
                    best_nibs[:] = nibs
                    best_h1, best_h2 = a1, a2
        frames[f * 8] = ((best // 16) << 4) | (best % 16)
        for i in range(7):
            frames[f * 8 + 1 + i] = ((best_nibs[2 * i] & 0xF) << 4) | (best_nibs[2 * i + 1] & 0xF)
        h1, h2 = best_h1, best_h2
    return frames


@njit(cache=True)
def _decode(data, offset, samples, coefs):
    out = np.zeros(samples + 14, np.int64)
    h1 = h2 = 0
    pos = offset
    k = 0
    while k < samples:
        header = data[pos]
        scale = 1 << (header & 0xF)
        c1, c2 = coefs[(header >> 4) * 2], coefs[(header >> 4) * 2 + 1]
        for j in range(1, 8):
            byte = data[pos + j]
            for nib in ((byte >> 4) & 0xF, byte & 0xF):
                if nib >= 8:
                    nib -= 16
                s = min(32767, max(-32768, (((nib * scale) << 11) + 1024 + c1 * h1 + c2 * h2) >> 11))
                out[k] = s
                k += 1
                h2, h1 = h1, s
        pos += 8
    return out[:samples]


def decode_dsp(bwav, ch):
    data = np.frombuffer(bwav, np.uint8).astype(np.int64)
    return _decode(data, ch.offset, ch.samples, np.array(ch.coefs, np.int64))


def encode_dsp(samples, coefs, h1=0, h2=0):
    samples = np.concatenate([np.asarray(samples, np.int64), np.zeros((-len(samples)) % 14, np.int64)])
    return _encode(samples, np.array(coefs, np.int64), int(h1), int(h2)).tobytes()


def with_sustain(bwav, index, cache):
    return with_marker(bwav, index, cache, sustain=True)


def _dsp(bwav):
    return all(ch.codec == bars.CODEC_DSP for ch in bars.parse_bwav(bwav)[1])


def _fit(x):
    x = x.astype(float)
    a = np.stack([x[1:-1], x[:-2]], axis=1)
    if len(a) < 2 or not a.any():
        return 0.0, 0.0
    c, *_ = np.linalg.lstsq(a, x[2:], rcond=None)
    return c[0], c[1]


def marker_coefs(pcm, index):
    pairs = [_fit(pcm)]
    voiced = np.flatnonzero(pcm)
    if len(voiced):
        for chunk in np.array_split(pcm[voiced[0]:voiced[-1] + 1], 6):
            pairs.append(_fit(chunk))
    pairs = (pairs + [(0.0, 0.0)] * 8)[:7] + [(0.0, 0.0)]
    return tuple(int(np.clip(np.rint(c * 2048), -32768, 32767)) for pair in pairs for c in pair)


def with_marker(bwav, index, cache, sustain=False):
    _, channels = bars.parse_bwav(bwav)
    if any(ch.codec != bars.CODEC_DSP for ch in channels):
        return bwav
    out = bytearray(bwav)
    for i, ch in enumerate(channels):
        full = max(ch.samples, struct.unpack_from("<I", ch.raw, 8)[0])
        if not full:
            continue
        key = (code(index), full, sustain, TONE_LEVEL, SUSTAIN_LEVEL, PAGE_SECONDS, PAGE_GAP, "fit-full")
        if key not in cache:
            pcm = marker(index, full, sustain)
            coefs = marker_coefs(pcm, index)
            cache[key] = (coefs, encode_dsp(pcm, coefs).rstrip(b"\0"))
        coefs, encoded = cache[key]
        size = -(-ch.samples // 14) * 8
        data = encoded[:size].ljust(size, b"\0")
        end = channels[i + 1].offset if i + 1 < len(channels) else len(bwav)
        chunk = data[:end - ch.offset]
        out[ch.offset:ch.offset + len(chunk)] = chunk
        head = 0x10 + i * 0x4C
        struct.pack_into("<16h", out, head + 0x10, *coefs)
        struct.pack_into("<HHH", out, head + 0x44, encoded[0] if encoded else 0, 0, 0)
    return bytes(out)


def with_cue(bwav, index, cache=None):
    _, channels = bars.parse_bwav(bwav)
    out = bytearray(bwav)
    burst = int(TONE_SECONDS * RATE)
    burst += (-burst) % 14
    step = int(CUE_EVERY * RATE) // 14 * 14
    for i, ch in enumerate(channels):
        if ch.codec != bars.CODEC_DSP:
            continue
        original = decode_dsp(bwav, ch)
        end = channels[i + 1].offset if i + 1 < len(channels) else len(bwav)
        for start in range(0, ch.samples, step):
            stop = min(start + burst, ch.samples - ch.samples % 14)
            if stop <= start:
                break
            tone = marker(index, burst)[:stop - start]
            target = np.clip(original[start:stop] + tone, -32768, 32767)
            h1 = int(original[start - 1]) if start >= 1 else 0
            h2 = int(original[start - 2]) if start >= 2 else 0
            frames = encode_dsp(target, ch.coefs, h1, h2)
            pos = ch.offset + start // 14 * 8
            frames = frames[:max(0, end - pos)]
            out[pos:pos + len(frames)] = frames
            if start == 0 and frames:
                struct.pack_into("<H", out, 0x10 + i * 0x4C + 0x44, frames[0])
    return bytes(out)


def _lines(game, group):
    pattern, _, rx = LOCALIZED[group]
    lines = {}
    for path in game.glob(pattern):
        m = rx.search(path)
        if m and not CUTSCENE.search(m.group(2)):
            lines.setdefault(m.group(2), {})[m.group(1)] = path
    return {line: langs for line, langs in lines.items()
            if _dsp(game.read(langs.get(NAVI_LANG) or next(iter(langs.values()))))}


def _paths(game, path):
    if callable(path):
        return path(game)
    return path if isinstance(path, tuple) else (path,)


def _bank_names(game, banks):
    names = {}
    for group, (paths, pattern) in banks.items():
        found = set()
        for path in _paths(game, paths):
            found.update(w.name for w in bars.parse(game.read(path)) if pattern.search(w.name))
        names[group] = sorted(found)
    return names


def table(game):
    entries = [("navi", line) for line in sorted(_lines(game, "navi"))]
    for group, names in _bank_names(game, BANKS).items():
        entries += [(group, name) for name in names]
    entries += [("light", effect) for effect in LIGHT_EFFECTS]
    for group in SPOKEN:
        entries += [(group, line) for line in sorted(_lines(game, group))]
    for group, names in _bank_names(game, VOICES).items():
        entries += [(group, name) for name in names]
    return entries


def _patch_bank(data, targets, cache):
    out = bytearray(data)
    count = struct.unpack_from("<I", data, 0xC)[0]
    table_off = 0x10 + 4 * count
    for i, wave in enumerate(bars.parse(data)):
        job = targets.get(wave.name)
        if job is None:
            continue
        index, patch = job
        offset = struct.unpack_from("<I", data, table_off + 8 * i + 4)[0]
        patched = patch(wave.bwav, index, cache)
        out[offset:offset + len(patched)] = patched
    return bytes(out)


def build(game, builder):
    entries = table(game)
    index = {e: i for i, e in enumerate(entries)}
    assert len(entries) <= SINGLE * (PAGES + 1)
    assert all(i < SINGLE for (g, _), i in index.items() if g in POSITIONAL | SUSTAIN | {"light"})
    cache = pickle.loads(CACHE.read_bytes()) if CACHE.exists() else {}
    jobs = {}
    localized = set()
    for group, (_, banks, rx) in LOCALIZED.items():
        for line, langs in _lines(game, group).items():
            for path in langs.values():
                builder.put(path, with_marker(game.read(path), index[(group, line)], cache))
        for path in game.glob(banks):
            for w in bars.parse(game.read(path)):
                m = rx.search(f"{w.name}.bwav")
                key = m and (group, m.group(2))
                if key in index and w.channels[0].samples:
                    jobs.setdefault(path, {})[w.name] = (index[key], with_marker)
                    localized.add(path)
    for group, (paths, _) in (BANKS | VOICES).items():
        patch = with_sustain if group in SUSTAIN else with_marker
        for path in _paths(game, paths):
            names = {w.name for w in bars.parse(game.read(path))}
            for (g, name), i in index.items():
                if g == group and name in names:
                    jobs.setdefault(path, {})[name] = (i, patch)
    for effect, bank, pattern in LIGHTS:
        path = f"{RESOURCE}/{bank}.zs"
        rx = re.compile(pattern)
        for w in bars.parse(game.read(path)):
            if rx.search(w.name) and w.name not in jobs.get(path, {}):
                jobs.setdefault(path, {})[w.name] = (index[("light", effect)], with_cue)
    streams = set(game.glob(f"{STREAM}/*.bwav"))
    for path, targets in jobs.items():
        builder.put(path, _patch_bank(game.read(path), targets, cache))
        if path in localized:
            continue
        for name, (i, patch) in targets.items():
            stream = f"{STREAM}/{name}.bwav"
            if stream in streams:
                builder.put(stream, patch(game.read(stream), i, cache))
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_bytes(pickle.dumps(cache))
    return entries


def _mono(data):
    _, channels = bars.parse_bwav(data)
    return channels[0].rate, np.mean([decode_dsp(data, ch) for ch in channels], axis=0)


def originals(game):
    lines = {group: _lines(game, group) for group in LOCALIZED}
    banks = {group: {w.name: w for path in _paths(game, paths) for w in bars.parse(game.read(path))}
             for group, (paths, _) in (BANKS | VOICES).items()}
    streams = set(game.glob(f"{STREAM}/*.bwav"))
    for group, name in table(game):
        if group == "light":
            yield group, name, RATE, None
            continue
        if group in lines:
            langs = lines[group][name]
            data = game.read(langs.get(NAVI_LANG) or next(iter(langs.values())))
        else:
            stream = f"{STREAM}/{name}.bwav"
            data = game.read(stream) if stream in streams else banks[group][name].bwav
        rate, mono = _mono(data)
        yield group, name, rate, mono

