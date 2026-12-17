import base64
import io
import json
import re
import struct
from pathlib import PurePath

import numpy as np
from PIL import Image

import bfres
import lab_export
from bntx import Texture

TARGETS = {
    "link_child": {"actor": "Player_Child", "label": "Young Link", "desc": "Player · Child",
                   "replaces": ["child_model"]},
    "link_adult": {"actor": "Player_Adult", "label": "Adult Link", "desc": "Player · Adult",
                   "replaces": ["adult_model"]},
    "zelda": {"actor": "Npc_Hylia_WU_Zelda_Child", "label": "Young Zelda", "desc": "Child · Castle Courtyard",
              "replaces": ["zelda_child_model", "zelda_child_outfit"]},
    "impa": {"actor": "Npc_Hylia_WU_Impa", "label": "Impa", "desc": "Adult · Hyrule Castle"},
    "navi": {"actor": "Npc_Navi", "label": "Navi", "desc": "Fairy · Any model or image", "kind": "prop",
             "models": ["Model/Npc_Navi.Npc_Navi.bfres.zs", "Model/Npc_Navi.Dm_Npc_Navi.bfres.zs"],
             "only": ["Mt_Body"], "keep": ["Mt_Wings"],
             "mute": ["Npc_Navi_Wait_00", "Npc_Navi_Wait_01", "Npc_Navi_Talk_00", "Npc_Navi_Talk_01"]},
}
BUDGET_SHARE = 0.92
PREVIEW_TEXTURE = 512
MAX_TEXTURE = 2048
PROP_SIZE = 0.2
EXPORT_ATTEMPTS = 4
EXPORT_MARGIN = 0.93
DECIMATE_MARGIN = 0.95
STRETCH = (0.5, 2.0)
SPHERE = (48, 24)
NEAREST_SHARPNESS = 4.0
MODEL_TYPES = (".glb", ".gltf", ".vrm")
IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
PREFIXES = ("def-", "mixamorig:", "mixamorig_", "mixamorig", "j_bip_", "valvebiped.bip01_", "bip01_", "bip01 ",
            "cc_base_", "bip_")
SIDE = re.compile(r"(?:^|[\s._\-:])(l|r|left|right)(?=$|[\s._\-:\d])")
FINGERS = (("thumb", "A"), ("index", "B"), ("middle", "C"), ("ring", "D"), ("pinky", "E"), ("little", "E"))
LIMBS = {"clav": "Clavicle_{s}", "upper": "Arm_1_{s}", "fore": "Arm_2_{s}", "hand": "Wrist_{s}",
         "thigh": "Leg_1_{s}", "shin": "Leg_2_{s}", "foot": "Ankle_{s}", "toe": "Toe_{s}"}
CHAIN = {"clav": "upper", "upper": "fore", "fore": "hand", "thigh": "shin", "shin": "foot", "foot": "toe"}
INHERIT = {"hand": "fore", "toe": "foot", "foot": "shin"}
SEGMENTS = [("Waist", "Spine_1"), ("Spine_1", "Spine_2"), ("Spine_2", "Neck"), ("Neck", "Head"), ("Head", None)] + [
    (a.format(s=s), b.format(s=s) if b else None) for s in "LR" for a, b in (
        ("Clavicle_{s}", "Arm_1_{s}"), ("Arm_1_{s}", "Arm_2_{s}"), ("Arm_2_{s}", "Wrist_{s}"), ("Wrist_{s}", None),
        ("Leg_1_{s}", "Leg_2_{s}"), ("Leg_2_{s}", "Ankle_{s}"), ("Ankle_{s}", "Toe_{s}"), ("Toe_{s}", None))]
COMPONENT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class FitError(Exception):
    pass


def targets():
    return [{"id": k, "label": v["label"], "desc": v["desc"], "kind": v.get("kind", "body"),
             "replaces": v.get("replaces", [])} for k, v in TARGETS.items()]


def _b64(array, dtype):
    return base64.b64encode(np.ascontiguousarray(array, dtype).tobytes()).decode()


def _png(rgba):
    img = Image.fromarray(np.ascontiguousarray(rgba, np.uint8), "RGBA")
    img.thumbnail((PREVIEW_TEXTURE, PREVIEW_TEXTURE))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def _unit(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n > 1e-12, n, 1.0)


def _align(a, b):
    a, b = _unit(np.asarray(a, float)), _unit(np.asarray(b, float))
    v, c = np.cross(a, b), float(np.dot(a, b))
    if c < -0.999999:
        axis = _unit(np.cross(a, [1.0, 0.0, 0.0] if abs(a[0]) < 0.9 else [0.0, 1.0, 0.0]))
        return 2 * np.outer(axis, axis) - np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def _affine(m, t):
    out = np.eye(4)
    out[:3, :3], out[:3, 3] = m, t
    return out


class Target:
    def __init__(self, game, key):
        info = TARGETS[key]
        self.key, self.info, self.game = key, info, game
        self.actor = info["actor"]
        self.paths = info.get("models", [lab_export.model_path(self.actor)])
        self.data = game.read(self.paths[0])
        skel = bfres.skeleton(self.data)
        bones = skel["bones"]
        at = {b["index"]: i for i, b in enumerate(bones)}
        self.names = [b["name"] for b in bones]
        self.index = {n: i for i, n in enumerate(self.names)}
        self.parents = [at[b["parent"]] if b["parent"] >= 0 else -1 for b in bones]
        self.children = [[] for _ in bones]
        for i, p in enumerate(self.parents):
            if p >= 0:
                self.children[p].append(i)
        self.worlds = np.array([bfres.bind_world(skel, n) for n in self.names], float)
        self.mtx = np.array([at[i] for i in skel["mtx"]], int)
        self.smooth = {self.names[self.mtx[i]] for i in range(skel["smooth"])}
        self.T = {n: self.worlds[i, :3, 3] for i, n in enumerate(self.names)}
        self.budget, self.max_verts = self._limits()
        self.fallback = "Spine_2" if "Spine_2" in self.smooth else sorted(self.smooth)[0]
        self._meshes = None
        self._payload = None

    def _limits(self):
        keep = tuple(self.info.get("keep", ()))
        tris, verts = [], []
        for path in self.paths:
            d = self.data if path == self.paths[0] else self.game.read(path)
            sections = bfres.rlt_sections(d)
            room = sections[1][1]
            vroom = sections[2][0] + sections[2][1] - sections[1][0] - room
            shapes = bfres.shapes(d)
            kept = [s for s in shapes if keep and s["name"].split("__", 1)[-1].startswith(keep)]
            room -= sum(len(bfres.indices(d, s)) * 2 + bfres.BUFFER_ALIGN for s in kept)
            vroom -= sum(s["count"] * s["stride"] + bfres.BUFFER_ALIGN for s in kept)
            stride = max(s["stride"] for s in shapes if s not in kept)
            tris.append(int(room // 6 * BUDGET_SHARE))
            verts.append(int(vroom // stride * BUDGET_SHARE))
        return min(tris), min(verts)

    @property
    def kind(self):
        return self.info.get("kind", "body")

    def skin_bone(self, name):
        if name in self.smooth:
            return name
        i = self.index.get(name)
        if i is None:
            return self.fallback
        k = i
        while len(self.children[k]) == 1:
            k = self.children[k][0]
            if self.names[k] in self.smooth:
                return self.names[k]
        k = self.parents[i]
        while k >= 0:
            if self.names[k] in self.smooth:
                return self.names[k]
            k = self.parents[k]
        return self.fallback

    def _skin(self, s):
        d, n = self.data, s["count"]
        groups = [k for k in ("_i0", "_i1") if k in s["attrs"]]
        if not groups:
            return np.zeros((n, 4), int) + self.index.get("Root", 0), np.tile([1.0, 0, 0, 0], (n, 1))
        idx, wts = [], []
        for k in groups:
            i = np.array(bfres.attribute(d, s, k), float).reshape(n, -1).astype(int)
            wk = "_w" + k[2:]
            if wk in s["attrs"] and s["skin"] > 1:
                w = np.array(bfres.attribute(d, s, wk), float).reshape(n, -1)[:, :i.shape[1]]
            else:
                w = np.zeros(i.shape)
                w[:, 0] = 1.0 if not wts else 0.0
            idx.append(i)
            wts.append(w)
        idx, wts = np.concatenate(idx, 1), np.concatenate(wts, 1)
        if s["skin"] <= 1:
            wts = np.zeros(idx.shape)
            wts[:, 0] = 1.0
        order = np.argsort(-wts, 1)[:, :4]
        idx = np.take_along_axis(idx, order, 1)
        wts = np.take_along_axis(wts, order, 1)
        if idx.shape[1] < 4:
            pad = 4 - idx.shape[1]
            idx = np.pad(idx, ((0, 0), (0, pad)))
            wts = np.pad(wts, ((0, 0), (0, pad)))
        wts = wts / np.maximum(wts.sum(1, keepdims=True), 1e-9)
        return self.mtx[np.clip(idx, 0, len(self.mtx) - 1)], wts

    def meshes(self):
        if self._meshes is not None:
            return self._meshes
        d = self.data
        mats = lab_export.material_textures(self.game, d)
        out = []
        for s in bfres.shapes(d):
            if "EyeShadow" in s["name"] or not s["lods"] or "_p0" not in s["attrs"]:
                continue
            n = s["count"]
            p = np.array(bfres.attribute(d, s, "_p0"), float).reshape(n, -1)[:, :3]
            nrm = (np.array(bfres.attribute(d, s, "_n0"), float).reshape(n, -1)[:, :3]
                   if "_n0" in s["attrs"] else np.tile([0.0, 1.0, 0.0], (n, 1)))
            uv = (np.array(bfres.attribute(d, s, "_u0"), float).reshape(n, -1)[:, :2]
                  if "_u0" in s["attrs"] else np.zeros((n, 2)))
            bones, weights = self._skin(s)
            if s["skin"] == 1:
                w = self.worlds[bones[:, 0]]
                p = np.einsum("nij,nj->ni", w[:, :3, :3], p) + w[:, :3, 3]
                nrm = np.einsum("nij,nj->ni", w[:, :3, :3], nrm)
            names = mats[s["material"]] if s["material"] < len(mats) else []
            tex = next((t for t in names if lab_export.kind_of(t) == "Alb"), None)
            out.append({"name": s["name"], "material": s["name"].split("__", 1)[-1], "position": p,
                        "normal": _unit(nrm), "uv": uv, "index": np.array(bfres.indices(d, s), np.uint32),
                        "bones": bones, "weights": weights, "tex": tex})
        self._meshes = out
        return out

    def height(self):
        return max(float(m["position"][:, 1].max()) for m in self.meshes())

    def _texture(self, name):
        t = Texture(self.game.read(f"Tex/{name}.bntx.zs"))
        level = 0
        while level + 1 < t.mips and max(t.width, t.height) >> (level + 1) >= PREVIEW_TEXTURE:
            level += 1
        return _png(t.read_level(level))

    def payload(self, progress=None):
        if self._payload is not None:
            return self._payload
        meshes = self.meshes()
        textures = {}
        for m in meshes:
            if m["tex"] and m["tex"] not in textures and f"Tex/{m['tex']}.bntx.zs" in self.game.files:
                if progress:
                    progress(f"Reading {self.info['label']}'s textures ({len(textures) + 1})")
                try:
                    textures[m["tex"]] = self._texture(m["tex"])
                except Exception:
                    pass
        self._payload = {
            "id": self.key, "label": self.info["label"], "kind": self.kind, "budget": self.budget,
            "bones": [{"name": n, "parent": self.parents[i], "matrix": self.worlds[i].ravel().tolist(),
                       "skin": n in self.smooth} for i, n in enumerate(self.names)],
            "meshes": [_mesh_json(m) for m in meshes], "textures": textures,
            "height": round(self.height(), 4),
            "verts": int(sum(len(m["position"]) for m in meshes)),
            "tris": int(sum(len(m["index"]) // 3 for m in meshes)),
        }
        return self._payload


def _mesh_json(m):
    return {"name": m["name"], "material": m["material"], "tex": m.get("tex"),
            "position": _b64(m["position"], np.float32), "normal": _b64(m["normal"], np.float32),
            "uv": _b64(m["uv"], np.float32), "index": _b64(m["index"], np.uint32),
            "skinIndex": _b64(m["bones"], np.uint16), "skinWeight": _b64(m["weights"], np.float32)}


def _node_matrix(node):
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    x, y, z, w = node.get("rotation", (0.0, 0.0, 0.0, 1.0))
    r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    return _affine(r * np.array(node.get("scale", (1.0, 1.0, 1.0))), node.get("translation", (0.0, 0.0, 0.0)))


class Gltf:
    def __init__(self, data):
        data = bytes(data)
        binary = None
        if data[:4] == b"glTF":
            length = struct.unpack_from("<I", data, 8)[0]
            pos, doc = 12, None
            while pos + 8 <= min(length, len(data)):
                size, kind = struct.unpack_from("<II", data, pos)
                chunk = data[pos + 8:pos + 8 + size]
                if kind == 0x4E4F534A:
                    doc = json.loads(chunk.decode("utf-8"))
                elif kind == 0x004E4942:
                    binary = chunk
                pos += 8 + size
            if doc is None:
                raise FitError("This .glb file has no scene data.")
        else:
            try:
                doc = json.loads(data.decode("utf-8-sig"))
            except (UnicodeDecodeError, ValueError):
                raise FitError("This file couldn't be read as a glTF model.")
        self.doc = doc
        self.buffers = []
        for b in doc.get("buffers", []):
            uri = b.get("uri")
            if uri is None:
                self.buffers.append(binary or b"")
            elif uri.startswith("data:"):
                self.buffers.append(base64.b64decode(uri.split(",", 1)[1]))
            else:
                raise FitError("This .gltf points to separate files, which the browser can't open together. "
                               "Export it as a single .glb file instead (in Blender: File > Export > glTF Binary).")
        self._images = {}

    def view(self, index):
        bv = self.doc["bufferViews"][index]
        buf = self.buffers[bv["buffer"]]
        start = bv.get("byteOffset", 0)
        return buf[start:start + bv["byteLength"]], bv.get("byteStride")

    def accessor(self, index):
        a = self.doc["accessors"][index]
        width, dtype, count = WIDTH[a["type"]], np.dtype(COMPONENT[a["componentType"]]), a["count"]
        if "bufferView" in a and count:
            raw, stride = self.view(a["bufferView"])
            item = width * dtype.itemsize
            stride = stride or item
            start = a.get("byteOffset", 0)
            need = start + (count - 1) * stride + item
            if need > len(raw):
                raise FitError("This model file is damaged (an accessor runs past its buffer).")
            block = np.frombuffer(raw, np.uint8, need - start, start)
            rows = np.lib.stride_tricks.as_strided(block, (count, item), (stride, 1))
            out = np.ascontiguousarray(rows).view(dtype).reshape(count, width)
        else:
            out = np.zeros((count, width), dtype)
        sparse = a.get("sparse")
        if sparse:
            out = out.copy()
            ix = sparse["indices"]
            iraw, _ = self.view(ix["bufferView"])
            idx = np.frombuffer(iraw, COMPONENT[ix["componentType"]], sparse["count"], ix.get("byteOffset", 0))
            vals = sparse["values"]
            vraw, _ = self.view(vals["bufferView"])
            out[idx.astype(int)] = np.frombuffer(vraw, dtype, sparse["count"] * width,
                                                 vals.get("byteOffset", 0)).reshape(-1, width)
        if a.get("normalized") and dtype.kind in "iu":
            return np.maximum(out.astype(float) / np.iinfo(dtype).max, -1.0)
        return out.astype(float) if dtype.kind == "f" else out.astype(np.int64)

    def image(self, texture):
        tex = self.doc.get("textures", [])[texture]
        source = tex.get("source")
        for ext in tex.get("extensions", {}).values():
            source = ext.get("source", source) if source is None else source
        if source is None:
            return None
        if source not in self._images:
            img = self.doc["images"][source]
            try:
                if "bufferView" in img:
                    raw = self.view(img["bufferView"])[0]
                elif img.get("uri", "").startswith("data:"):
                    raw = base64.b64decode(img["uri"].split(",", 1)[1])
                else:
                    raw = None
                if raw is None:
                    self._images[source] = None
                else:
                    pic = Image.open(io.BytesIO(bytes(raw))).convert("RGBA")
                    pic.thumbnail((MAX_TEXTURE, MAX_TEXTURE))
                    self._images[source] = np.asarray(pic, np.uint8).copy()
            except Exception:
                self._images[source] = None
        return self._images[source]

    def scene(self):
        doc = self.doc
        nodes = doc.get("nodes", [])
        parent = {}
        for i, n in enumerate(nodes):
            for c in n.get("children", []):
                parent[c] = i
        scenes = doc.get("scenes", [])
        roots = (scenes[doc.get("scene", 0)].get("nodes", []) if scenes
                 else [i for i in range(len(nodes)) if i not in parent])
        world, stack = {}, [(r, np.eye(4)) for r in roots]
        while stack:
            i, up = stack.pop()
            world[i] = up @ _node_matrix(nodes[i])
            stack.extend((c, world[i]) for c in nodes[i].get("children", []))
        joint_set = {j for skin in doc.get("skins", []) for j in skin.get("joints", [])}
        joints = {}
        for j in joint_set:
            if j not in world:
                continue
            p = parent.get(j)
            while p is not None and p not in joint_set:
                p = parent.get(p)
            joints[j] = {"name": nodes[j].get("name") or f"joint{j}", "parent": p, "pos": world[j][:3, 3].copy()}
        parts, skipped, textured = [], 0, False
        for i in world:
            node = nodes[i]
            if "mesh" not in node:
                continue
            mesh = doc["meshes"][node["mesh"]]
            skin = doc["skins"][node["skin"]] if "skin" in node and doc.get("skins") else None
            anchor = parent.get(i)
            while anchor is not None and anchor not in joints:
                anchor = parent.get(anchor)
            for k, prim in enumerate(mesh.get("primitives", [])):
                attrs = prim.get("attributes", {})
                if prim.get("mode", 4) != 4 or "POSITION" not in attrs:
                    skipped += 1
                    continue
                p = self.accessor(attrs["POSITION"])[:, :3]
                n = len(p)
                if not n:
                    continue
                normal = self.accessor(attrs["NORMAL"])[:, :3] if "NORMAL" in attrs else None
                uv = self.accessor(attrs["TEXCOORD_0"])[:, :2] if "TEXCOORD_0" in attrs else np.zeros((n, 2))
                faces = (self.accessor(prim["indices"]).ravel() if "indices" in prim else np.arange(n))
                faces = faces[:len(faces) // 3 * 3].reshape(-1, 3).astype(np.int64)
                faces = faces[(faces < n).all(1)]
                jn, w = np.full((n, 4), -1, np.int64), np.zeros((n, 4))
                if skin and "JOINTS_0" in attrs and "WEIGHTS_0" in attrs:
                    ids = np.array(skin["joints"], np.int64)
                    raw_j = self.accessor(attrs["JOINTS_0"])[:, :4].astype(np.int64)
                    raw_w = self.accessor(attrs["WEIGHTS_0"])[:, :4]
                    raw_j = np.clip(raw_j, 0, len(ids) - 1)
                    ibm = (self.accessor(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
                           if "inverseBindMatrices" in skin else np.tile(np.eye(4), (len(ids), 1, 1)))
                    mats = np.array([world.get(int(j), np.eye(4)) for j in ids]) @ ibm
                    total = raw_w.sum(1, keepdims=True)
                    raw_w = np.where(total > 1e-9, raw_w / np.maximum(total, 1e-9), 0.0)
                    blend = np.einsum("nk,nkij->nij", raw_w, mats[raw_j])
                    loose = total[:, 0] <= 1e-9
                    blend[loose] = world[i]
                    jn, w = ids[raw_j], raw_w
                    jn[w <= 0] = -1
                else:
                    blend = np.broadcast_to(world[i], (n, 4, 4))
                    if anchor is not None:
                        jn[:, 0], w[:, 0] = anchor, 1.0
                pos = np.einsum("nij,nj->ni", blend[:, :3, :3], p) + blend[:, :3, 3]
                if normal is not None:
                    normal = _unit(np.einsum("nij,nj->ni", blend[:, :3, :3], normal))
                mat = doc["materials"][prim["material"]] if "material" in prim and doc.get("materials") else {}
                pbr = mat.get("pbrMetallicRoughness", {})
                color = tuple(pbr.get("baseColorFactor", (1.0, 1.0, 1.0, 1.0)))
                image = self.image(pbr["baseColorTexture"]["index"]) if "baseColorTexture" in pbr else None
                if image is not None:
                    textured = True
                    if any(abs(c - 1.0) > 1e-3 for c in color):
                        image = (image * np.array([c ** (1 / 2.2) for c in color[:3]] + [color[3]])).clip(0, 255)
                        image = image.astype(np.uint8)
                parts.append({"name": node.get("name") or mesh.get("name") or f"mesh{i}_{k}",
                              "material": mat.get("name", ""), "P": pos, "N": normal, "UV": uv, "F": faces,
                              "J": jn, "W": w, "image": image, "color": color,
                              "alpha": mat.get("alphaMode", "OPAQUE") != "OPAQUE"})
        if not parts:
            raise FitError("This file has no triangle meshes to fit.")
        return {"parts": parts, "joints": joints, "skipped": skipped, "textured": textured}


def image_ball(data):
    try:
        pic = Image.open(io.BytesIO(bytes(data))).convert("RGBA")
    except Exception:
        raise FitError("This image couldn't be opened.")
    pic.thumbnail((MAX_TEXTURE, MAX_TEXTURE))
    img = np.asarray(pic, np.uint8).copy()
    h, w = img.shape[:2]
    su, sv = (h / w, 1.0) if w >= h else (1.0, w / h)
    seg, rings = SPHERE
    theta = np.linspace(0, np.pi, rings + 1)
    phi = np.linspace(0, 2 * np.pi, seg + 1)
    t, f = np.meshgrid(theta, phi, indexing="ij")
    p = np.stack([np.sin(t) * np.cos(f), np.cos(t), np.sin(t) * np.sin(f)], -1).reshape(-1, 3)
    side = np.where(p[:, 2] >= 0, 1.0, -1.0)
    uv = np.stack([0.5 + p[:, 0] * 0.5 * su * side, 1 - (0.5 + p[:, 1] * 0.5 * sv)], -1)
    faces = []
    for r in range(rings):
        for c in range(seg):
            a, b = r * (seg + 1) + c, (r + 1) * (seg + 1) + c
            faces += [[a, a + 1, b], [a + 1, b + 1, b]]
    return {"parts": [{"name": "Image", "material": "Image", "P": p, "N": p.copy(), "UV": uv,
                       "F": np.array(faces, np.int64), "J": np.full((len(p), 4), -1, np.int64),
                       "W": np.zeros((len(p), 4)), "image": img, "color": (1.0, 1.0, 1.0, 1.0), "alpha": False}],
            "joints": {}, "skipped": 0, "textured": True}


def parse_name(name):
    n = name.lower()
    for p in PREFIXES:
        if n.startswith(p):
            n = n[len(p):]
            break
    side = None
    if n.startswith("left"):
        side, n = "L", n[4:]
    elif n.startswith("right"):
        side, n = "R", n[5:]
    else:
        m = SIDE.search(n)
        if m:
            side = "L" if m.group(1) in ("l", "left") else "R"
            n = n[:m.start()] + n[m.end():]
    return side, re.sub(r"[\s._\-:]+", "", n)


def kind_of(core):
    if core.endswith("end") or "tip" in core or "nub" in core or core.startswith("armature"):
        return None
    if "toe" in core:
        return ("toe", None)
    for key, letter in FINGERS:
        if key in core:
            return ("finger", letter)
    if "finger" in core or "digit" in core:
        return ("finger", None)
    if "palm" in core or "metacarpal" in core:
        return ("palm", None)
    if "jaw" in core:
        return ("jaw", None)
    if "eye" in core and not any(k in core for k in ("lid", "brow", "lash")):
        return ("eye", None)
    if "hair" in core:
        return ("hair", None)
    if any(k in core for k in ("forearm", "lowerarm", "elbow")):
        return ("fore", None)
    if any(k in core for k in ("upperarm", "uparm")) or core.startswith("arm"):
        return ("upper", None)
    if "hand" in core or "wrist" in core:
        return ("hand", None)
    if any(k in core for k in ("clavicle", "shoulder", "collar")):
        return ("clav", None)
    if any(k in core for k in ("thigh", "upleg", "upperleg")):
        return ("thigh", None)
    if any(k in core for k in ("shin", "calf", "lowerleg", "knee")) or core.startswith("leg"):
        return ("shin", None)
    if "ball" in core:
        return ("toe", None)
    if any(k in core for k in ("foot", "ankle", "heel")):
        return ("foot", None)
    if any(k in core for k in ("hips", "pelvis", "hip")):
        return ("hips", None)
    if "neck" in core:
        return ("neck", None)
    if "head" in core and "headtop" not in core:
        return ("head", None)
    if any(k in core for k in ("spine", "chest", "torso", "abdomen", "waist")):
        return ("spine", None)
    return None


class Rig:
    def __init__(self, scene, target):
        self.joints = scene["joints"]
        self.target = target
        self.F = {j: v["pos"] for j, v in self.joints.items()}
        weighted = set()
        for p in scene["parts"]:
            weighted.update(int(j) for j in np.unique(p["J"][p["W"] > 0]))
        self.weighted = weighted
        self.roles = {}
        for j, v in self.joints.items():
            side, core = parse_name(v["name"])
            k = kind_of(core)
            if not k:
                continue
            if side is None and k[0] in ("clav", "upper", "fore", "hand", "thigh", "shin", "foot", "toe",
                                         "finger", "palm", "eye") and abs(self.F[j][0]) > 1e-3:
                side = "L" if self.F[j][0] > 0 else "R"
            self.roles[j] = (k[0], k[1], side)

    def depth(self, j):
        d = 0
        while self.joints[j]["parent"] is not None:
            j = self.joints[j]["parent"]
            d += 1
        return d

    def named(self, kind, side=None):
        return [j for j, r in self.roles.items() if r[0] == kind and (side is None or r[2] == side)]

    def ancestors(self, j):
        p = self.joints[j]["parent"]
        while p is not None:
            yield p
            p = self.joints[p]["parent"]

    def ready(self):
        return all(self.named(k, s) for k in ("upper", "thigh") for s in "LR")

    def plan(self, floor):
        T, t = self.target.T, self.target
        F = self.F
        main = {}
        for kind in LIMBS:
            for s in "LR":
                found = sorted(self.named(kind, s), key=lambda j: (self.depth(j), abs(F[j][0])))
                if found:
                    main[(kind, s)] = found[0]
        shoulder_f = float(np.mean([F[main[("upper", s)]][1] for s in "LR"]))
        hip_f = float(np.mean([F[main[("thigh", s)]][1] for s in "LR"]))
        shoulder_t = float(np.mean([T[f"Arm_1_{s}"][1] for s in "LR"]))
        hip_t = float(np.mean([T[f"Leg_1_{s}"][1] for s in "LR"]))
        scale = shoulder_t / max(shoulder_f - floor, 1e-6)

        trunk = sorted([j for j, r in self.roles.items() if r[0] in ("spine", "hips", "neck", "head") and r[2] is None],
                       key=lambda j: F[j][1])
        heads = [j for j in trunk if self.roles[j][0] == "head"]
        heads = [j for j in heads if not any(self.roles.get(a, (None,))[0] == "head" for a in self.ancestors(j))] or heads
        head = min(heads, key=lambda j: F[j][1]) if heads else (
            trunk[-1] if trunk and F[trunk[-1]][1] > shoulder_f else None)
        hips_named = [j for j in trunk if self.roles[j][0] == "hips"]
        hips = hips_named[0] if hips_named else (trunk[0] if trunk else None)
        torso = [j for j in trunk if j not in (head, hips) and self.roles[j][0] != "head"
                 and (head is None or F[j][1] < F[head][1])]
        necks = [j for j in torso if self.roles[j][0] == "neck" or F[j][1] >= shoulder_f]
        torso = [j for j in torso if j not in necks]

        mapping = {}
        if hips is not None:
            mapping[hips] = "Waist"
        if head is not None:
            mapping[head] = "Head"
        for i, j in enumerate(torso):
            mapping[j] = "Spine_1" if i < len(torso) / 2 else "Spine_2"
        for j in necks:
            mapping[j] = "Neck"
        for j, (kind, letter, side) in self.roles.items():
            if j in mapping:
                continue
            if kind in ("hair", "eye", "head"):
                mapping[j] = "Head"
            elif kind == "jaw":
                mapping[j] = "Chin" if "Chin" in T else "Head"
            elif kind == "hips":
                mapping[j] = "Waist"
            elif kind in LIMBS and side:
                mapping[j] = LIMBS[kind].format(s=side)
        for s in "LR":
            hand = main.get(("hand", s))
            for _, letter in FINGERS:
                chain = sorted({j for j in self.named("finger", s) if self.roles[j][1] == letter},
                               key=lambda j: np.linalg.norm(F[j] - F[hand]) if hand is not None else 0)
                while len(chain) > 3 and chain[-1] not in self.weighted:
                    chain.pop()
                for j in chain[:-3]:
                    mapping[j] = f"Wrist_{s}" if letter == "A" else f"Wrist_Finger_{letter}_{s}"
                for k, j in enumerate(chain[-3:], 1):
                    mapping[j] = f"Finger_{letter}_{k}_{s}"
        for j, name in list(mapping.items()):
            if name not in T:
                fallback = re.sub(r"^(Wrist_Finger|Finger)_[A-E]_(\d_)?", "Wrist_", name)
                mapping[j] = fallback if fallback in T else "Head" if name == "Chin" else t.fallback

        head_t = T["Head"][1] if "Head" in T else shoulder_t
        head_f = F[head][1] if head is not None else shoulder_f + (head_t - shoulder_t) / scale
        src_y = [floor, hip_f, shoulder_f, head_f]
        dst_y = [0.0, hip_t, shoulder_t, head_t]
        for k in range(1, len(src_y)):
            if src_y[k] <= src_y[k - 1]:
                src_y[k] = src_y[k - 1] + 1e-4
        base = F[hips] if hips is not None else np.mean([F[main[("thigh", s)]] for s in "LR"], 0)
        waist = T["Waist"] if "Waist" in T else np.zeros(3)

        def remap(p):
            y = p[1]
            if y > src_y[-1]:
                ny = dst_y[-1] + (y - src_y[-1]) * scale
            elif y < src_y[0]:
                ny = (y - src_y[0]) * scale
            else:
                ny = float(np.interp(y, src_y, dst_y))
            return np.array([(p[0] - base[0]) * scale + waist[0], ny, (p[2] - base[2]) * scale + waist[2]])

        A, rot = {}, {}
        trunk_set = set(trunk)
        for j in self.joints:
            if j in trunk_set and j in mapping:
                anchor = T["Head"] if j == head and "Head" in T else remap(F[j])
                A[j] = _affine(np.eye(3) * scale, anchor - scale * F[j])
        for kind in ("clav", "upper", "fore", "hand", "thigh", "shin", "foot", "toe"):
            for s in "LR":
                j = main.get((kind, s))
                tname = LIMBS[kind].format(s=s)
                if j is None or tname not in T:
                    continue
                child = CHAIN.get(kind)
                c = main.get((child, s)) if child else None
                cname = LIMBS[child].format(s=s) if child else None
                if c is not None and cname in T and np.linalg.norm(F[c] - F[j]) > 1e-6:
                    ds, dt = F[c] - F[j], T[cname] - T[tname]
                    r = _align(ds, dt)
                    k = float(np.clip(np.linalg.norm(dt) / max(scale * np.linalg.norm(ds), 1e-9), *STRETCH))
                    u = _unit(ds)
                    lin = scale * (np.eye(3) + (k - 1) * np.outer(u, u))
                else:
                    r = rot.get((INHERIT.get(kind), s), np.eye(3))
                    lin = scale * np.eye(3)
                rot[(kind, s)] = r
                m = r @ lin
                A[j] = _affine(m, T[tname] - m @ F[j])
        for j, (kind, _, side) in self.roles.items():
            if j not in A and kind in LIMBS and side and (kind, side) in main and main[(kind, side)] in A:
                A[j] = A[main[(kind, side)]]
        root = _affine(np.eye(3) * scale, remap(base) - scale * base)
        for j in sorted(self.joints, key=self.depth):
            if j not in A:
                p = self.joints[j]["parent"]
                A[j] = A.get(p, root) if p is not None else root

        def resolve(j):
            while j is not None:
                if j in mapping:
                    return mapping[j]
                j = self.joints[j]["parent"]
            return "Spine_2"

        bone = {j: t.skin_bone(resolve(j)) for j in self.joints}
        return {"A": A, "root": root, "bone": bone, "scale": scale, "mapped": len(mapping),
                "fingers": any(v.startswith("Finger_") for v in mapping.values()),
                "eyes": any(r[0] == "eye" for r in self.roles.values())}


def nearest_weights(points, target):
    T = target.T
    segs = []
    for a, b in SEGMENTS:
        if a not in T:
            continue
        start = T[a]
        if b and b in T:
            end = T[b]
        else:
            parent = target.parents[target.index[a]]
            pdir = T[a] - target.worlds[parent, :3, 3] if parent >= 0 else np.array([0.0, 0.1, 0.0])
            end = T[a] + pdir * (2.0 if a == "Head" else 0.5)
        segs.append((target.skin_bone(a), start, end))
    if not segs:
        name = target.skin_bone("Head" if "Head" in T else target.fallback)
        return [{name: 1.0} for _ in range(len(points))]
    a = np.array([s[1] for s in segs])
    b = np.array([s[2] for s in segs])
    ab = b - a
    t = np.clip(np.einsum("nbk,bk->nb", points[:, None, :] - a[None], ab) / np.maximum((ab * ab).sum(1), 1e-12), 0, 1)
    closest = a[None] + t[..., None] * ab[None]
    dist = np.linalg.norm(points[:, None, :] - closest, axis=2)
    order = np.argsort(dist, 1)[:, :2]
    near = np.take_along_axis(dist, order, 1)
    w = 1.0 / np.maximum(near, 1e-4) ** NEAREST_SHARPNESS
    w /= w.sum(1, keepdims=True)
    names = [s[0] for s in segs]
    out = []
    for i in range(len(points)):
        d = {}
        for k in range(2):
            n = names[order[i, k]]
            d[n] = d.get(n, 0.0) + float(w[i, k])
        out.append(d)
    return out


def _face_normals(p, faces):
    n = np.zeros_like(p)
    fn = np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]])
    for k in range(3):
        np.add.at(n, faces[:, k], fn)
    return _unit(n)


def pose_body(scene, target, warnings):
    parts = scene["parts"]
    floor = min(float(p["P"][:, 1].min()) for p in parts)
    rig = Rig(scene, target) if scene["joints"] else None
    if rig is not None and rig.ready():
        plan = rig.plan(floor)
        method = "rig"
        if not plan["fingers"]:
            warnings.append("No finger bones were found, so each hand moves as one piece.")
    else:
        if scene["joints"]:
            warnings.append("The skeleton in this file wasn't recognised as a humanoid, so the model was fitted by "
                            "shape instead. Arms and legs may not bend in the right places.")
        else:
            warnings.append("This model has no skeleton, so it was fitted by shape. Arms and legs may not bend "
                            "in the right places.")
        plan, method = None, "shape"
    lo = np.min([p["P"].min(0) for p in parts], 0)
    hi = np.max([p["P"].max(0) for p in parts], 0)
    if plan is None:
        scale = target.height() / max(hi[1] - lo[1], 1e-6)
        center = np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])
        waist = target.T.get("Waist", np.zeros(3))
        root = _affine(np.eye(3) * scale, np.array([waist[0], 0.0, waist[2]]) - scale * center)
    else:
        scale, root = plan["scale"], plan["root"]
    out = []
    for p in parts:
        n = len(p["P"])
        hom = np.concatenate([p["P"], np.ones((n, 1))], 1)
        if plan is not None:
            pos = np.zeros((n, 3))
            lin = np.zeros((n, 3, 3))
            total = np.zeros(n)
            for k in range(4):
                jk, wk = p["J"][:, k], p["W"][:, k]
                use = wk > 0
                if not use.any():
                    continue
                mats = np.array([plan["A"].get(int(j), root) for j in jk[use]])
                pos[use] += wk[use, None] * np.einsum("nij,nj->ni", mats[:, :3, :], hom[use])
                lin[use] += wk[use, None, None] * mats[:, :3, :3]
                total[use] += wk[use]
            loose = total <= 1e-9
            pos[~loose] /= total[~loose, None]
            lin[~loose] /= total[~loose, None, None]
            pos[loose] = (root[:3, :] @ hom[loose].T).T
            lin[loose] = root[:3, :3]
        else:
            pos = (root[:3, :] @ hom.T).T
            lin = np.broadcast_to(root[:3, :3], (n, 3, 3))
            loose = np.ones(n, bool)
        normal = (_unit(np.einsum("nij,nj->ni", lin, p["N"])) if p["N"] is not None
                  else _face_normals(pos, p["F"]))
        weights = [None] * n
        if plan is not None:
            bone = plan["bone"]
            for i in np.nonzero(~loose)[0]:
                d = {}
                for k in range(4):
                    if p["W"][i, k] > 0:
                        b = bone.get(int(p["J"][i, k]), target.fallback)
                        d[b] = d.get(b, 0.0) + float(p["W"][i, k])
                weights[i] = d
        if loose.any():
            near = nearest_weights(pos[loose], target)
            for i, d in zip(np.nonzero(loose)[0], near):
                weights[i] = d
        out.append(dict(p, P=pos, N=normal, weights=weights))
    stats = {"method": method, "scale": round(float(scale), 4), "source_size": round(float(hi[1] - lo[1]), 3),
             "mapped": plan["mapped"] if plan else 0, "bones": len(scene["joints"])}
    return out, stats


def pose_prop(scene, target):
    parts = scene["parts"]
    lo = np.min([p["P"].min(0) for p in parts], 0)
    hi = np.max([p["P"].max(0) for p in parts], 0)
    scale = PROP_SIZE / max(float((hi - lo).max()), 1e-6)
    center = (lo + hi) / 2
    anchor = next((b for b in ("Head", "Skl_Root", "Root") if b in target.T), target.names[0])
    bone = target.skin_bone(anchor)
    out = []
    for p in parts:
        pos = target.T[anchor] + (p["P"] - center) * scale
        normal = p["N"] if p["N"] is not None else _face_normals(pos, p["F"])
        out.append(dict(p, P=pos, N=_unit(normal), weights=[{bone: 1.0} for _ in range(len(pos))]))
    return out, {"method": "prop", "scale": round(scale, 4), "source_size": round(float((hi - lo).max()), 3),
                 "size_cm": round(PROP_SIZE * 100, 1), "mapped": 0, "bones": len(scene["joints"])}


def _cluster(p, cell, extent):
    uv_cell = min(max(cell / max(extent, 1e-9) * 2, 1 / 512), 1 / 8)
    key = np.concatenate([np.floor(p["P"] / cell), np.floor(p["UV"] / uv_cell)], 1).astype(np.int64)
    _, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inverse = inverse.ravel()
    count = len(first)
    pos = np.zeros((count, 3))
    np.add.at(pos, inverse, p["P"])
    pos /= np.bincount(inverse, minlength=count)[:, None]
    nrm = np.zeros((count, 3))
    np.add.at(nrm, inverse, p["N"])
    faces = inverse[p["F"]]
    faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]
    if len(faces):
        faces = np.unique(faces, axis=0)
    return dict(p, P=pos, N=_unit(nrm), UV=p["UV"][first], F=faces, weights=[p["weights"][i] for i in first])


def _over(parts, max_tris, max_verts):
    return sum(len(p["F"]) for p in parts) > max_tris or sum(len(p["P"]) for p in parts) > max_verts


def decimate(parts, max_tris, max_verts):
    if not _over(parts, max_tris, max_verts):
        return parts
    allp = np.concatenate([p["P"] for p in parts])
    extent = float((allp.max(0) - allp.min(0)).max())
    lo, hi = extent * 1e-5, extent / 4
    best = None
    for _ in range(16):
        mid = (lo * hi) ** 0.5
        trial = [_cluster(p, mid, extent) for p in parts]
        if _over(trial, max_tris, max_verts):
            lo = mid
        else:
            hi, best = mid, trial
    if best is None:
        best = [_cluster(p, hi, extent) for p in parts]
    return [p for p in best if len(p["F"])]


def _tangents(n):
    up = np.where(np.abs(n[:, 1:2]) < 0.99, np.array([[0.0, 1.0, 0.0]]), np.array([[1.0, 0.0, 0.0]]))
    return _unit(np.cross(up, n))


def bundle(parts):
    images, out, ids = {}, [], {}
    for p in parts:
        tex = {}
        if p["image"] is not None:
            key = ids.setdefault(id(p["image"]), f"img{len(ids)}.npy")
            images[key] = p["image"]
            tex["BaseColor"] = key
        t = _tangents(p["N"])
        verts = [{"p": p["P"][i].tolist(), "n": p["N"][i].tolist(), "t": t[i].tolist() + [1.0],
                  "uv": p["UV"][i].tolist(), "w": p["weights"][i]} for i in range(len(p["P"]))]
        out.append({"object": p["name"], "material": p["material"], "textures": tex,
                    "color": list(p["color"]), "verts": verts, "faces": p["F"].tolist()})
    images["parts.json"] = out
    return images


def preview(parts, target):
    textures, meshes, ids = {}, [], {}
    for p in parts:
        tex = None
        if p["image"] is not None:
            tex = ids.setdefault(id(p["image"]), f"fit{len(ids)}")
            if tex not in textures:
                textures[tex] = _png(p["image"])
        n = len(p["P"])
        bones, weights = np.zeros((n, 4), int), np.zeros((n, 4))
        for i, d in enumerate(p["weights"]):
            top = sorted(d.items(), key=lambda kv: -kv[1])[:4]
            s = sum(w for _, w in top) or 1.0
            for k, (b, w) in enumerate(top):
                bones[i, k] = target.index.get(b, 0)
                weights[i, k] = w / s
        color = [max(0.0, min(1.0, c)) ** (1 / 2.2) for c in p["color"][:3]]
        meshes.append(dict(_mesh_json({"name": p["name"], "material": p["material"], "tex": tex, "position": p["P"],
                                       "normal": p["N"], "uv": p["UV"], "index": p["F"].astype(np.uint32).ravel(),
                                       "bones": bones, "weights": weights}),
                           color=color, alpha=bool(p["alpha"])))
    return {"meshes": meshes, "textures": textures}


class Lab:
    def __init__(self):
        self.game = None
        self.targets = {}
        self.fits = {}

    def reset(self, game):
        self.game = game
        self.targets = {}
        self.fits = {}

    def target(self, key):
        if key not in TARGETS:
            raise FitError(f"Unknown character '{key}'.")
        if self.game is None:
            raise FitError("Choose your game in step 1 of Make a Seed first.")
        if key not in self.targets:
            self.targets[key] = Target(self.game, key)
        return self.targets[key]

    def fit(self, key, data, name, progress):
        target = self.target(key)
        ext = PurePath(name).suffix.lower()
        prop = target.kind == "prop"
        allowed = MODEL_TYPES + (IMAGE_TYPES if prop else ())
        if ext not in allowed:
            raise FitError(f"'{ext or name}' files can't be used here. Use {', '.join(allowed)}."
                           + ("" if prop else " Most 3D apps, including Blender, can export .glb."))
        progress("Reading your model")
        scene = image_ball(data) if ext in IMAGE_TYPES else Gltf(data).scene()
        warnings = []
        if scene["skipped"]:
            warnings.append(f"{scene['skipped']} non-triangle mesh piece(s) were skipped.")
        if not scene["textured"]:
            warnings.append("No textures were found in this file, so the model uses its flat material colors.")
        progress("Fitting it onto " + target.info["label"])
        if prop:
            parts, stats = pose_prop(scene, target)
        else:
            parts, stats = pose_body(scene, target, warnings)
        source_tris = sum(len(p["F"]) for p in parts)
        budget, max_verts = target.budget, target.max_verts
        if _over(parts, budget, max_verts):
            progress(f"Reducing {source_tris:,} triangles to fit {target.info['label']}'s memory")
            parts = decimate(parts, int(budget * DECIMATE_MARGIN), int(max_verts * DECIMATE_MARGIN))
        tris = sum(len(p["F"]) for p in parts)
        verts = sum(len(p["P"]) for p in parts)
        progress("Preparing the preview")
        self.fits[key] = {"parts": parts, "name": name}
        stats.update({"source_tris": source_tris, "tris": tris, "verts": verts, "budget": budget,
                      "max_verts": max_verts,
                      "meshes": len(parts), "warnings": warnings, "name": name, "target": key,
                      "label": target.info["label"], "kind": target.kind})
        return dict(stats, preview=preview(parts, target))

    def drop(self, key):
        self.fits.pop(key, None)

    def apply(self, builder, keys, progress):
        summary = {}
        for key in keys:
            fitted = self.fits.get(key)
            if not fitted:
                continue
            target = self.target(key)
            info = target.info
            progress(f"Adding the custom model for {info['label']}")
            parts = fitted["parts"]
            files = {}
            for attempt in range(EXPORT_ATTEMPTS):
                try:
                    files = {}
                    images = bundle(parts)
                    for model in target.paths:
                        built, _ = lab_export.build(self.game, target.actor, images, model, info.get("only"),
                                                    info.get("keep", ()))
                        files.update(built)
                    break
                except lab_export.TooLarge as e:
                    if attempt == EXPORT_ATTEMPTS - 1:
                        raise FitError(f"The custom model for {info['label']} is still too detailed after "
                                       f"reducing it. Try a simpler model.")
                    tris = sum(len(p["F"]) for p in parts)
                    verts = sum(len(p["P"]) for p in parts)
                    shrink = min(e.ratio, 1.0) * EXPORT_MARGIN
                    parts = decimate(parts, int(tris * shrink), int(verts * shrink))
                    progress(f"Thinning {info['label']}'s custom model to fit and retrying")
            if info.get("mute"):
                files.update(lab_export.mute_effects(self.game, info["mute"]))
            for path, data in files.items():
                builder.put(path, data)
            summary[f"Custom model ({info['label']})"] = fitted["name"]
        return summary


def possible_files(game):
    """Every game file apply can replace, for any model: each target's models, the textures of the slots it can fill
    (with their numbered siblings), and the effects it mutes. mod_files.py lists them, since a fitted model can't be
    built without one."""
    out = set()
    for info in TARGETS.values():
        actor = info["actor"]
        for model in info.get("models", [lab_export.model_path(actor)]):
            out.add(model)
            _, slots = lab_export.target_slots(game, actor, model)
            if info.get("only"):
                slots = [s for s in slots if s["material"].startswith(tuple(info["only"]))]
            out |= {f"Tex/{name}.bntx.zs" for s in slots for base in s["textures"]
                    for name in lab_export.siblings(game, base)}
        if info.get("mute"):
            out |= set(lab_export.mute_effects(game, info["mute"]))
    return out


LAB = Lab()
