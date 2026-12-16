import math
import struct

BONE_STRIDE = 88
INV_MATRIX = 48


def _name(d, ptr):
    n = struct.unpack_from("<H", d, ptr)[0]
    return d[ptr + 2:ptr + 2 + n].decode("utf-8", "replace")


def skeleton(d):
    i = d.find(b"FSKL")
    _, _, bone_array, mtx_list, inv = struct.unpack_from("<IQQQQ", d, i + 4)
    count, smooth, rigid = struct.unpack_from("<HHH", d, i + 0x38)
    bones = []
    for b in range(count):
        o = bone_array + b * BONE_STRIDE
        index, parent, smi, rmi = struct.unpack_from("<HhhH", d, o + 32)
        bones.append({"offset": o, "name": _name(d, struct.unpack_from("<Q", d, o)[0]), "index": index,
                      "parent": parent, "smooth": smi, "rigid": -1 if rmi == 0xFFFF else rmi,
                      "scale": struct.unpack_from("<3f", d, o + 48), "rot": struct.unpack_from("<4f", d, o + 60),
                      "pos": struct.unpack_from("<3f", d, o + 76)})
    return {"bones": bones, "smooth": smooth, "rigid": rigid, "mtx_offset": mtx_list, "inv_offset": inv,
            "mtx": list(struct.unpack_from(f"<{smooth + rigid}H", d, mtx_list))}


def subtree(skel, root):
    names = {root}
    by_index = {b["index"]: b for b in skel["bones"]}
    for b in skel["bones"]:
        p = b
        while p["parent"] >= 0:
            p = by_index[p["parent"]]
            if p["name"] == root:
                names.add(b["name"])
                break
    return names


def scale_bones(data, factors):
    d = bytearray(data)
    skel = skeleton(d)
    for b in skel["bones"]:
        f = factors.get(b["name"])
        if f is None or b["smooth"] < 0:
            continue
        o = skel["inv_offset"] + b["smooth"] * INV_MATRIX
        m = list(struct.unpack_from("<12f", d, o))
        for row, s in enumerate(f):
            for col in range(4):
                m[row * 4 + col] *= s
        struct.pack_into("<12f", d, o, *m)
    return bytes(d)


def _inverse(d, skel, bone):
    return list(struct.unpack_from("<12f", d, skel["inv_offset"] + bone["smooth"] * INV_MATRIX))


def model_point(data, name, local=(0.0, 0.0, 0.0)):
    skel = skeleton(data)
    bone = next(b for b in skel["bones"] if b["name"] == name)
    m = _inverse(data, skel, bone)
    return tuple(sum(m[row * 4 + axis] * (local[row] - m[row * 4 + 3]) for row in range(3)) for axis in range(3))


def joint_position(data, name):
    return model_point(data, name)


def scale_about(data, names, point, k):
    ks = k if isinstance(k, tuple) else (k, k, k)
    d = bytearray(data)
    skel = skeleton(d)
    for b in skel["bones"]:
        if b["name"] not in names or b["smooth"] < 0:
            continue
        m = _inverse(d, skel, b)
        for row in range(3):
            r = m[row * 4:row * 4 + 3]
            m[row * 4 + 3] += sum(r[i] * (1 - ks[i]) * point[i] for i in range(3))
            for col in range(3):
                m[row * 4 + col] *= ks[col]
        struct.pack_into("<12f", d, skel["inv_offset"] + b["smooth"] * INV_MATRIX, *m)
    return bytes(d)


def _matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _local(bone):
    sx, sy, sz = bone["scale"]
    rx, ry, rz = bone["rot"][:3]
    cx, cy, cz = math.cos(rx), math.cos(ry), math.cos(rz)
    nx, ny, nz = math.sin(rx), math.sin(ry), math.sin(rz)
    r = [[cy * cz, nx * ny * cz - cx * nz, cx * ny * cz + nx * nz],
         [cy * nz, nx * ny * nz + cx * cz, cx * ny * nz - nx * cz],
         [-ny, nx * cy, cx * cy]]
    s = (sx, sy, sz)
    return [[r[i][0] * s[0], r[i][1] * s[1], r[i][2] * s[2], bone["pos"][i]] for i in range(3)] + [[0, 0, 0, 1]]


def bind_world(skel, name):
    by_index = {b["index"]: b for b in skel["bones"]}
    bone = next(b for b in skel["bones"] if b["name"] == name)
    m = _local(bone)
    while bone["parent"] >= 0:
        bone = by_index[bone["parent"]]
        m = _matmul(_local(bone), m)
    return m


POSITION_FLOAT3 = 0x1805


def rlt_sections(d):
    rlt = d.find(b"_RLT")
    count = struct.unpack_from("<I", d, rlt + 8)[0]
    return [struct.unpack_from("<II", d, rlt + 16 + 24 * s + 8) for s in range(count)]


def buffer_base(d):
    return rlt_sections(d)[1][0]


def shapes(d):
    base = buffer_base(d)
    out = []
    pos = 0
    while (i := d.find(b"FSHP", pos)) >= 0:
        pos = i + 4
        nptr, v = struct.unpack_from("<QQ", d, i + 8)
        attr_arr, = struct.unpack_from("<Q", d, v + 8)
        stride_arr, = struct.unpack_from("<Q", d, v + 0x38)
        offset, attr_count, _, _, count, skin = struct.unpack_from("<IBBHIB", d, v + 0x48)
        attrs = {}
        for a in range(attr_count):
            aname, fmt, off, _ = struct.unpack_from("<QIHH", d, attr_arr + a * 16)
            attrs[_name(d, aname)] = (fmt, off)
        mesh_arr, skin_arr = struct.unpack_from("<QQ", d, i + 0x18)
        _, material, _, _ = struct.unpack_from("<4H", d, i + 0x50)
        skin_bones, _, mesh_count = struct.unpack_from("<HBB", d, i + 0x58)
        lods = []
        for m in range(mesh_count):
            o = mesh_arr + m * MESH_STRIDE
            face_offset, prim, index_fmt, index_count, first = struct.unpack_from("<5I", d, o + 0x20)
            lods.append({"offset": o, "start": base + face_offset, "prim": prim, "format": index_fmt,
                         "count": index_count, "first": first})
        out.append({"name": _name(d, nptr), "start": base + offset, "count": count, "skin": skin,
                    "stride": struct.unpack_from("<I", d, stride_arr)[0], "attrs": attrs, "fshp": i, "fvtx": v,
                    "material": material, "lods": lods,
                    "skin_bones": list(struct.unpack_from(f"<{skin_bones}H", d, skin_arr)) if skin_bones else []})
    return out


MESH_STRIDE = 0x38
INDEX_SIZES = {0: 1, 1: 2, 2: 4}
COMPONENTS = {0x02: 1, 0x09: 2, 0x0A: 1, 0x0B: 4, 0x0E: 4, 0x12: 2, 0x15: 4, 0x17: 2, 0x18: 3}


def _decode(d, at, fmt):
    layout, kind = fmt >> 8, fmt & 0xFF
    if layout == 0x0E:
        v = struct.unpack_from("<I", d, at)[0]
        comps = [(v >> s) & 0x3FF for s in (0, 10, 20)]
        return tuple((c - 1024 if c > 511 else c) / 511 for c in comps) + ((v >> 30) & 3,)
    n = COMPONENTS[layout]
    if layout in (0x02, 0x09, 0x0B):
        raw = d[at:at + n]
        return tuple(c / 255 for c in raw) if kind == 1 else tuple(raw)
    if layout in (0x0A, 0x12, 0x15):
        if kind == 5:
            return struct.unpack_from(f"<{n}e", d, at)
        raw = struct.unpack_from(f"<{n}H", d, at)
        return tuple(c / 65535 for c in raw) if kind == 1 else raw
    return struct.unpack_from(f"<{n}f", d, at)


def attribute(d, shape, name):
    fmt, off = shape["attrs"][name]
    return [_decode(d, shape["start"] + j * shape["stride"] + off, fmt) for j in range(shape["count"])]


def indices(d, shape, lod=0):
    m = shape["lods"][lod]
    size = INDEX_SIZES[m["format"]]
    code = {1: "B", 2: "H", 4: "I"}[size]
    return [m["first"] + v for v in struct.unpack_from(f"<{m['count']}{code}", d, m["start"])]


def positions(d, shape):
    fmt, off = shape["attrs"]["_p0"]
    if fmt != POSITION_FLOAT3:
        return None
    return [struct.unpack_from("<3f", d, shape["start"] + j * shape["stride"] + off) for j in range(shape["count"])]


def deform(data, names, fn):
    d = bytearray(data)
    for shape in shapes(d):
        if shape["name"] not in names:
            continue
        pts = positions(d, shape)
        if pts is None:
            continue
        off = shape["attrs"]["_p0"][1]
        for j, p in enumerate(fn(shape, pts)):
            struct.pack_into("<3f", d, shape["start"] + j * shape["stride"] + off, *p)
    return bytes(d)


def pin_bones(data, names, target):
    d = bytearray(data)
    skel = skeleton(d)
    by_name = {b["name"]: b for b in skel["bones"]}
    anchor = by_name[target]
    src = skel["inv_offset"] + anchor["smooth"] * INV_MATRIX
    inverse = bytes(d[src:src + INV_MATRIX])
    for name in names:
        slot = by_name[name]["smooth"]
        if slot < 0:
            continue
        struct.pack_into("<H", d, skel["mtx_offset"] + slot * 2, anchor["index"])
        dst = skel["inv_offset"] + slot * INV_MATRIX
        d[dst:dst + INV_MATRIX] = inverse
    return bytes(d)


BUFFER_ALIGN = 0x100
TANGENT_SIGN = {1: 1, -1: 3}
CULL_REACH = 3.0


def _snorm10(v):
    return int(round(max(-1.0, min(1.0, v)) * 511)) & 0x3FF


def _pack(fmt, values):
    layout, kind = fmt >> 8, fmt & 0xFF
    if layout == 0x0E:
        x, y, z, w = values
        return struct.pack("<I", _snorm10(x) | _snorm10(y) << 10 | _snorm10(z) << 20 | (w & 3) << 30)
    n = COMPONENTS[layout]
    values = list(values)[:n] + [0] * (n - len(values))
    if layout in (0x02, 0x09, 0x0B):
        if kind == 1:
            return bytes(max(0, min(255, int(round(v * 255)))) for v in values)
        return bytes(int(v) for v in values)
    if layout in (0x0A, 0x12, 0x15):
        if kind == 5:
            return struct.pack(f"<{n}e", *values)
        if kind == 1:
            return struct.pack(f"<{n}H", *(max(0, min(65535, int(round(v * 65535)))) for v in values))
        return struct.pack(f"<{n}H", *(int(v) for v in values))
    return struct.pack(f"<{n}f", *values)


def _influences(weights, slots, limit, total):
    top = sorted(((slots[b], w) for b, w in weights.items() if b in slots and w > 0), key=lambda x: -x[1])[:limit]
    if not top:
        top = [(slots.get("Spine_2", 0), 1.0)]
    s = sum(w for _, w in top)
    q = [int(round(w / s * 255)) for _, w in top]
    q[0] += 255 - sum(q)
    idx = [i for i, _ in top] + [top[0][0]] * (total - len(top))
    return idx, [v / 255 for v in q] + [0.0] * (total - len(top))


def _encode_vertices(d, shape, verts, slots, rigid, worlds, default_color):
    attrs = shape["attrs"]
    bone_groups = [k for k in ("_i0", "_i1") if k in attrs]
    comps = [COMPONENTS[attrs[k][0] >> 8] for k in bone_groups]
    out = bytearray(shape["stride"] * len(verts))
    for j, v in enumerate(verts):
        p, n, t = v["p"], v["n"], v.get("t", (1.0, 0.0, 0.0, 1.0))
        if shape["skin"] == 1:
            m = worlds[v["bone"]]
            rel = [p[r] - m[r][3] for r in range(3)]
            p = [sum(m[r][k] * rel[r] for r in range(3)) for k in range(3)]
            n = [sum(m[r][k] * n[r] for r in range(3)) for k in range(3)]
            t = [sum(m[r][k] * t[r] for r in range(3)) for k in range(3)] + [t[3]]
            idx, wts = [rigid[v["bone"]]], [1.0]
        else:
            idx, wts = _influences(v["w"], slots, max(1, shape["skin"]), sum(comps))
        values = {"_p0": p, "_n0": (*n[:3], 1), "_t0": (*t[:3], TANGENT_SIGN[1 if t[3] >= 0 else -1]),
                  "_u0": v["uv"], "_c0": default_color.get("_c0", (1.0, 1.0, 1.0, 1.0))}
        start = 0
        for k, c in zip(bone_groups, comps):
            values[k] = idx[start:start + c]
            values["_w" + k[2:]] = wts[start:start + c]
            start += c
        base = j * shape["stride"]
        for name, (fmt, off) in attrs.items():
            if name in values:
                chunk = _pack(fmt, values[name])
                out[base + off:base + off + len(chunk)] = chunk
    return bytes(out)


KEEP = object()


class GeometryOverflow(ValueError):
    def __init__(self, message, ratio):
        super().__init__(message)
        self.ratio = ratio


def rebuild_geometry(data, replacements):
    d = bytearray(data)
    skel = skeleton(d)
    by_index = {b["index"]: b for b in skel["bones"]}
    slots = {by_index[skel["mtx"][i]]["name"]: i for i in range(skel["smooth"])}
    rigid = {by_index[skel["mtx"][i]]["name"]: i for i in range(skel["smooth"], skel["smooth"] + skel["rigid"])}
    worlds = {name: bind_world(skel, name) for name in rigid}
    sections = rlt_sections(d)
    base, index_room = sections[1]
    pool_end = sections[2][0] + sections[2][1]
    built = []
    for shape in shapes(d):
        part = replacements.get(shape["name"])
        if part is KEEP:
            flat = indices(d, shape)
            vbytes = bytes(d[shape["start"]:shape["start"] + shape["count"] * shape["stride"]])
            built.append((shape, {"keep": True, "count": shape["count"]}, vbytes,
                          struct.pack(f"<{len(flat)}H", *flat)))
            continue
        if part is None or not part["faces"]:
            part = {"verts": [{"p": (0.0, 0.0, 0.0), "n": (0.0, 1.0, 0.0), "uv": (0.0, 0.0), "w": {},
                               "bone": next(iter(rigid), None)}], "faces": [[0, 0, 0]]}
        default = {}
        if "_c0" in shape["attrs"]:
            cols = attribute(d, shape, "_c0")
            default["_c0"] = tuple(sum(c[k] for c in cols) / len(cols) for k in range(4))
        vbytes = _encode_vertices(d, shape, part["verts"], slots, rigid, worlds, default)
        flat = [i for f in part["faces"] for i in f]
        ibytes = struct.pack(f"<{len(flat)}H", *flat)
        built.append((shape, part, vbytes, ibytes))
    pool = bytearray()
    placed = []
    for shape, part, vbytes, ibytes in built:
        pool += bytes(-len(pool) % BUFFER_ALIGN)
        placed.append([len(pool)])
        pool += ibytes
    if len(pool) > index_room:
        raise GeometryOverflow(f"index data {len(pool):#x} exceeds room {index_room:#x}", index_room / len(pool))
    pool += bytes(index_room - len(pool))
    for entry, (shape, part, vbytes, ibytes) in zip(placed, built):
        pool += bytes(-len(pool) % BUFFER_ALIGN)
        entry.append(len(pool))
        pool += vbytes
    if base + len(pool) > pool_end:
        raise GeometryOverflow(f"vertex data ends at {base + len(pool):#x}, past {pool_end:#x}",
                               (pool_end - base - index_room) / (len(pool) - index_room))
    d[base:pool_end] = bytes(pool) + bytes(pool_end - base - len(pool))
    for (ioff, voff), (shape, part, vbytes, ibytes) in zip(placed, built):
        v = shape["fvtx"]
        count = part["count"] if part.get("keep") else len(part["verts"])
        struct.pack_into("<I", d, v + 0x48, voff)
        struct.pack_into("<I", d, v + 0x50, count)
        struct.pack_into("<I", d, struct.unpack_from("<Q", d, v + 0x30)[0], count * shape["stride"])
        n_index = len(ibytes) // 2
        for lod in shape["lods"]:
            m = lod["offset"]
            struct.pack_into("<IIII", d, m + 0x24, 3, 1, n_index, 0)
            struct.pack_into("<I", d, m + 0x20, ioff)
            struct.pack_into("<I", d, struct.unpack_from("<Q", d, m + 0x18)[0], len(ibytes))
            sub = struct.unpack_from("<Q", d, m)[0]
            subs = struct.unpack_from("<H", d, m + 0x34)[0]
            for k in range(subs):
                struct.pack_into("<II", d, sub + 8 * k, 0 if k == 0 else len(ibytes), n_index if k == 0 else 0)
        fshp = shape["fshp"]
        boxes = struct.unpack_from("<Q", d, fshp + 0x38)[0]
        n_boxes = sum(1 + struct.unpack_from("<H", d, l["offset"] + 0x34)[0] for l in shape["lods"])
        for k in range(n_boxes):
            struct.pack_into("<3f", d, boxes + 24 * k + 12, CULL_REACH, CULL_REACH, CULL_REACH)
        spheres = struct.unpack_from("<Q", d, fshp + 0x40)[0]
        for k in range(len(shape["lods"])):
            struct.pack_into("<f", d, spheres + 16 * k + 12, CULL_REACH)
        if shape["skin_bones"] and not part.get("keep"):
            used = {}
            for vtx in part["verts"]:
                if shape["skin"] == 1:
                    key = rigid.get(vtx.get("bone"))
                    if key is not None:
                        used[key] = used.get(key, 0) + 1
                else:
                    for b in vtx["w"]:
                        if b in slots:
                            used[slots[b]] = used.get(slots[b], 0) + 1
            order = sorted(used, key=lambda k: -used[k]) or shape["skin_bones"]
            cap = len(shape["skin_bones"])
            fill = (sorted(order[:cap]) + [order[0]] * cap)[:cap]
            struct.pack_into(f"<{cap}H", d, struct.unpack_from("<Q", d, fshp + 0x20)[0], *fill)
    return bytes(d)
