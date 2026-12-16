import os
import struct
import sys
from math import gcd
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

import controller_sounds as cs
from game import TITLE_ID

VERSION = 1
RATE = 48000
OUT = Path(os.environ.get("APPDATA", Path.home())) / "lichii" / "controller_fx" / f"{TITLE_ID}.bin"

WINDOW = 2048
HOP = 480
PROMINENCE = 25.0
HITS = 3
REFRACTORY = 0.15
PAGE_WINDOW = 0.25
SUSTAIN_GAP = 0.09
SILENT_DB = -36.0
GUESS_DB = -10.0
RUPOOR_HOLD = 30.0
RUPOOR_TAIL = 3.0
RUPOOR_SECONDS = 2.0
RUPOOR_FADE = 0.25
AMBIENT = True
ADAPTIVE_TRIGGERS = False
AMBIENT_DEFAULT = (0x30, 0x40, 0x60)

SUSTAIN, POSITIONAL, REFERENCE, RUPOOR, MENU, ENDS_RUPOOR = (1 << i for i in range(6))
LEFT, RIGHT, BOTH = 1, 2, 3
SOLID, DECAY, FLICKER, STROBE, PULSE, BURST, TINT = range(7)

PRIORITY = {"ocarina": 3, "fanfare": 3, "heart": 3, "navi": 2, "chest": 2, "chest_adult": 2,
            "skulltula": 1, "alert": 1, "menu": 2, "pickup": 2, "navi_se": 2, "talk": 2,
            "message": 2, "voice": 2, "rupoor": 3}
GAIN = {"menu": 0.7, "talk": 0.8}
QUIET = {"menu", "talk", "message", "voice"}

NAVI_BLUE = (0x40, 0xA0, 0xFF)
ENEMY = (0xFF, 0xD2, 0x00)
GOLD = (0xFF, 0xB0, 0x00)
CHEST = (0xFF, 0xE8, 0xB0)
OCARINA = (0x30, 0xD0, 0xC0)
RUPOOR_GLOW = (0x60, 0x00, 0x70)
COLORS = {"pickup": GOLD, "skulltula": GOLD, "fanfare": GOLD, "rupoor": RUPOOR_GLOW,
          "ocarina": OCARINA, "alert": (0xFF, 0x00, 0x00), "heart": (0xFF, 0x5A, 0xAA)}

LIGHTS = {
    "thunder": (9, DECAY, 0.6, (255, 255, 255)),
    "hurt": (8, DECAY, 0.35, (255, 0, 0)),
    "shock": (8, STROBE, 1.0, (190, 210, 255)),
    "frozen": (7, SOLID, 2.5, (140, 225, 255)),
    "dins_fire": (7, BURST, 1.6, (255, 100, 0)),
    "burning": (6, FLICKER, 2.5, (255, 70, 0)),
    "nayrus_love": (6, PULSE, 2.5, (130, 60, 255)),
    "farores_wind": (6, PULSE, 2.0, (40, 255, 90)),
    "fire_arrow": (5, FLICKER, 1.0, (255, 90, 0)),
    "ice_arrow": (5, SOLID, 1.0, (110, 215, 255)),
    "light_arrow": (5, SOLID, 1.0, (255, 250, 170)),
    "low_health": (5, DECAY, 0.55, (255, 0, 0)),
    "heal": (4, DECAY, 1.2, (255, 90, 170)),
    "storm_song": (1, TINT, 4.0, (50, 70, 140)),
    "rain": (1, TINT, 2.6, (35, 60, 105)),
}
LIGHT_WITH = {"alert": "low_health", "heart": "heal"}

OFF = bytes([0x05] + [0] * 10)


def feedback(position, strength):
    zones = force = 0
    for i in range(position, 10):
        zones |= 1 << i
        force |= ((strength - 1) & 7) << (3 * i)
    return bytes([0x21, zones & 0xFF, zones >> 8]) + struct.pack("<I", force) + bytes(4)


def vibration(position, amplitude, frequency):
    zones = amp = 0
    for i in range(position, 10):
        zones |= 1 << i
        amp |= ((amplitude - 1) & 7) << (3 * i)
    return bytes([0x26, zones & 0xFF, zones >> 8]) + struct.pack("<I", amp) + bytes([0, 0, frequency, 0])


TRIGGERS = {
    "lock_on": (LEFT, 2, 8.0, feedback(3, 3), OFF),
    "lock_on_enemy": (LEFT, 3, 8.0, feedback(2, 6), OFF),
    "lock_off": (LEFT, 9, 0.0, OFF, OFF),
    "hurt": (BOTH, 5, 0.3, vibration(0, 6, 40), vibration(0, 6, 40)),
    "shock": (BOTH, 6, 1.0, vibration(0, 8, 25), vibration(0, 8, 25)),
    "frozen": (BOTH, 6, 2.5, feedback(0, 8), feedback(0, 8)),
    "burning": (BOTH, 5, 2.5, vibration(0, 4, 12), vibration(0, 4, 12)),
    "dins_fire": (BOTH, 5, 1.6, vibration(0, 7, 60), vibration(0, 7, 60)),
    "nayrus_love": (BOTH, 4, 2.5, feedback(0, 2), feedback(0, 2)),
    "farores_wind": (BOTH, 4, 2.0, vibration(0, 3, 20), vibration(0, 3, 20)),
    "fire_arrow": (RIGHT, 4, 0.25, OFF, vibration(0, 6, 80)),
    "ice_arrow": (RIGHT, 4, 0.25, OFF, vibration(0, 6, 30)),
    "light_arrow": (RIGHT, 4, 0.25, OFF, vibration(0, 6, 120)),
    "thunder": (BOTH, 5, 0.6, vibration(0, 8, 30), vibration(0, 8, 30)),
    "heartbeat": (LEFT, 3, 0.15, vibration(0, 5, 8), OFF),
    "chest": (BOTH, 2, 1.0, vibration(0, 3, 10), vibration(0, 3, 10)),
    "fanfare": (BOTH, 2, 1.2, vibration(0, 4, 6), vibration(0, 4, 6)),
    "rupoor": (BOTH, 4, 2.0, feedback(0, 6), feedback(0, 6)),
    "token": (RIGHT, 3, 0.12, OFF, vibration(0, 5, 90)),
}
LIGHT_TRIGGERS = {name for name in TRIGGERS if name in LIGHTS}
GROUP_TRIGGERS = {"alert": "heartbeat", "chest": "chest", "chest_adult": "chest",
                  "fanfare": "fanfare", "rupoor": "rupoor", "pickup": "token"}


def navi_trigger(name):
    if "LockOnEnemy" in name:
        return "lock_on_enemy"
    if "LockOn" in name:
        return "lock_on"
    if "LockOff" in name:
        return "lock_off"
    return None


def color(group, name):
    if group in QUIET:
        return None
    if group in ("navi", "navi_se"):
        return ENEMY if "LockOnEnemy" in name else NAVI_BLUE
    return COLORS.get(group, CHEST)


def flags(group, name):
    value = 0
    if group in cs.SUSTAIN:
        value |= SUSTAIN
    if group in cs.POSITIONAL:
        value |= POSITIONAL
    if group in ("navi", "chest", "chest_adult"):
        value |= REFERENCE
    if group == "rupoor":
        value |= RUPOOR
    if group == "menu":
        value |= MENU
        if name == "SE_Sys_MessageEnd00":
            value |= ENDS_RUPOOR
    return value


def pcm(group, rate, mono):
    if mono is None:
        return np.zeros(0, np.int16)
    mono = np.asarray(mono, np.float64)
    if group == "rupoor":
        mono = mono[:int(RUPOOR_SECONDS * rate)].copy()
        fade = min(len(mono), int(RUPOOR_FADE * rate))
        mono[len(mono) - fade:] *= np.linspace(1, 0, fade)
    if rate != RATE:
        g = gcd(RATE, rate)
        mono = resample_poly(mono, RATE // g, rate // g)
    return np.clip(np.round(mono), -32768, 32767).astype("<i2")


def _str8(text):
    data = text.encode("utf-8")[:255]
    return struct.pack("<B", len(data)) + data


def _str16(text):
    data = text.encode("utf-8")[:65535]
    return struct.pack("<H", len(data)) + data


def header():
    out = bytearray(b"DSFX")
    out += struct.pack("<III", VERSION, cs.STEPS, cs.PAGES)
    out += struct.pack(f"<{cs.STEPS}f", *cs.LOW)
    out += struct.pack(f"<{cs.STEPS}f", *cs.HIGH)
    out += struct.pack("<IIfIfffffff", WINDOW, HOP, PROMINENCE, HITS, REFRACTORY, PAGE_WINDOW,
                       SUSTAIN_GAP, SILENT_DB, GUESS_DB, RUPOOR_HOLD, RUPOOR_TAIL)
    out += struct.pack("<B3B", int(AMBIENT), *AMBIENT_DEFAULT)
    return out


def build(game, log=print):
    light_names = list(LIGHTS)
    trigger_names = list(TRIGGERS)
    out = header()
    out += struct.pack("<I", len(light_names))
    for name in light_names:
        priority, animation, hold, rgb = LIGHTS[name]
        out += _str8(name) + struct.pack("<BBf3B", priority, animation, hold, *rgb)
    out += struct.pack("<I", len(trigger_names))
    for name in trigger_names:
        sides, priority, hold, left, right = TRIGGERS[name]
        out += _str8(name) + struct.pack("<BBf", sides, priority, hold) + left + right

    entries = list(cs.originals(game))
    out += struct.pack("<I", len(entries))
    seconds = 0.0
    for group, name, rate, mono in entries:
        samples = pcm(group, rate, mono)
        seconds += len(samples) / RATE
        if group == "light":
            light = name if name in LIGHTS else None
            trigger = name if name in LIGHT_TRIGGERS else None
            priority = 0
        else:
            light = LIGHT_WITH.get(group)
            trigger = navi_trigger(name) if group == "navi_se" else GROUP_TRIGGERS.get(group)
            priority = PRIORITY.get(group, 1)
        if not ADAPTIVE_TRIGGERS:
            trigger = None
        rgb = color(group, name) if group != "light" else None
        out += _str8(group) + _str16(name)
        out += struct.pack("<BB", priority, flags(group, name))
        out += struct.pack("<B3B", rgb is not None, *(rgb or (0, 0, 0)))
        out += struct.pack("<hh", light_names.index(light) if light else -1,
                           trigger_names.index(trigger) if trigger else -1)
        out += struct.pack("<f", GAIN.get(group, 1.0))
        out += struct.pack("<I", len(samples)) + samples.tobytes()
    log(f"Controller bank: {len(entries)} entries, {seconds:.0f} s of audio, {len(out) / 2**20:.1f} MB")
    return bytes(out)


def export(game=None, path=OUT, log=print):
    if game is None:
        from game import Game
        game = Game()
    data = build(game, log)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    log(f"Wrote {path}")
    return path


if __name__ == "__main__":
    export(path=sys.argv[1] if len(sys.argv) > 1 else OUT)
