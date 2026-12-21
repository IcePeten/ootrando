import io
import json
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import bntx
import keys
import logic
import maps
import places
import songs

UID = "ootrando-switch2"
GAME_NAME = "The Legend of Zelda: Ocarina of Time (Switch 2)"
ICON_SIZE = 48
MAP_BG = (22, 30, 26)
STRIP_BG = (20, 30, 26)
FLOOR = (150, 128, 88)
SLOT = 34
LOCATION_SIZE = 22
SLOT_FILL = (24, 34, 30, 235)
SLOT_RING = (150, 124, 70, 255)
FONT_BOLD = Path(__file__).resolve().parent / "fonts" / "texgyrepagella-bold.otf"
COMMON_BNTX = "UI/Layout2Archive/Common.Product.100.Nin_Ounce_NVN2.bntx"

PROGRESSIVE = [
    ("Progressive Slingshot", [("Weapon_Range_SlingShot", ["Slingshot", "ProgSlingshot1"]),
                               ("Item_BulletBag_Medium", ["ProgSlingshot2"]),
                               ("Item_BulletBag_Large", ["ProgSlingshot3"])]),
    ("Progressive Bow", [("Weapon_Range_Bow", ["Bow", "ProgBow1"]), ("Item_Quiver_Medium", ["ProgBow2"]),
                         ("Item_Quiver_Large", ["ProgBow3"])]),
    ("Progressive Bomb Bag", [("Item_BombBag_Small", ["BombBag", "ProgBombs1"]),
                              ("Item_BombBag_Medium", ["ProgBombs2"]), ("Item_BombBag_Large", ["ProgBombs3"])]),
    ("Progressive Strength", [("Armor_Child_Gauntlet_Goron", ["GoronBracelet", "ProgStrength1"]),
                              ("Armor_Adult_Gauntlet_Silver", ["SilverGauntlets", "ProgStrength2"]),
                              ("Armor_Adult_Gauntlet_Gold", ["GoldGauntlets", "ProgStrength3"])]),
    ("Progressive Scale", [("Item_Scale_Silver", ["SilverScale", "ProgScale1"]),
                           ("Item_Scale_Gold", ["GoldScale", "ProgScale2"])]),
    ("Progressive Ocarina", [("Item_Ocarina_Fairy", ["FairyOcarina", "ProgOcarina1"]),
                             ("Item_Ocarina_Time", ["OcarinaOfTime", "ProgOcarina2"])]),
    # Named "Hookshot" since before it could move: the Save Fixer catches trackers up by these names.
    ("Hookshot", [("Item_Hookshot", ["HookshotItem", "ProgHookshot1"]), ("Item_Longshot", ["Longshot", "ProgHookshot2"])]),
    ("Magic", [("Item_FairyBless_MP", ["MagicMeter"]), ("Item_FairyBless_MPDouble", ["MagicMeter"])]),
    ("Progressive Wallet", [("Item_Wallet_Medium", ["ProgWallet1"]), ("Item_Wallet_Large", ["ProgWallet2"])]),
    ("Giant's Knife / Biggoron's Sword", [("Weapon_Sword_Giant", ["GiantsKnife"], "Giant's Knife"),
                                          ("Weapon_Sword_Biggoron", ["BiggoronSword"], "Biggoron's Sword")]),
]
TOGGLES = [
    ("Kokiri Sword", "Weapon_Sword_Kokiri", "KokiriSword"),
    ("Master Sword", "Weapon_Sword_Master", "MasterSword"),
    ("Deku Shield", "Weapon_Shield_Deku", "DekuShield"),
    ("Hylian Shield", "Weapon_Shield_Hylian", "HylianShield"),
    ("Mirror Shield", "Weapon_Shield_Mirror", "MirrorShield"),
    ("Boomerang", "Item_Boomerang", "Boomerang"),
    ("Lens of Truth", "Armor_GlassTruth", "Lens"),
    ("Megaton Hammer", "Item_Hammer", "Hammer"),
    ("Iron Boots", "Armor_Adult_HeavyBoot", "IronBoots"),
    ("Hover Boots", "Armor_Adult_HoverBoot", "HoverBoots"),
    ("Goron Tunic", "Armor_Adult_Goron", "GoronTunic"),
    ("Zora Tunic", "Armor_Adult_Zora", "ZoraTunic"),
    ("Din's Fire", "Item_DinFire", "DinsFire"),
    ("Fire Arrows", "Item_Arrow_Fire", "FireArrows"),
    ("Light Arrows", "Item_Arrow_Light", "LightArrows"),
    ("Weird Egg", "Item_WeirdEgg", "WeirdEgg"),
    ("Zelda's Letter", "Item_ZeldaLetter", "ZeldasLetter"),
    ("Ruto's Letter", "Item_Bottle_Letter", "RutosLetter"),
    ("Gerudo Membership Card", "Item_Token_Gerudo", "GerudoCard"),
]
SONGS = [
    ("Zelda's Lullaby", "ZeldasLullaby", (214, 120, 220), 0),
    ("Epona's Song", "EponasSong", (232, 150, 70), 1),
    ("Saria's Song", "SariasSong", (110, 200, 90), 2),
    ("Sun's Song", "SunsSong", (240, 220, 90), 3),
    ("Song of Time", "SongOfTime", (110, 190, 240), 4),
    ("Song of Storms", "SongOfStorms", (200, 200, 210), 5),
    ("Minuet of Forest", "MinuetOfForest", (60, 170, 70), 7),
    ("Bolero of Fire", "BoleroOfFire", (230, 80, 60), 8),
    ("Serenade of Water", "SerenadeOfWater", (70, 120, 240), 9),
    ("Nocturne of Shadow", "NocturneOfShadow", (150, 90, 200), 11),
    ("Requiem of Spirit", "RequiemOfSpirit", (240, 150, 40), 10),
    ("Prelude of Light", "PreludeOfLight", (250, 230, 120), 12),
]
SONG_EVENTS = {code for _, code, _, _ in SONGS}
ITEM_ROWS = [
    ["KokiriSword", "MasterSword", "GiantsKnife", "DekuShield", "HylianShield", "MirrorShield"],
    ["ProgSlingshot1", "ProgBow1", "ProgBombs1", "Boomerang", "ProgHookshot1", "Hammer"],
    ["Lens", "DinsFire", "MagicMeter", "FireArrows", "LightArrows", "ProgStrength1"],
    ["ProgScale1", "IronBoots", "HoverBoots", "GoronTunic", "ZoraTunic", "ProgOcarina1"],
    ["BottleItem", "RutosLetter", "ProgWallet1", "WeirdEgg", "ZeldasLetter", "GerudoCard"],
    ["GoldSkulltula"],
]
REGIONS = [
    ("Forest", ["KokiriForest", "LostWood", "SacredForestMeadow"]),
    ("Hyrule", ["HyruleField", "LonLonRanch", "Market", "HyruleCastle", "TimeTemple", "GanonCastle"]),
    ("Kakariko", ["KakarikoVillage", "Graveyard"]),
    ("Mountain", ["DeathMountainTrail", "GoronCity", "DeathMountainCrater"]),
    ("Zora", ["ZoraRiver", "ZoraDomain", "ZoraFountain", "LakeHylia"]),
    ("Gerudo", ["GerudoValley", "GerudoFortress", "HountedWasteland", "DesertColossus"]),
    ("Dungeons", ["InsideTheDekuTree", "DodongoCavern", "InsideJabuJabuBelly", "ForestTemple", "FireTemple",
                  "WaterTemple", "ShadowTemple", "SpiritTemple", "BottomOfTheWell", "IceCavern",
                  "GerudoTrainingGround", "InsideGanonCastle"]),
]


def _ages(d):
    found = {v.split("_")[0] for v in d.get("variants") or []} & {"Child", "Adult"}
    return sorted(found) or ["Child", "Adult"]


def _check_id(loc):
    d = loc.data
    if d["kind"] == "npc":
        return d["npc"]["id"]
    return str(d.get("hash"))


def prepare(result):
    """Everything the pack needs from a finished seed, minus images. Never includes item placements."""
    seen = {}
    checks = []
    for loc in result.locations:
        if loc.fixed or getattr(loc, "out_of_reach", False):
            continue
        name = loc.name
        seen[name] = seen.get(name, 0) + 1
        checks.append({"id": _check_id(loc), "hashes": [str(h) for h in loc.data.get("hashes", [])],
                       "area": places.zone(loc.data), "name": name, "rule": loc.rule.text,
                       "pos": loc.data.get("pos"), "ages": _ages(loc.data)})
    numbered = {}
    for c in checks:
        if seen[c["name"]] > 1:
            numbered[c["name"]] = numbered.get(c["name"], 0) + 1
            c["name"] = f"{c['name']} #{numbered[c['name']]}"
    events = {k: v for k, v in logic.EVENTS.items() if k not in SONG_EVENTS}
    s = result.settings
    small = {area: len(need) for area, need in logic.SMALL_KEYS.items()}
    boss = sorted({t[:-len("BossKey")] for text in logic.EVENTS.values()
                   for t in logic.Rule.TOKEN.findall(text) if t.endswith("BossKey") and t[:-7]})
    return {"seed": s.seed, "checks": checks, "events": events, "start": sorted(s.start_state()),
            "small_keys": small, "boss_keys": boss}


def _lua_expr(text):
    out = []
    for tok in logic.Rule.TOKEN.findall(text):
        if tok == "&":
            out.append(" and ")
        elif tok == "|":
            out.append(" or ")
        elif tok in "()":
            out.append(tok)
        elif tok in ("true", "false"):
            out.append(tok)
        else:
            out.append(f'S["{tok}"]')
    return "".join(out) or "true"


def _lua_list(values):
    return "{" + ", ".join(json.dumps(v) for v in values) + "}"


def logic_lua(prep, tokens, counted):
    rules, index = [], {}
    for c in prep["checks"]:
        if c["rule"] not in index:
            index[c["rule"]] = len(rules) + 1
            rules.append(c["rule"])
        c["rule_id"] = index[c["rule"]]
    lines = [
        f"TOKENS = {_lua_list(tokens)}",
        "COUNTED = {" + ", ".join(f'{{code = {json.dumps(code)}, tokens = {_lua_list(toks)}}}'
                                  for code, toks in counted) + "}",
        f"BASE = {_lua_list(prep['start'])}",
        "EVENTS = {",
        *[f"  {{{json.dumps(name)}, function(S) return {_lua_expr(text)} end}}," for name, text in prep["events"].items()],
        "}",
        "RULES = {",
        *[f"  function(S) return {_lua_expr(text)} end," for text in rules],
        "}",
        LOGIC_RUNTIME,
    ]
    return "\n".join(lines) + "\n"


LOGIC_RUNTIME = """
local cache_key, cache = nil, nil

local function state()
  local parts = {}
  for i, t in ipairs(TOKENS) do parts[i] = Tracker:ProviderCountForCode(t) end
  local key = table.concat(parts, ",")
  if key == cache_key then return cache end
  local S = {}
  for _, t in ipairs(BASE) do S[t] = true end
  for i, t in ipairs(TOKENS) do if parts[i] > 0 then S[t] = true end end
  for _, c in ipairs(COUNTED) do
    local n = Tracker:ProviderCountForCode(c.code)
    for k = 1, math.min(n, #c.tokens) do S[c.tokens[k]] = true end
  end
  local changed = true
  while changed do
    changed = false
    for _, e in ipairs(EVENTS) do
      if not S[e[1]] and e[2](S) then
        S[e[1]] = true
        changed = true
      end
    end
  end
  cache_key, cache = key, S
  return S
end

function rando(id)
  local rule = RULES[tonumber(id)]
  if rule and rule(state()) then return 1 end
  return 0
end
"""


def _game_path(game, path):
    for p in (path + ".zs", path):
        if p in game.files:
            return p
    return None


def _icon(game, name, cache):
    if name in cache:
        return cache[name]
    path = _game_path(game, f"UI/Tex/Icon/{name}.bntx")
    img = None
    if path:
        tex = bntx.Texture(game.read(path))
        img = Image.fromarray(tex.read_level(0), "RGBA")
        box = img.getchannel("A").getbbox()
        if box:
            img = img.crop(box)
        img.info["raw"] = True
    cache[name] = img
    return img


def _layer_textures(game, path, wanted):
    import struct
    import zstandard
    path = _game_path(game, path)
    if not path:
        return {}
    raw = game.raw(path)
    if path.endswith(".zs"):
        d = game.dictionary_for(path)
        reader = (zstandard.ZstdDecompressor(dict_data=d) if d else zstandard.ZstdDecompressor()).stream_reader(raw)
    else:
        reader = io.BytesIO(raw)
    head = bytearray()
    while len(head) < 0x40:
        chunk = reader.read(0x40 - len(head))
        if not chunk:
            return {}
        head += chunk
    data_block = struct.unpack_from("<Q", head, 0x30)[0]
    while len(head) < data_block:
        chunk = reader.read(min(1 << 20, data_block - len(head)))
        if not chunk:
            return {}
        head += chunk
    found = {}
    pos = 0
    while (b := head.find(b"BRTI", pos)) >= 0:
        pos = b + 4
        try:
            t = bntx.Texture(head, b)
            if t.name in wanted:
                found[t.name] = t
        except (ValueError, struct.error, UnicodeDecodeError):
            pass
    spans = {n: (t.offsets[0], t.offsets[0] + t.image_size) for n, t in found.items()}
    blobs = {n: bytearray() for n in found}
    at = len(head)
    end = max((e for _, e in spans.values()), default=at)
    while at < end:
        chunk = reader.read(1 << 22)
        if not chunk:
            break
        for n, (s, e) in spans.items():
            lo, hi = max(s, at), min(e, at + len(chunk))
            if lo < hi:
                blobs[n] += chunk[lo - at:hi - at]
        at += len(chunk)
    out = {}
    for n, t in found.items():
        s, e = spans[n]
        if len(blobs[n]) != e - s:
            continue
        buf = bytearray(head) + blobs[n]
        ptrs = struct.unpack_from("<Q", buf, t.brti + 0x70)[0]
        struct.pack_into(f"<{t.mips}Q", buf, ptrs, *[len(head) + o - s for o in t.offsets])
        out[n] = Image.fromarray(bntx.Texture(buf, t.brti).read_level(0), "RGBA")
    return out


def _font(size, bold=False):
    if bold:
        try:
            return ImageFont.truetype(str(FONT_BOLD), size)
        except OSError:
            pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _mask(img):
    return img.getchannel("R") if img.getchannel("A").getextrema()[0] == 255 else img.getchannel("A")


def _slot(art, scale=0.80):
    s = ICON_SIZE * 4
    out = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    d.ellipse((6, 6, s - 6, s - 6), fill=SLOT_FILL, outline=SLOT_RING, width=7)
    if art is not None:
        art = art.copy()
        art.thumbnail((int(s * scale), int(s * scale)), Image.LANCZOS)
        out.alpha_composite(art, ((s - art.width) // 2, (s - art.height) // 2))
    return out.resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS)


def _song_icon(art, base, ring, color):
    s = ICON_SIZE * 4
    out = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    dark = tuple(int(c * 0.38) for c in color)
    if base is not None and ring is not None:
        disc = _mask(base).resize((s - 8, s - 8), Image.LANCZOS)
        edge = _mask(ring).resize((s - 8, s - 8), Image.LANCZOS)
        out.paste(Image.new("RGBA", disc.size, dark + (255,)), (4, 4), disc)
        out.paste(Image.new("RGBA", edge.size, color + (255,)), (4, 4), edge)
    else:
        d = ImageDraw.Draw(out)
        d.ellipse((6, 6, s - 6, s - 6), fill=dark, outline=color, width=10)
    if art is not None:
        glyph = art.copy()
        glyph.thumbnail((int(s * 0.62), int(s * 0.62)), Image.LANCZOS)
        tint = tuple(int(255 * 0.55 + c * 0.45) for c in color)
        lum = glyph.convert("L")
        colored = Image.merge("RGBA", [lum.point(lambda v, k=k: v * k // 255) for k in tint] + [glyph.getchannel("A")])
        out.alpha_composite(colored, ((s - glyph.width) // 2, (s - glyph.height) // 2))
    return out.resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS)


CHECK_KINDS = [
    ("on a Gold Skulltula", "skulltula", "Gold Skulltula"),
    ("for sale", "shop", "Shop item"),
    ("in a chest", "chest", "Chest"),
    ("under a cracked rock", "rock", "Cracked rock"),
    ("under a liftable rock", "rock", "Rock"),
    ("inside a cracked rock", "rock", "Cracked rock"),
    ("inside a liftable rock", "rock", "Rock"),
    ("inside a pot", "pot", "Pot"),
    ("inside a crate", "crate", "Crate"),
    ("inside a beehive", "beehive", "Beehive"),
    ("inside a patch of grass", "grass", "Grass"),
    ("on the ground where a rupee was", "rupee", "Rupee spot"),
    ("on the ground", "rupee", "On the ground"),
    ("lying on the ground", "rupee", "On the ground"),
    ("reward from", "reward", "Reward"),
]
KIND_ART = {"skulltula": "Item_Token_Gold", "shop": "Item_Wallet_Small", "rupee": "Obj_Rupee_Green"}
OUTLINE = (34, 24, 14)


def _kind(check):
    desc = _desc(check)
    for prefix, kind, label in CHECK_KINDS:
        if desc.startswith(prefix):
            return kind, label
    return "reward", "Check"


def _draw_kind(kind):
    s = ICON_SIZE * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = 9
    if kind == "chest":
        d.rounded_rectangle((26, 92, 166, 166), radius=8, fill=(138, 84, 40), outline=OUTLINE, width=w)
        d.pieslice((26, 40, 166, 140), 180, 360, fill=(160, 100, 48), outline=OUTLINE, width=w)
        d.line((26, 92, 166, 92), fill=OUTLINE, width=w)
        for x in (56, 136):
            d.rectangle((x - 9, 48, x + 9, 162), fill=(214, 170, 64), outline=OUTLINE, width=4)
        d.rounded_rectangle((82, 80, 110, 112), radius=4, fill=(236, 198, 86), outline=OUTLINE, width=6)
    elif kind == "pot":
        d.ellipse((34, 56, 158, 172), fill=(176, 104, 62), outline=OUTLINE, width=w)
        d.rounded_rectangle((62, 26, 130, 62), radius=8, fill=(190, 118, 72), outline=OUTLINE, width=w)
        d.arc((50, 84, 142, 132), 20, 160, fill=(122, 66, 36), width=7)
    elif kind == "crate":
        d.rectangle((32, 32, 160, 160), fill=(170, 122, 66), outline=OUTLINE, width=w)
        d.rectangle((48, 48, 144, 144), outline=(110, 74, 36), width=7)
        d.line((48, 48, 144, 144), fill=(110, 74, 36), width=9)
        d.line((144, 48, 48, 144), fill=(110, 74, 36), width=9)
    elif kind == "rock":
        fill = (138, 132, 124)
        d.polygon([(30, 150), (44, 82), (84, 44), (132, 52), (164, 102), (160, 156)], fill=fill, outline=OUTLINE, width=w)
        d.line([(92, 62), (104, 96), (84, 116), (100, 148)], fill=OUTLINE, width=7)
    elif kind == "beehive":
        for i, (y0, y1, x0, x1) in enumerate([(30, 74, 70, 122), (64, 112, 48, 144), (102, 150, 40, 152), (140, 176, 58, 134)]):
            d.rounded_rectangle((x0, y0, x1, y1), radius=20, fill=(226, 176, 70), outline=OUTLINE, width=w)
        d.ellipse((84, 118, 108, 142), fill=OUTLINE)
    elif kind == "grass":
        blades = [(44, 168, 30, 70), (70, 168, 66, 40), (96, 168, 100, 28), (122, 168, 130, 46), (148, 168, 166, 74)]
        for x0, y0, x1, y1 in blades:
            d.polygon([(x0 - 14, y0), (x1, y1), (x0 + 14, y0)], fill=(96, 170, 70), outline=OUTLINE)
        d.line((24, 168, 168, 168), fill=OUTLINE, width=w)
    else:
        import math
        pts = []
        for i in range(10):
            r = 76 if i % 2 == 0 else 32
            a = math.pi / 2 + i * math.pi / 5
            pts.append((96 + r * math.cos(a), 100 - r * math.sin(a)))
        d.polygon(pts, fill=(240, 204, 84), outline=OUTLINE, width=w)
    return img


def _check_icons(game, cache, files):
    out = {}
    for kind in {k for _, k, _ in CHECK_KINDS}:
        art = _icon(game, KIND_ART[kind], cache) if kind in KIND_ART else None
        if art is None:
            art = _draw_kind(kind)
            art = art.crop(art.getchannel("A").getbbox())
        base = _slot(art, 0.66)
        lum = base.convert("L").point(lambda v: v * 50 // 100)
        done = Image.merge("RGBA", [lum, lum, lum, base.getchannel("A")])
        s = ICON_SIZE * 4
        mark = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        md = ImageDraw.Draw(mark)
        md.ellipse((104, 104, 188, 188), fill=(40, 120, 50), outline=(14, 30, 16), width=7)
        md.line([(124, 146), (142, 164), (170, 126)], fill=(240, 255, 235), width=13, joint="curve")
        done.alpha_composite(mark.resize((ICON_SIZE, ICON_SIZE), Image.LANCZOS))
        paths = []
        for state, img in (("open", base), ("done", done)):
            buf = io.BytesIO()
            img.save(buf, "PNG")
            path = f"images/checks/{kind}_{state}.png"
            files[path] = buf.getvalue()
            paths.append(path)
        out[kind] = paths
    return out


def _key_icon(art, text, color):
    img = _slot(art, 0.74)
    d = ImageDraw.Draw(img)
    font = _font(16, bold=True)
    left, top, right, bottom = d.textbbox((0, 0), text, font=font)
    w, h = right - left + 8, bottom - top + 5
    d.rounded_rectangle((0, 0, w, h), radius=4, fill=color, outline=(20, 16, 10), width=1)
    d.text((w / 2, h / 2), text, fill=(255, 250, 235), anchor="mm", font=font)
    return img


def items(game, prep, files):
    cache = {}
    out = []
    tokens = []
    start = set(prep["start"])

    def save(key, img):
        path = f"images/items/{key}.png"
        if img is None or img.size != (ICON_SIZE, ICON_SIZE) or img.info.get("raw"):
            img = _slot(img)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        files[path] = buf.getvalue()
        return path

    for name, icon, code in TOGGLES:
        entry = {"name": name, "type": "toggle", "img": save(code, _icon(game, icon, cache)), "codes": code}
        if code in start:
            entry["initial_active_state"] = True
        out.append(entry)
        tokens.append(code)
    for name, stages in PROGRESSIVE:
        entry = {"name": name, "type": "progressive", "allow_disabled": True, "stages": []}
        for icon, codes, *label in stages:
            stage = {"img": save(codes[0] + "_" + icon, _icon(game, icon, cache)),
                     "codes": ",".join(codes), "inherit_codes": True}
            if label:
                stage["name"] = label[0]
            entry["stages"].append(stage)
            tokens += codes
        reached = [i for i, (_, codes, *_) in enumerate(stages) if set(codes) & start]
        if reached:
            entry["initial_stage_idx"] = max(reached) + 1
        out.append(entry)
    out.append({"name": "Bottles", "type": "consumable", "img": save("BottleItem", _icon(game, "Item_Bottle", cache)),
                "codes": "BottleItem", "max_quantity": 4})
    out.append({"name": "Gold Skulltula Tokens", "type": "consumable",
                "img": save("GoldSkulltula", _icon(game, "Item_Token_Gold", cache)),
                "codes": "GoldSkulltula", "max_quantity": 100})
    tokens += ["BottleItem", "GoldSkulltula"]
    melody = _layer_textures(game, COMMON_BNTX, {f"OcarinaMelodyIcon_{i:02d}" for _, _, _, i in SONGS}
                             | {"OcarinaMelodyBase_00", "OcarinaMelodyBgOutline_00"})
    for name, code, color, index in SONGS:
        art = _song_icon(melody.get(f"OcarinaMelodyIcon_{index:02d}"), melody.get("OcarinaMelodyBase_00"),
                         melody.get("OcarinaMelodyBgOutline_00"), color)
        entry = {"name": name, "type": "toggle", "img": save(code, art), "codes": code}
        if code in start:
            entry["initial_active_state"] = True
        out.append(entry)
        tokens.append(code)
    counted = []
    key_codes, boss_codes = [], []
    small_icon = _icon(game, "Item_Dungeon_SmallKey", cache)
    boss_icon = _icon(game, "Item_Dungeon_BossKey", cache)
    for area, n in sorted(prep["small_keys"].items()):
        code = f"{area}Key"
        short = _short(area)
        out.append({"name": f"{keys.place(area)} Small Keys", "type": "consumable",
                    "img": save(code, _key_icon(small_icon, short, _key_color(area))),
                    "codes": code, "max_quantity": n})
        counted.append((code, [f"{area}Key{i}" for i in range(1, n + 1)]))
        tokens.append(code)
        key_codes.append(code)
    for area in prep["boss_keys"]:
        code = f"{area}BossKey"
        out.append({"name": f"{keys.place(area)} Boss Key", "type": "toggle",
                    "img": save(code, _key_icon(boss_icon, _short(area), _key_color(area))), "codes": code})
        tokens.append(code)
        boss_codes.append(code)
    return out, list(dict.fromkeys(tokens)), counted, key_codes, boss_codes


KEY_BADGES = {"ForestTemple": "Fo", "FireTemple": "Fi", "WaterTemple": "Wa", "ShadowTemple": "Sh",
              "SpiritTemple": "Sp", "BottomOfTheWell": "BW", "GerudoTrainingGround": "GTG",
              "InsideGanonCastle": "GC", "GerudoFortress": "GF"}


KEY_COLORS = {"ForestTemple": (46, 125, 50), "FireTemple": (183, 58, 40), "WaterTemple": (40, 98, 184),
              "ShadowTemple": (106, 62, 150), "SpiritTemple": (196, 116, 30), "BottomOfTheWell": (88, 76, 110),
              "GerudoTrainingGround": (160, 128, 40), "InsideGanonCastle": (128, 32, 52),
              "GerudoFortress": (150, 104, 60)}


def _key_color(area):
    return KEY_COLORS.get(area, (96, 96, 104))


def _short(area):
    return KEY_BADGES.get(area) or "".join(w[0] for w in keys.place(area).split() if w[0].isupper())[:3]


def _to_pixel(img, x, z):
    unit = img["span"] / max(img["full_w"], img["full_h"])
    return (x - img["cx"]) / unit + img["full_w"] / 2 - img["x0"], (z - img["cz"]) / unit + img["full_h"] / 2 - img["y0"]


def _strip(base, outside, label):
    if not outside:
        return base, []
    per_row = max(1, (base.width - 40) // SLOT)
    rows = (len(outside) + per_row - 1) // per_row
    height = 44 + rows * SLOT + 10
    img = Image.new("RGB", (base.width, base.height + height), STRIP_BG)
    img.paste(base, (0, 0))
    d = ImageDraw.Draw(img)
    d.text((base.width // 2, base.height + 22), label, fill=(225, 214, 180), anchor="mm", font=_font(20))
    spots = []
    for i, c in enumerate(outside):
        row, col = divmod(i, per_row)
        in_row = min(per_row, len(outside) - row * per_row)
        x = base.width / 2 + (col - (in_row - 1) / 2) * SLOT
        y = base.height + 44 + row * SLOT + SLOT / 2
        spots.append((c, x, y))
    return img, spots


def _flatten(img):
    import numpy as np
    rgba = np.asarray(img.convert("RGBA"), dtype=np.float32)
    alpha = rgba[..., 3:4] / 255
    rgb = rgba[..., :3]
    solid = alpha[..., 0] > 0.5
    if solid.any() and rgb[solid].mean() < 40:
        rgb = np.clip(np.array(FLOOR, dtype=np.float32) + rgb * 1.6, 0, 255)
    out = np.array(MAP_BG, dtype=np.float32) * (1 - alpha) + rgb * alpha
    return Image.fromarray(out.astype(np.uint8), "RGB")


def _plot_map(area, checks, marks):
    pts = [(c["pos"][0], c["pos"][2]) for c in checks if c["pos"]] + [(m[1], m[2]) for m in marks]
    W, H, pad = 900, 640, 50
    img = Image.new("RGB", (W, H), MAP_BG)
    if not pts:
        return img, lambda x, z: (W / 2, H / 2), 1.0
    xs, zs = [p[0] for p in pts], [p[1] for p in pts]
    min_x, max_x, min_z, max_z = min(xs), max(xs), min(zs), max(zs)
    scale = min((W - 2 * pad) / max(max_x - min_x, 1), (H - 2 * pad) / max(max_z - min_z, 1))
    ox, oz = (W - (max_x - min_x) * scale) / 2, (H - (max_z - min_z) * scale) / 2

    def px(x, z):
        return ox + (x - min_x) * scale, oz + (z - min_z) * scale

    d = ImageDraw.Draw(img)
    d.text((W / 2, 22), places.area_name(area), fill=(225, 214, 180), anchor="mm", font=_font(22))
    shown = set()
    for label, x, z in marks:
        if label in shown:
            continue
        shown.add(label)
        mx, mz = px(x, z)
        d.polygon([(mx, mz - 6), (mx + 6, mz), (mx, mz + 6), (mx - 6, mz)], fill=(120, 140, 130))
        text = label.replace("the way to ", "To ").removeprefix("the ").removeprefix("a ")
        d.text((mx, mz - 12), text[:1].upper() + text[1:], fill=(170, 185, 175), anchor="md", font=_font(15))
    return img, px, scale


def _desc(check):
    return check["name"].split(": ", 1)[-1]


def _cluster(checks, reach, floor=4.0):
    groups = []
    for c in checks:
        if c["pos"]:
            for g in groups:
                if g["pos"] is None:
                    continue
                gx, gy, gz = g["pos"]
                x, y, z = c["pos"]
                if (x - gx) ** 2 + (z - gz) ** 2 <= reach ** 2 and abs(y - gy) <= floor:
                    g["checks"].append(c)
                    n = len(g["checks"])
                    g["pos"] = [(gx * (n - 1) + x) / n, (gy * (n - 1) + y) / n, (gz * (n - 1) + z) / n]
                    break
            else:
                groups.append({"pos": list(c["pos"]), "checks": [c]})
        else:
            groups.append({"pos": None, "checks": [c]})
    for g in groups:
        g["ages"] = sorted({a for c in g["checks"] for a in c["ages"]})
    return groups


def _group_name(area, g):
    if len(g["checks"]) == 1:
        return g["checks"][0]["name"]
    parts = [_desc(c).split(", ")[1:] for c in g["checks"]]
    common = [p for p in parts[0] if all(p in other for other in parts[1:])]
    head = g["checks"][0]["name"].split(": ", 1)[0]
    if common:
        return f"{head}: {', '.join(common)}"
    return f"{head}: {_desc(g['checks'][0]).split(', ')[0]}"


def build_maps(game, prep, files, progress=None):
    index = maps.export(game)
    marks = places.landmarks(game, _all_locations())
    by_area = {}
    for c in prep["checks"]:
        by_area.setdefault(c["area"], []).append(c)
    map_defs, groups, area_maps = [], [], {}
    for area, checks in by_area.items():
        if progress:
            progress(f"Drawing the map for {places.area_name(area)}")
        images = index.get(area, {})
        ages = [a for a in ("Child", "Adult") if a in images]
        if images and len({images[a]["image"] for a in ages}) == 1:
            ages = ages[:1]
        targets = []
        if ages:
            info = images[ages[0]]
            unit = info["span"] / max(info["full_w"], info["full_h"])
            area_groups = _cluster(checks, unit * LOCATION_SIZE * 0.7)
            for age in ages:
                info = images[age]
                base = _flatten(Image.open(maps.OUT.parent / info["image"]))
                inside, outside = [], []
                for g in area_groups:
                    if len(ages) > 1 and age not in g["ages"]:
                        continue
                    if g["pos"]:
                        x, y = _to_pixel(info, g["pos"][0], g["pos"][2])
                        if 0 <= x <= base.width and 0 <= y <= base.height:
                            inside.append((g, x, y))
                            continue
                    outside.append(g)
                label = "Elsewhere in this dungeon" if area in logic.DUNGEONS else "Inside buildings and grottos, and people"
                img, extra = _strip(base, outside, label)
                targets.append((age if len(ages) > 1 else None, img, inside + extra))
        else:
            base, px, scale = _plot_map(area, checks, marks.get(area, []))
            area_groups = _cluster(checks, LOCATION_SIZE * 0.7 / scale)
            inside, outside = [], []
            for g in area_groups:
                if g["pos"]:
                    x, y = px(g["pos"][0], g["pos"][2])
                    inside.append((g, x, y))
                else:
                    outside.append(g)
            img, extra = _strip(base, outside, "People and rewards")
            targets.append((None, img, inside + extra))
        for g in area_groups:
            g["name"] = _group_name(area, g)
            g["map_locations"] = []
            groups.append(g)
        area_maps[area] = []
        for age, img, spots in targets:
            map_id = f"{area}_{age}" if age else area
            buf = io.BytesIO()
            img.convert("RGB").save(buf, "JPEG", quality=85)
            files[f"images/maps/{map_id}.jpg"] = buf.getvalue()
            map_defs.append({"name": map_id, "location_size": LOCATION_SIZE, "location_border_thickness": 2,
                             "img": f"images/maps/{map_id}.jpg"})
            area_maps[area].append((age, map_id))
            for g, x, y in spots:
                g["map_locations"].append({"map": map_id, "x": round(x), "y": round(y)})
    seen = {}
    for g in groups:
        seen[g["name"]] = seen.get(g["name"], 0) + 1
        if seen[g["name"]] > 1:
            g["name"] = f"{g['name']} ({seen[g['name']]})"
    return map_defs, groups, area_maps


def _all_locations():
    import randomizer
    return randomizer.load_locations()


def _age_note(c):
    desc = _desc(c)
    return " (child)" if "as child" in desc else " (adult)" if "as adult" in desc else ""


def locations_json(groups, icons):
    out = []
    for g in groups:
        sections = []
        for c, label in zip(g["checks"], _labels(g)):
            c["section"] = f"@{g['name']}/{label}"
            opened, done = icons[_kind(c)[0]]
            sections.append({"name": label, "item_count": 1, "access_rules": [f"$rando|{c['rule_id']}"],
                             "chest_unopened_img": opened, "chest_opened_img": done})
        out.append({"name": g["name"], "sections": sections, "map_locations": g["map_locations"]})
    return out


def layouts_json(area_maps, key_codes, boss_codes):
    def area_view(area):
        views = area_maps[area]
        if len(views) == 1:
            return {"type": "map", "maps": [views[0][1]]}
        return {"type": "tabbed", "tabs": [{"title": age, "content": {"type": "map", "maps": [m]}} for age, m in views]}

    tabs = []
    placed = set()
    for region, areas in REGIONS:
        inner = [{"title": places.area_name(a), "content": area_view(a)} for a in areas if a in area_maps]
        placed.update(a for a in areas if a in area_maps)
        if inner:
            tabs.append({"title": region, "content": {"type": "tabbed", "tabs": inner}})
    rest = [a for a in area_maps if a not in placed]
    if rest:
        tabs.append({"title": "Other", "content": {"type": "tabbed", "tabs": [
            {"title": places.area_name(a), "content": area_view(a)} for a in rest]}})
    song_rows = [[s[1] for s in SONGS[:6]], [s[1] for s in SONGS[6:]]]
    side = [
        {"type": "group", "header": "Items", "dock": "top",
         "content": {"type": "itemgrid", "item_margin": "2,2", "item_size": ICON_SIZE, "rows": ITEM_ROWS}},
        {"type": "group", "header": "Songs", "dock": "top",
         "content": {"type": "itemgrid", "item_margin": "2,2", "item_size": ICON_SIZE, "rows": song_rows}},
    ]
    if key_codes or boss_codes:
        rows = [key_codes[i:i + 6] for i in range(0, len(key_codes), 6)] + [boss_codes[i:i + 6] for i in range(0, len(boss_codes), 6)]
        side.append({"type": "group", "header": "Keys", "dock": "top",
                     "content": {"type": "itemgrid", "item_margin": "2,2", "item_size": ICON_SIZE, "rows": rows}})
    return {
        "tracker_default": {"type": "dock", "content": [
            {"type": "dock", "dock": "left", "content": side},
            {"type": "tabbed", "tabs": tabs},
        ]},
        "tracker_broadcast": {"type": "itemgrid", "item_margin": "2,2", "item_size": ICON_SIZE,
                              "rows": ITEM_ROWS + song_rows},
    }


INIT_LUA = """Tracker:AddItems("items/items.json")
ScriptHost:LoadScript("scripts/logic.lua")
Tracker:AddMaps("maps/maps.json")
Tracker:AddLocations("locations/locations.json")
Tracker:AddLayouts("layouts/tracker.json")
"""


_ASSEMBLED = {}
WEB_VERSION = 2


def assemble(game, prep, progress=None):
    key = (id(game), id(prep), prep["seed"])
    if _ASSEMBLED.get("key") == key:
        return _ASSEMBLED["value"]
    files = {}
    if progress:
        progress("Pulling item icons from your game")
    item_list, tokens, counted, key_codes, boss_codes = items(game, prep, files)
    map_defs, groups, area_maps = build_maps(game, prep, files, progress)
    icons = _check_icons(game, {}, files)
    value = {"files": files, "items": item_list, "tokens": tokens, "counted": counted, "key_codes": key_codes,
             "boss_codes": boss_codes, "map_defs": map_defs, "groups": groups, "area_maps": area_maps,
             "icons": icons}
    _ASSEMBLED.clear()
    _ASSEMBLED.update(key=key, value=value)
    return value


def _labels(g):
    kinds = {}
    for c in g["checks"]:
        kinds[_kind(c)[1]] = kinds.get(_kind(c)[1], 0) + 1
    counter, out = {}, []
    for c in g["checks"]:
        kind_label = _kind(c)[1]
        if len(g["checks"]) == 1:
            out.append(kind_label)
            continue
        counter[kind_label] = counter.get(kind_label, 0) + 1
        out.append(kind_label + (f" {counter[kind_label]}" if kinds[kind_label] > 1 else "") + _age_note(c))
    return out


def _data_uri(path, data):
    import base64
    kind = "jpeg" if path.endswith(".jpg") else "png"
    return f"data:image/{kind};base64,{base64.b64encode(data).decode()}"


def web_data(game, prep, progress=None):
    a = assemble(game, prep, progress)
    if progress:
        progress("Writing the tracker logic")
    files = a["files"]
    images = {p: _data_uri(p, d) for p, d in files.items() if p.startswith("images/")}
    rules, index = [], {}

    def rule_id(text):
        if text not in index:
            index[text] = len(rules)
            rules.append(text)
        return index[text]

    maps_out = {}
    for m in a["map_defs"]:
        w, h = Image.open(io.BytesIO(files[m["img"]])).size
        maps_out[m["name"]] = {"img": m["img"], "w": w, "h": h}
    regions, placed = [], set()
    for region, areas in REGIONS:
        inner = [a_ for a_ in areas if a_ in a["area_maps"]]
        placed.update(inner)
        if inner:
            regions.append({"title": region, "areas": inner})
    rest = [a_ for a_ in a["area_maps"] if a_ not in placed]
    if rest:
        regions.append({"title": "Other", "areas": rest})
    areas = {area: {"title": places.area_name(area), "views": [[age, m] for age, m in views]}
             for area, views in a["area_maps"].items()}
    locations = []
    for g in a["groups"]:
        checks = [{"id": c["name"], "key": c["id"], "label": label, "rule": rule_id(c["rule"]), "kind": _kind(c)[0]}
                  for c, label in zip(g["checks"], _labels(g))]
        locations.append({"name": g["name"], "spots": [[s["map"], s["x"], s["y"]] for s in g["map_locations"]],
                          "checks": checks})
    events = [[name, rule_id(text)] for name, text in prep["events"].items()]
    song_rows = [[s[1] for s in SONGS[:6]], [s[1] for s in SONGS[6:]]]
    key_rows = ([a["key_codes"][i:i + 6] for i in range(0, len(a["key_codes"]), 6)]
                + [a["boss_codes"][i:i + 6] for i in range(0, len(a["boss_codes"]), 6)])
    grids = [{"title": "Items", "rows": ITEM_ROWS}, {"title": "Songs", "rows": song_rows}]
    if key_rows:
        grids.append({"title": "Keys", "rows": key_rows})
    return {"format": 1, "version": WEB_VERSION, "seed": prep["seed"], "images": images, "items": a["items"], "grids": grids,
            "base": prep["start"], "counted": [[code, toks] for code, toks in a["counted"]], "events": events,
            "rules": rules, "maps": maps_out, "regions": regions, "areas": areas, "locations": locations,
            "kinds": a["icons"], "location_size": LOCATION_SIZE}


def build(game, prep, progress=None):
    a = assemble(game, prep, progress)
    files = dict(a["files"])
    item_list, tokens, counted = a["items"], a["tokens"], a["counted"]
    key_codes, boss_codes = a["key_codes"], a["boss_codes"]
    map_defs, groups, area_maps = a["map_defs"], a["groups"], a["area_maps"]
    if progress:
        progress("Writing the tracker logic")
    files["manifest.json"] = json.dumps({
        "name": f"OoT Randomizer (Switch 2) - Seed {prep['seed']}", "game_name": GAME_NAME,
        "package_uid": UID, "package_version": str(prep["seed"]), "platform": "switch", "author": "Mr. Whispers",
        "variants": {"standard": {"display_name": "Map Tracker", "flags": []}},
    }, indent=1).encode()
    files["items/items.json"] = json.dumps(item_list, indent=1).encode()
    files["maps/maps.json"] = json.dumps(map_defs, indent=1).encode()
    files["scripts/logic.lua"] = logic_lua(prep, tokens, counted).encode()
    files["locations/locations.json"] = json.dumps(locations_json(groups, a["icons"]), indent=1).encode()
    files["layouts/tracker.json"] = json.dumps(layouts_json(area_maps, key_codes, boss_codes), indent=1).encode()
    files["scripts/init.lua"] = INIT_LUA.encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(files):
            z.writestr(path, files[path])
    return buf.getvalue()


def main():
    import argparse
    import sys
    sys.modules.setdefault("numba", None)
    import options as opts
    import randomizer
    from game import Game
    p = argparse.ArgumentParser()
    p.add_argument("--seed", default="424242")
    p.add_argument("--out", default="tracker_pack.zip")
    p.add_argument("--set", nargs="*", default=[], help="setting=value overrides")
    a = p.parse_args()
    choices = dict(opts.defaults(), seed=a.seed)
    for kv in a.set:
        k, v = kv.split("=", 1)
        choices[k] = {"true": True, "false": False}.get(v, v)
    result = randomizer.generate(opts.settings_from(choices))
    prep = prepare(result)
    data = build(Game(level=1), prep, print)
    Path(a.out).write_bytes(data)
    print(f"wrote {a.out} ({len(data) / 1e6:.1f} MB), {len(prep['checks'])} checks")


if __name__ == "__main__":
    main()
