import json
import os
import shutil
import struct
import zlib
from functools import lru_cache
from pathlib import Path

import byml
from game import TITLE_ID

RESTBL_PATH = "System/Resource/ResourceSizeTable.Product.111.Nin_Ounce_NVN2.rsizetable.zs"
COVER_PATH = Path(__file__).resolve().parent / "data" / "mod_files.json"


@lru_cache(maxsize=1)
def covered():
    """Every game file a mod can replace, whatever its settings (mod_files.py makes the list).

    Players unzip a new seed over the old one, so a file the old seed replaced and the new one doesn't would stay behind,
    while the new size table expects the game's own copy. An event file that doesn't fit isn't loaded, and every event
    that uses it breaks: in December 2026 that kept the Deku Tree's big chests shut and froze its blue warp. So each mod
    also carries the game's own copy of the files on this list that it leaves alone."""
    return tuple(json.loads(COVER_PATH.read_text(encoding="utf-8"))["files"])


def mods_dir():
    return Path(os.environ["APPDATA"]) / "lichii" / "load" / TITLE_ID


class ResourceSizeTable:
    def __init__(self, data):
        self.magic, self.version, self.str_size, crc_count, name_count = struct.unpack_from("<6sIIII", data)
        pos = 22
        self.crcs = {}
        for _ in range(crc_count):
            crc, size = struct.unpack_from("<II", data, pos)
            self.crcs[crc] = size
            pos += 8
        self.names = {}
        for _ in range(name_count):
            name = data[pos:pos + self.str_size].split(b"\0")[0].decode()
            self.names[name] = struct.unpack_from("<I", data, pos + self.str_size)[0]
            pos += self.str_size + 4

    def get(self, path):
        return self.names.get(path, self.crcs.get(zlib.crc32(path.encode())))

    def set(self, path, size):
        if path in self.names:
            self.names[path] = size
        else:
            self.crcs[zlib.crc32(path.encode())] = size

    def dumps(self):
        out = bytearray(struct.pack("<6sIIII", self.magic, self.version, self.str_size,
                                    len(self.crcs), len(self.names)))
        for crc in sorted(self.crcs):
            out += struct.pack("<II", crc, self.crcs[crc])
        for name in sorted(self.names):
            out += name.encode().ljust(self.str_size, b"\0") + struct.pack("<I", self.names[name])
        return bytes(out)


class ModBuilder:
    """Collects edited game files and writes them as a LayeredFS mod."""

    def __init__(self, game, name):
        self.game = game
        self.name = name
        self.files = {}
        self.restbl = ResourceSizeTable(game.read(RESTBL_PATH))
        self.loaded = {}
        self.plain = {}
        self.covers = set()  # game files carried as they are, because another seed could have replaced them
        self.replaced = []
        self.outside = {}  # the mod's files outside romfs (codepatch), by their path in the mod's folder

    def placement(self, path):
        if path not in self.loaded:
            root, version, endian = byml.loads(self.game.read(path))
            self.loaded[path] = (root, version, endian)
        return self.loaded[path][0]

    def _twin(self, path):
        if path.startswith("Event/EventFlow/") and path.endswith(".bfevfl.zs") and ".110." not in path:
            twin = path[: -len(".bfevfl.zs")] + ".110.bfevfl.zs"
            if twin in self.game.files:
                return twin
        return None

    def _store(self, path, data):
        twin = self._twin(path)
        if twin:
            self._store_one(twin, data)
        self._store_one(path, data)

    def _store_one(self, path, data):
        original = len(self.game.read(path))
        key = path[:-3] if path.endswith(".zs") else path
        entry = self.restbl.get(key)
        if entry is not None:
            need = len(data) * 3 // 2 if ".bfevfl" in path else len(data)
            self.restbl.set(key, max(entry, need + max(0, entry - original)))
        self.files[path] = self.game.compress(path, data) if path.endswith(".zs") else data
        self.plain[path] = data

    def put(self, path, data):
        self._store(path, data)

    def current(self, path):
        return self.plain.get(path) or self.game.read(path)

    def put_new(self, path, data, template):
        key = path[:-3] if path.endswith(".zs") else path
        tkey = template[:-3] if template.endswith(".zs") else template
        overhead = max(0, (self.restbl.get(tkey) or 0) - len(self.game.read(template)))
        self.restbl.set(key, len(data) + overhead)
        self.files[path] = self.game.compress(path, data) if path.endswith(".zs") else data

    def put_compressed(self, path, compressed, size):
        twin = self._twin(path)
        if twin:
            self._put_compressed_one(twin, compressed, size)
        self._put_compressed_one(path, compressed, size)

    def _put_compressed_one(self, path, compressed, size):
        original = len(self.game.read(path))
        key = path[:-3]
        entry = self.restbl.get(key)
        if entry is not None:
            self.restbl.set(key, max(entry, size + max(0, entry - original)))
        self.files[path] = compressed

    def finish(self, cover=True):
        """All of the mod's files. With cover, also the game's own copy of each file another seed could replace, so this
        mod can be unzipped over an older one (see covered)."""
        for path, (root, version, endian) in self.loaded.items():
            self._store(path, byml.dumps(root, version, endian))
        self.loaded = {}
        self.files[RESTBL_PATH] = self.game.compress(RESTBL_PATH, self.restbl.dumps())
        self.replaced = sorted(p for p in self.files if p in self.game.files and p not in self.covers)
        if cover:
            for path in covered():
                if path not in self.files and path in self.game.files:
                    self.files[path] = self.game.raw(path)
                    self.covers.add(path)
        return self.files

    def write(self):
        self.finish(cover=False)  # the old folder is deleted first, so nothing can be left behind
        target = mods_dir() / self.name
        if target.exists():
            shutil.rmtree(target)
        for path, data in [*((f"romfs/{p}", d) for p, d in self.files.items()), *self.outside.items()]:
            out = target / path
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
        return target
