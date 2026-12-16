import json
import math
import re
import shutil
import struct
from pathlib import Path

import numpy as np

import bfres
from bntx import Texture
from game import ROOT
from mod import mods_dir

BACKUPS = ROOT.parent / "Models" / "Lab" / "_backups"
MAX_VERTS = 65535
MAX_TEXTURES = 32
CELL_INSET = 0.02
WHITE, BLACK, FLAT = (255, 255, 255, 255), (0, 0, 0, 255), (128, 128, 128, 128)
HAIR_WORDS = ("hair", "bang", "fringe", "ponytail", "braid", "pigtail")
SKIN_WORDS = ("body", "skin")
SLOT_ORDER = ("Cloth", "Skirt", "Leather", "Panie", "Metal", "Face", "Skin", "Hair")
OVERLAY_MATERIALS = ("EyeShadow",)


class ExportError(Exception):
    pass


class TooLarge(ExportError):
    def __init__(self, message, ratio):
        super().__init__(message)
        self.ratio = ratio


def model_path(actor):
    return f"Model/{actor}.{actor}.bfres.zs"


def material_textures(game, d):
    out, pos = [], 0
    while (i := d.find(b"FMAT", pos)) >= 0:
        pos = i + 4
        table = struct.unpack_from("<Q", d, i + 0x20)[0]
        names = []
        for k in range(MAX_TEXTURES):
            ptr = struct.unpack_from("<Q", d, table + 8 * k)[0]
            if not 0 < ptr < len(d) - 2:
                break
            name = bfres._name(d, ptr)
            if f"Tex/{name}.bntx.zs" not in game.files:
                break
            names.append(name)
        out.append(names)
    return out


def kind_of(texture):
    m = re.search(r"_([A-Za-z0-9]+)(\.\d+)?$", texture)
    return m.group(1) if m else ""


def siblings(game, name):
    m = re.match(r"(.+)\.\d+$", name)
    if not m:
        return [name]
    return sorted({name} | {n[4:-8] for n in game.files
                            if re.fullmatch(rf"Tex/{re.escape(m.group(1))}\.\d+\.bntx\.zs", n)})


def mute_effects(game, names):
    files = {}
    for path in [f for f in game.files if f.startswith("ELink2/") and f.endswith(".belnk.zs")]:
        original = game.read(path)
        d = bytearray(original)
        for name in names:
            key = b"\x00" + name.encode() + b"\x00"
            i = d.find(key)
            if i < 0 or d.find(key, i + 1) >= 0:
                continue
            last = name[-1]
            muted = (name[:-1] + ("/" if last == "0" else ":")).encode()
            if b"\x00" + muted + b"\x00" in d:
                raise ExportError(f"Can't mute effect {name}.")
            d[i + 1:i + 1 + len(muted)] = muted
        if d != original:
            files[path] = bytes(d)
    return files


def target_slots(game, actor, model=None):
    d = game.read(model or model_path(actor))
    mats = material_textures(game, d)
    slots = {}
    for s in bfres.shapes(d):
        if s["skin"] < 2 or s["material"] >= len(mats) or any(k in s["name"] for k in OVERLAY_MATERIALS):
            continue
        own = [t for t in mats[s["material"]] if actor in t]
        alb = next((t for t in own if kind_of(t) == "Alb"), None)
        if alb is None:
            continue
        slot = slots.setdefault(alb, {"alb": alb, "material": s["name"].split("__", 1)[1], "shapes": [],
                                      "textures": set()})
        slot["shapes"].append(s)
        slot["textures"].update(own)
    for slot in slots.values():
        slot["shapes"].sort(key=lambda s: -s["count"])
        slot["textures"] = sorted(slot["textures"])
    return d, list(slots.values())


def slot_rank(slot, entry):
    mat = slot["material"].lower()
    if entry["hair"] and "hair" in mat:
        return -2
    if entry["skin"] and "skin" in mat:
        return -2
    for i, word in enumerate(SLOT_ORDER):
        if word.lower() in mat:
            return i + (5 if word in ("Hair", "Skin") and not (entry["hair"] or entry["skin"]) else 0)
    return len(SLOT_ORDER)


def load_image(parts_dir, name):
    if isinstance(parts_dir, dict):
        return parts_dir[name]
    return np.load(parts_dir / name)


def solid(color, size=8):
    return np.broadcast_to(np.array(color, np.uint8), (size, size, 4)).copy()


def opaque(img, keep_alpha):
    out = img.copy()
    if keep_alpha and (out[..., 3] < 250).mean() > 0.02:
        return out
    clear = out[..., 3] < 128
    if (~clear).any():
        out[clear, :3] = np.median(out[~clear][:, :3], 0).astype(np.uint8)
    out[..., 3] = 255
    return out


def normal_map(rgba):
    out = np.empty_like(rgba)
    out[..., 0] = out[..., 1] = out[..., 2] = rgba[..., 0]
    out[..., 3] = rgba[..., 1]
    return out


def entries_from(parts, parts_dir):
    entries = {}
    for p in parts:
        tex = p.get("textures", {})
        key = tex.get("BaseColor") or "color:" + ",".join(f"{c:.3f}" for c in p.get("color", (0.8, 0.8, 0.8, 1)))
        e = entries.setdefault(key, {"key": key, "parts": [], "tris": 0, "hair": False, "skin": False,
                                     "textures": tex, "color": p.get("color", (0.8, 0.8, 0.8, 1))})
        e["parts"].append(p)
        e["tris"] += len(p["faces"])
        label = f"{p['object']} {p['material']}".lower()
        e["hair"] |= any(w in label for w in HAIR_WORDS)
        e["skin"] |= any(w in label for w in SKIN_WORDS)
    return sorted(entries.values(), key=lambda e: -e["tris"])


def entry_image(entry, parts_dir, keep_alpha):
    tex = entry["textures"]
    if "BaseColor" in tex:
        img = load_image(parts_dir, tex["BaseColor"])
        if "Alpha" in tex:
            alpha = load_image(parts_dir, tex["Alpha"])
            if alpha.shape[:2] == img.shape[:2]:
                img = img.copy()
                img[..., 3] = alpha[..., 0]
        return opaque(img, keep_alpha)
    return solid(tuple(int(round(max(0.0, min(1.0, c)) ** (1 / 2.2) * 255)) if i < 3 else 255
                       for i, c in enumerate(entry["color"])))


def atlas(images, size):
    grid = math.ceil(math.sqrt(len(images)))
    cell = max(8, size // grid)
    from PIL import Image
    sheet = np.zeros((cell * grid, cell * grid, 4), np.uint8)
    sheet[..., 3] = 255
    for k, img in enumerate(images):
        r, c = divmod(k, grid)
        tile = np.asarray(Image.fromarray(np.ascontiguousarray(img), "RGBA").resize((cell, cell), Image.LANCZOS))
        sheet[r * cell:(r + 1) * cell, c * cell:(c + 1) * cell] = tile
    return sheet, grid


def place_uv(uv, k, grid):
    r, c = divmod(k, grid)
    u, v = uv[0] - math.floor(uv[0]), uv[1] - math.floor(uv[1])
    span = 1.0 - 2 * CELL_INSET
    return [(c + CELL_INSET + u * span) / grid, (r + CELL_INSET + v * span) / grid]


def split_piece(verts, faces):
    if len(verts) <= MAX_VERTS:
        return [{"verts": verts, "faces": faces}]
    pieces, remap, out_v, out_f = [], {}, [], []
    for f in faces:
        new = [i for i in f if i not in remap]
        if len(out_v) + len(new) > MAX_VERTS:
            pieces.append({"verts": out_v, "faces": out_f})
            remap, out_v, out_f = {}, [], []
        tri = []
        for i in f:
            if i not in remap:
                remap[i] = len(out_v)
                out_v.append(verts[i])
            tri.append(remap[i])
        out_f.append(tri)
    if out_f:
        pieces.append({"verts": out_v, "faces": out_f})
    return pieces


def build(game, actor, parts_dir, model=None, only=None, keep=()):
    parts = parts_dir["parts.json"] if isinstance(parts_dir, dict) else json.loads((parts_dir / "parts.json").read_text())
    d, slots = target_slots(game, actor, model)
    if only:
        slots = [s for s in slots if s["material"].startswith(tuple(only))]
    if not slots:
        raise ExportError("This character has no replaceable texture slots.")
    entries = entries_from(parts, parts_dir)
    if not entries:
        raise ExportError("The fitted model has no geometry to export.")
    if len(entries) > len(slots):
        groups = [[e] for e in entries[:len(slots) - 1]] + [entries[len(slots) - 1:]]
    else:
        groups = [[e] for e in entries]

    free = list(slots)
    plan = []
    for group in sorted(groups, key=lambda g: -sum(e["tris"] for e in g)):
        lead = group[0]
        need = sum(len(p["verts"]) for e in group for p in e["parts"])
        fits = [s for s in free if len(s["shapes"]) * MAX_VERTS >= need] or free
        slot = min(fits, key=lambda s: (slot_rank(s, lead), -len(s["shapes"])))
        free.remove(slot)
        plan.append((slot, group))

    replacements, files, summary = {}, {}, []
    for slot, group in plan:
        is_hair = "hair" in slot["material"].lower()
        images = [entry_image(e, parts_dir, is_hair) for e in group]
        alb_tex = Texture(game.read(f"Tex/{slot['alb']}.bntx.zs"))
        if len(group) == 1:
            sheet, grid = images[0], 1
        else:
            sheet, grid = atlas(images, max(alb_tex.width, alb_tex.height))
        chunks, current, used = [], {"verts": [], "faces": []}, 0
        for k, e in enumerate(group):
            for p in e["parts"]:
                verts = p["verts"]
                if grid > 1:
                    verts = [dict(v, uv=place_uv(v["uv"], k, grid)) for v in verts]
                for piece in split_piece(verts, [f for f in p["faces"] if len(set(f)) == 3]):
                    if used + len(piece["verts"]) > MAX_VERTS:
                        chunks.append(current)
                        current, used = {"verts": [], "faces": []}, 0
                    current["faces"] += [[i + used for i in f] for f in piece["faces"]]
                    current["verts"] += piece["verts"]
                    used += len(piece["verts"])
        chunks.append(current)
        if len(chunks) > len(slot["shapes"]):
            total = sum(len(c["verts"]) for c in chunks)
            raise TooLarge(f"Too much geometry for the {slot['material']} slot ({total:,} vertices). "
                           f"Reduce the model's detail.", len(slot["shapes"]) * MAX_VERTS / total)
        for shape, chunk in zip(slot["shapes"], chunks):
            replacements[shape["name"]] = chunk

        normal = None
        if len(group) == 1 and "Normal" in group[0]["textures"]:
            normal = normal_map(load_image(parts_dir, group[0]["textures"]["Normal"]))
        for name in [n for base in slot["textures"] for n in siblings(game, base)]:
            kind = kind_of(name)
            path = f"Tex/{name}.bntx.zs"
            t = alb_tex if name == slot["alb"] else Texture(game.read(path))
            rgba = {"Alb": sheet, "Nrm": normal if normal is not None else solid(FLAT), "AO": solid(WHITE),
                    "Mtl": solid(BLACK)}.get(kind)
            if rgba is None:
                rgba = solid(tuple(int(c) for c in t.read_level(0).reshape(-1, 4).mean(0).round()))
            t.replace(np.ascontiguousarray(rgba))
            files[path] = t.dumps()
        summary.append({"slot": slot["material"], "parts": [f"{p['object']} / {p['material']}"
                                                             for e in group for p in e["parts"]]})
    for s in bfres.shapes(d):
        if s["name"].split("__", 1)[-1].startswith(tuple(keep)) and s["name"] not in replacements:
            replacements[s["name"]] = bfres.KEEP
    try:
        files[model or model_path(actor)] = bfres.rebuild_geometry(d, replacements)
    except bfres.GeometryOverflow as e:
        raise TooLarge(f"The model is too large for this character's memory budget ({e}). "
                       f"Reduce its detail and try again.", e.ratio)
    return files, summary


def installed_mods():
    root = mods_dir()
    if not root.exists():
        return []
    mods = [p for p in root.iterdir() if (p / "romfs").exists()]
    return [p.name for p in sorted(mods, key=lambda p: p.stat().st_mtime, reverse=True)]


def install(game, files, mod, actor):
    romfs = mods_dir() / mod / "romfs"
    if not romfs.exists():
        raise ExportError(f"The seed '{mod}' isn't installed anymore.")
    backup = BACKUPS / mod / actor
    manifest_path = backup / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for path in files:
        if path in manifest:
            continue
        existing = romfs / path
        manifest[path] = existing.exists()
        if existing.exists():
            (backup / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(existing, backup / path)
    backup.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=1))
    try:
        for path, data in files.items():
            dst = romfs / path
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(game.compress(path, data) if path.endswith(".zs") else data)
    except PermissionError:
        raise ExportError("The game has these files open. Close the game (or quit to the title screen) "
                          "and export again.")
    return romfs


def restore(mod, actor):
    romfs = mods_dir() / mod / "romfs"
    backup = BACKUPS / mod / actor
    manifest_path = backup / "manifest.json"
    if not manifest_path.exists():
        return 0
    manifest = json.loads(manifest_path.read_text())
    try:
        for path, existed in manifest.items():
            dst = romfs / path
            if existed:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(backup / path, dst)
            elif dst.exists():
                dst.unlink()
    except PermissionError:
        raise ExportError("The game has these files open. Close the game and try again.")
    shutil.rmtree(backup)
    return len(manifest)


def has_backup(mod, actor):
    return (BACKUPS / mod / actor / "manifest.json").exists()
