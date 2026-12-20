import base64
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

import formats
import hints
import lab_web
import options as opts
import randomizer
import tracker_pack
from folder import FolderSource
from game import TITLE_ID, Game

NEEDED_PATH = Path(__file__).resolve().parent / "data" / "romfs_needed.json"
OUT_ZIP = "/tmp/mod.zip"
OUT_SPOILER = "/tmp/spoiler.txt"
OUT_TRACKER = "/tmp/tracker.zip"
OUT_WEB_TRACKER = "/tmp/webtracker.json"
TRACKER_FILE = "tracker.json"
UPDATE_FILES = ["GameData/GameDataList.Product.110.byml.zs", "Mals/USen.Product.110.sarc.zs"]
NEEDS_UPDATE = ("This copy of the game doesn't have the latest update installed. The randomizer is built for "
                "the updated game, so update it on your Switch 2, dump it again with the update included, "
                "and choose that instead.")

_game = None
_tracker = None


class JsFile:
    def __init__(self, reader, size, name):
        self.reader = reader
        self.size = size
        self.name = name
        self.pos = 0

    def seek(self, pos, whence=0):
        self.pos = pos if whence == 0 else self.pos + pos if whence == 1 else self.size + pos
        return self.pos

    def tell(self):
        return self.pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = max(0, min(n, self.size - self.pos))
        data = self.reader(self.pos, n).to_bytes() if n else b""
        self.pos += len(data)
        return data


def defaults():
    return json.dumps(opts.defaults())


def random_seed():
    return opts.random_seed()


def open_game(reader, size, name):
    global _game
    _game = None
    f = JsFile(reader, size, name)
    if f.read(4) != b"NUP\x01":
        info = formats.describe(f, size, name)
        return json.dumps({"found": False, "unsupported": True, "format": info["format"],
                           "contents": formats.summary(info), "diagnostics": info})
    f.seek(0)
    try:
        game = Game(f, level=9)
    except Exception as e:
        if re.search(r"NotReadableError|NotFoundError|SecurityError|could not be read", str(e)):
            raise ValueError("Your browser lost access to the file while reading it. This usually happens when the "
                             "file is in OneDrive or another cloud folder, on a USB drive, or was moved after you "
                             "picked it. Copy it to a normal folder on your PC and choose it again.") from e
        raise ValueError("This file could not be read as a .nup game file. It may be cut short from an unfinished "
                         "download or copy. Make sure it is a complete, unmodified .nup of Ocarina of Time.") from e
    base = game.nup.package("base")
    update = game.nup.package("update")
    if base is None and update is not None and f"{update.title_id & ~0xFFF:016X}" == TITLE_ID:
        raise ValueError("This .nup only has the game update in it, not the game itself. Dump the game "
                         "with its update included and choose that .nup instead.")
    if base is None or f"{base.title_id:016X}" != TITLE_ID:
        found = f" It's a different game (title ID {base.title_id:016X})." if base else ""
        raise ValueError(f"This file is not The Legend of Zelda: Ocarina of Time for Nintendo Switch 2.{found} "
                         f"Ocarina of Time's title ID is {TITLE_ID}.")
    check_update(game.files)
    version = re.search(r"\[v(\d+)\]", name)
    label = f"Update v{update.version}" if update else (f"Update v{version.group(1)}" if version else "Base game")
    _game = game
    lab_web.LAB.reset(game)
    return json.dumps({"found": True, "name": "The Legend of Zelda: Ocarina of Time",
                       "size_gb": round(size / 1e9, 1), "title_id": TITLE_ID, "version": label})


def check_update(files):
    if all(p in files for p in UPDATE_FILES):
        return
    versions = [int(m.group(1)) for p in files for m in [re.fullmatch(r"GameData/GameDataList\.Product\.(\d+)\.byml\.zs", p)] if m]
    if versions and max(versions) > 110:
        raise ValueError("This copy of the game has a newer update than the randomizer supports so far. "
                         "Support for it is being worked on.")
    raise ValueError(NEEDS_UPDATE)


def _needed():
    with open(NEEDED_PATH, encoding="utf-8") as f:
        return json.load(f)


def _superseded(path, files):
    m = re.fullmatch(r"(.+\.Product\.)(\d+)(\..+)", path)
    if not m:
        return False
    return any(n.startswith(m[1]) and n.endswith(m[3]) and (v := n[len(m[1]):-len(m[3])]).isdigit()
               and int(v) > int(m[2]) for n in files)


def open_folder(sizes_json, reader):
    global _game
    _game = None
    sizes = json.loads(sizes_json)
    needed = _needed()
    missing = [p for p in needed["files"] if p not in sizes and not _superseded(p, sizes)]
    if "Pack/ZsDic.pack.zs" not in sizes or len(missing) > len(needed["files"]) // 20:
        raise ValueError(f"This folder doesn't look like the RomFS of Ocarina of Time ({len(missing)} of "
                         f"{len(needed['files'])} needed files are missing). Choose the romfs folder you extracted "
                         f"from the game.")
    check_update(sizes)
    if missing:
        raise ValueError(f"This RomFS folder is missing {len(missing)} game file(s) the "
                         f"randomizer needs (for example {missing[0]}). The extraction probably didn't finish or "
                         f"only part of the folder was copied. Extract the RomFS again, or use a .nup file instead.")
    source = FolderSource(sizes, reader)
    game = Game(source=source, level=9)
    versions = needed.get("versions", {})
    hashes = {}
    for path in versions.get("probes", []):
        if path in sizes:
            hashes[path] = hashlib.sha256(source.read(source.entries[path])).hexdigest()
    label = next((name for name, known in versions.get("known", {}).items()
                  if all(hashes.get(p) == h for p, h in known.items())), None)
    _game = game
    lab_web.LAB.reset(game)
    return json.dumps({"found": True, "name": "The Legend of Zelda: Ocarina of Time", "size_gb": None,
                       "source": "Extracted RomFS folder", "title_id": TITLE_ID,
                       "version": label or "Unknown version", "known_version": bool(label),
                       "missing": missing[:50], "hashes": hashes})


def settings_string(options):
    """The settings string for these options, as the randomizer page makes it: every setting and the cosmetics, without
    the seed, as base64 JSON with the padding left off."""
    out = {k: v for k, v in options.items() if k not in ("seed", "cosmetics", "custom_models")}
    out["cosmetics"] = options.get("cosmetics") or {}
    return base64.b64encode(json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode()).decode().rstrip("=")


def generate(options_json, progress):
    if _game is None:
        raise ValueError("Choose your game file first.")
    options = opts.clean(json.loads(options_json))
    made_with = settings_string(options)
    custom =[k for k in options.pop("custom_models", None) or [] if isinstance(k, str) and k in lab_web.LAB.fits]
    cosmetics = dict(options.get("cosmetics") or {})
    for key in custom:
        for slot in lab_web.TARGETS[key].get("replaces", []):
            cosmetics.pop(slot, None)
    options["cosmetics"] = cosmetics
    settings = opts.settings_from(options)
    progress("Shuffling items and checking that the seed can be beaten")
    global _tracker
    _tracker = None
    result = randomizer.generate(settings)
    _tracker = tracker_pack.prepare(result)
    builder = randomizer.build_mod(_game, result, progress)
    if custom:
        result.cosmetics.update(lab_web.LAB.apply(builder, custom, progress))
    progress("Packing the mod")
    files = builder.finish()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for path in sorted(files):
            z.writestr(f"{settings.mod_name}/romfs/{path}", files[path])
        for path in sorted(builder.outside):
            z.writestr(f"{settings.mod_name}/{path}", builder.outside[path])
        # The settings string and verification code let the Spoiler Log page make this seed's log from the mod alone.
        code = randomizer.code_key(randomizer.verification_code(result))
        z.writestr(f"{settings.mod_name}/{TRACKER_FILE}",
                   json.dumps({"format": 1, "tracker": _tracker, "settings": made_with, "code": code}),
                   compress_type=zipfile.ZIP_DEFLATED)
    with open(OUT_ZIP, "wb") as f:
        f.write(buf.getbuffer())
    with open(OUT_SPOILER, "w", encoding="utf-8") as f:
        f.write(randomizer.spoiler(result))
    return json.dumps(opts.summary(result))


def spoiler_only(options_json, progress):
    """A seed's spoiler log, made again from its seed and settings string. Placing the items doesn't read the game, so
    the spoiler page works without a game file."""
    settings = opts.settings_from(json.loads(options_json))
    progress("Shuffling items and checking that the seed can be beaten")
    result = randomizer.generate(settings)
    # The mod places its hints while it's built. Here they come from the saved list of Gossip Stones, the same as the game's.
    _, result.hints = hints.build(result, None, settings.hints, randomizer.collect)
    return json.dumps({**opts.summary(result), "spoiler": randomizer.spoiler(result)})


def tracker(progress):
    if _game is None or _tracker is None:
        raise ValueError("Make a seed first, then download its tracker pack.")
    data = tracker_pack.build(_game, _tracker, progress)
    with open(OUT_TRACKER, "wb") as f:
        f.write(data)
    return json.dumps({"seed": _tracker["seed"]})


def web_tracker(progress):
    if _game is None or _tracker is None:
        raise ValueError("Make a seed first, then open its tracker.")
    data = tracker_pack.web_data(_game, _tracker, progress)
    with open(OUT_WEB_TRACKER, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return json.dumps({"seed": _tracker["seed"]})


def track_zip(data):
    global _tracker
    raw = data.to_bytes() if hasattr(data, "to_bytes") else bytes(data)
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as e:
        raise ValueError("That file isn't a .zip. Pick the mod .zip you downloaded for this seed.") from e
    names = [n for n in z.namelist() if n.rsplit("/", 1)[-1] == TRACKER_FILE]
    if not names:
        if any("/romfs/" in n for n in z.namelist()):
            raise ValueError("This mod was made before trackers were added, so it doesn't know its checks. Put "
                             "in its seed and settings string above and pick Tracker only instead.")
        raise ValueError("That .zip isn't a mod from this randomizer. Pick the mod .zip you downloaded for "
                         "this seed.")
    saved = json.loads(z.read(names[-1]))
    found = saved.get("tracker") or saved.get("prep")
    if saved.get("format") != 1 or not found:
        raise ValueError("This mod was made by a newer version of the randomizer. Reload the page and try again.")
    _tracker = found
    return json.dumps({"seed": _tracker["seed"]})


def track_seed(options_json, progress):
    global _tracker
    if _game is None:
        raise ValueError("Choose your game file first.")
    settings = opts.settings_from(json.loads(options_json))
    progress("Working out the checks for this seed")
    _tracker = tracker_pack.prepare(randomizer.generate(settings))
    return json.dumps({"seed": _tracker["seed"]})


def lab_targets():
    return json.dumps(lab_web.targets())


def lab_target(key, progress):
    return json.dumps(lab_web.LAB.target(key).payload(progress))


def lab_fit(key, data, name, progress):
    raw = data.to_bytes() if hasattr(data, "to_bytes") else bytes(data)
    return json.dumps(lab_web.LAB.fit(key, raw, name, progress))


def lab_drop(key):
    lab_web.LAB.drop(key)
    return "{}"
