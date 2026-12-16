import struct

import bfres
import byml
import cosmetics
import sarc
from bntx import Texture

ACTOR_INFO = "RSDB/ActorInfo.Product.111.rstbl.byml.zs"
HEAPS = ("InstanceHeapSize", "PreActorRenderInfoHeapSize")
CLOTH_KEYS = ("Cloth", "ClothAdvandecOption", "ClothList", "ClothReaction",
              "HelperBoneList", "HelperBoneControlBoneGroup")

MODELS = {
    "Lunk (Stout Link)": ("Player_Adult", "Player_Adult"),
    "Lank (Stretched Link)": ("Player_Child", "Player_Child"),
}

SLOTS = {
    "child_model": {
        "label": "Young Link's Body", "default": "Link", "native": "Lank (Stretched Link)",
        "desc": "Lunk puts adult Link's body on young Link. Purely cosmetic.",
        "actors": {"Player_Child": "Player_Child"},
        "cloth": {"Lunk (Stout Link)": (
            "Player_Adult", "Phive/ControllerSetParam/Player.phive__ControllerSetParam.bgyml",
            "Actor/Player_Child.engine__actor__ActorParam.bgyml", "Player_Lunk", "Player_Child")},
    },
    "adult_model": {
        "label": "Adult Link's Body", "default": "Link", "native": "Lunk (Stout Link)",
        "desc": "Lank stretches young Link's body over adult Link. Purely cosmetic.",
        "actors": {"Player_Adult": "Player"},
        "cloth": {"Lank (Stretched Link)": (
            "Player_Child", "Phive/ControllerSetParam/Player_Child.phive__ControllerSetParam.bgyml",
            "Actor/Player_Adult.engine__actor__ActorParam.bgyml", "Player_Lank")},
        "pin": {"Lank (Stretched Link)": ("Model/Player_Child.Player_Child.bfres.zs", {
            "Spine_2": ["Ph_ShoulderBelt_Root", "Ph_ShoulderBelt_1", "Ph_ShoulderBelt_2", "Ph_ShoulderBelt_3",
                        "Ph_ShoulderBelt_4"],
            "Spine_1": ["Ph_Belt_A"],
            "Waist": ["Ph_Belt_1", "Ph_Belt_2", "Ph_WaistBelt_2"],
            "Head_2": ["Ph_Feather_1", "Ph_Feather_2", "Ph_HatString_1", "Ph_HatString_2"]})},
    },
    "zelda_child_model": {
        "label": "Young Zelda's Body", "default": "Zelda", "swap": "Zalduh (Stout Zelda)",
        "desc": "Zalduh makes young Zelda stocky, with a longer neck and a bigger nose. Purely cosmetic.",
        "reshape": ("Model/Npc_Hylia_WU_Zelda_Child.Npc_Hylia_WU_Zelda_Child.bfres.zs",
                    {"head": 1.0, "neck": 1.8, "torso": 1.4, "arm": 1.3, "hand": 1.0, "leg": 1.7,
                     "cloth": 1.15, "face": {}}),
        "sculpt": {
            "eyes": (1.45, (0.012, 0.0, 0.012), 0.045, 0.08),
            "bulges": [
                ("Nose", (0.0, 0.012, 0.022), 0.034, 1.3, (0.0, -0.004, 0.032)),
                ("Cheek_Up_2_L", (0.0, -0.008, 0.0), 0.042, 0.9, (0.014, -0.004, 0.012)),
                ("Cheek_Up_2_R", (0.0, -0.008, 0.0), 0.042, 0.9, (0.014, -0.004, 0.012)),
                ("Chin_Point", (0.0, -0.012, 0.0), 0.04, 0.7, (0.0, -0.016, 0.02)),
            ],
            "mouth": ("Lip_Up", (0.0, -0.007, -0.006), 0.05, 1.35),
            "ears": ("Eyelid_U__Mt_Face", 0.095, 0.95, 2.5, 0.5),
            "head": (1.2, (0.0, 0.9, 0.0), (0.86, 0.91)),
        },
    },
    "zelda_adult_model": {
        "label": "Adult Zelda's Body", "default": "Zelda", "swap": "Zalder (Noodle Zelda)",
        "desc": "Zalder turns adult Zelda into a skinny noodle with a stretched-out head. Purely cosmetic.",
        "reshape": ("Model/Npc_Hylia_WU_Zelda_Adult.Npc_Hylia_WU_Zelda_Adult.bfres.zs",
                    {"head": (0.85, 1.3, 1.0), "neck": 0.6, "torso": 0.6, "arm": 0.55, "hand": 0.7, "leg": 0.55,
                     "cloth": 0.75, "face": {}}),
    },
    "zelda_child_outfit": {
        "label": "Young Zelda's Outfit", "default": "Royal Dress", "swap": "Link's Tunic",
        "desc": "Link's Tunic recolors young Zelda's dress in Link's green and brown. Purely cosmetic.",
        "recolor": {
            "Mt_Cloth_Npc_Hylia_WU_Zelda_Child_Alb": ["purple", "sleeves", "gold"],
            "Mt_Skirt_Npc_Hylia_WU_Zelda_Child_Alb": ["purple", "gold"],
            "Mt_Metal_Npc_Hylia_WU_Zelda_Child_Alb": ["gold"],
        },
    },
}
OUTFIT_SHIFTS = {
    "purple": ((305, 45), (0x95, 0x30, 0x80), (0x1E, 0x69, 0x1B)),
    "sleeves": ((188, 25), (0x46, 0x6E, 0x73), (0xE0, 0xD6, 0xBC)),
    "gold": ((45, 25), (0xD8, 0xB0, 0x60), (0x6B, 0x45, 0x22)),
}
EYELID_BONES = ("Eyelid_", "Ph_Eyelid_")
TORSO_BONES = {"Skl_Root", "Spine_1", "Spine_2", "Waist"}
HEAD_BONE = "Head"
HAND_BONES = ("Wrist_L", "Wrist_R")
EYE_ROOTS = ("Eyeball_Root_L", "Eyeball_Root_R")
EYE_BONES = ("Eyeball_L", "Eyeball_R")
INDEX_U16 = 0xA


def _work_paths(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from _work_paths(v)
    elif isinstance(value, list):
        for v in value:
            yield from _work_paths(v)
    elif isinstance(value, str) and value.startswith("Work/") and value.endswith(".gyml"):
        yield value[len("Work/"):-len(".gyml")] + ".bgyml"


def _copy_cloth(game, writer, spec):
    source_actor, source_set, actor_param, name, base = (*spec, "Player")[:5]
    source = sarc.Sarc(game.read(f"Pack/Actor/{source_actor}.pack.zs"))
    donor, version, endian = byml.loads(bytes(source.get_file(source_set).data))
    controller = {"$parent": f"Work/Phive/ControllerSetParam/{base}.phive__ControllerSetParam.gyml"}
    for key in CLOTH_KEYS:
        if key in donor:
            controller[key] = donor[key]
            for path in _work_paths(donor[key]):
                if path not in writer.files and source.get_file(path) is not None:
                    writer.files[path] = bytes(source.get_file(path).data)
    writer.files[f"Phive/ControllerSetParam/{name}.phive__ControllerSetParam.bgyml"] = \
        byml.dumps(controller, version, endian)
    physics = {"$parent": "Work/Component/Physics/Player.engine__component__PhysicsParam.gyml",
               "ControllerSetPath": f"Work/Phive/ControllerSetParam/{name}.phive__ControllerSetParam.gyml"}
    writer.files[f"Component/Physics/{name}.engine__component__PhysicsParam.bgyml"] = \
        byml.dumps(physics, version, endian)
    actor, version, endian = byml.loads(writer.files[actor_param])
    actor["Components"]["PhysicsRef"] = f"?Component/Physics/{name}.engine__component__PhysicsParam.bgyml"
    writer.files[actor_param] = byml.dumps(actor, version, endian)


def _options(spec):
    if "swap" in spec:
        return [spec["default"], spec["swap"]]
    return [spec["default"]] + [m for m in MODELS if m != spec["native"]]


def choices_for(slot):
    return _options(SLOTS[slot]) + ["Random"]


CHOICES = sorted({c for slot in SLOTS for c in choices_for(slot)})


def resolve(choices, rng):
    out = {}
    for slot, spec in SLOTS.items():
        value = choices.get(slot, spec["default"])
        if value == "Random":
            value = rng.choice(_options(spec))
        if value == spec["default"] or value not in _options(spec):
            continue
        out[slot] = value
    return out


def _thickness(name, amounts):
    if name.startswith("Ph_"):
        return amounts["cloth"]
    if name in TORSO_BONES:
        return amounts["torso"]
    if name == "Neck":
        return amounts["neck"]
    if name.startswith(("Clavicle_", "Arm_")):
        return amounts["arm"]
    return amounts["leg"]


def reshape(data, amounts):
    skel = bfres.skeleton(data)
    head = bfres.subtree(skel, HEAD_BONE)
    hands = {wrist: bfres.subtree(skel, wrist) for wrist in HAND_BONES}
    grown = head.union(*hands.values())
    factors = {}
    for b in skel["bones"]:
        if b["name"] not in grown:
            s = _thickness(b["name"], amounts)
            factors[b["name"]] = (1.0, s, s)
    data = bfres.scale_bones(data, factors)
    features = []
    for group, k in amounts.get("face", {}).items():
        prefixes = tuple(p for prefix in group.split("|") for p in (prefix, "Ph_" + prefix))
        names = {n for n in head if n.startswith(prefixes)}
        points = [bfres.joint_position(data, b["name"]) for b in skel["bones"]
                  if b["name"] in names and b["smooth"] >= 0]
        if points:
            features.append((names, [sum(c) / len(points) for c in zip(*points)], k))
    eyes = [b for b in skel["bones"] if b["name"] in EYE_ROOTS]
    if len(eyes) == 2:
        centre = [sum(c) / 2 for c in zip(*(bfres.model_point(data, HEAD_BONE, e["pos"]) for e in eyes))]
        lids = {n for n in head if n.startswith(EYELID_BONES)}
        data = bfres.scale_about(data, head - lids, centre, amounts["head"])
    else:
        data = bfres.scale_about(data, head, bfres.joint_position(data, HEAD_BONE), amounts["head"])
    for names, point, k in features:
        data = bfres.scale_about(data, names, point, k)
    for wrist, names in hands.items():
        data = bfres.scale_about(data, names, bfres.joint_position(data, wrist), amounts["hand"])
    return data


def _falloff(dist, inner, outer):
    if dist <= inner:
        return 1.0
    if dist >= outer:
        return 0.0
    t = (dist - inner) / (outer - inner)
    return 1 - t * t * (3 - 2 * t)


def _mirrored(v, side):
    return (v[0] * side, v[1], v[2])


def _add(a, b, k=1.0):
    return tuple(a[i] + b[i] * k for i in range(3))


def _sub(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def _dist(a, b):
    return sum((a[i] - b[i]) ** 2 for i in range(3)) ** 0.5


def _anchor(data, joint, offset):
    c = bfres.joint_position(data, joint)
    side = 1 if c[0] >= 0 else -1
    return _add(c, _mirrored(offset, side)), side


def sculpt(data, spec):
    skel = bfres.skeleton(data)
    worlds = {}

    def world(bone_index):
        if bone_index not in worlds:
            name = next(b["name"] for b in skel["bones"] if b["index"] == bone_index)
            worlds[bone_index] = bfres.bind_world(skel, name)
        return worlds[bone_index]

    eye_scale, eye_shift, eye_inner, eye_outer = spec["eyes"]
    eyes = []
    for name in EYE_BONES:
        w = bfres.bind_world(skel, name)
        c = tuple(w[i][3] for i in range(3))
        eyes.append((c, _add(c, _mirrored(eye_shift, 1 if c[0] >= 0 else -1))))
    bulges = []
    for joint, offset, radius, grow, push in spec["bulges"]:
        c, side = _anchor(data, joint, offset)
        bulges.append((c, radius, grow, _mirrored(push, side)))
    mouth_joint, mouth_offset, mouth_radius, widen = spec["mouth"]
    mouth, _ = _anchor(data, mouth_joint, mouth_offset)
    ear_shape, ear_start, ear_floor, ear_stretch, ear_lift = spec["ears"]
    head_scale, head_pivot, (neck_low, neck_high) = spec["head"]

    def field(shape, q):
        x = q
        for c, moved in eyes:
            w = _falloff(_dist(q, c), eye_inner, eye_outer)
            if w:
                x = _add(x, _sub(_add(moved, _sub(q, c), eye_scale), q), w)
        for c, radius, grow, push in bulges:
            w = _falloff(_dist(x, c), 0.0, radius)
            if w:
                x = _add(_add(x, _sub(x, c), grow * w), push, w)
        w = _falloff(_dist(x, mouth), 0.0, mouth_radius)
        x = (x[0] * (1 + (widen - 1) * w), x[1], x[2])
        reach = abs(x[0]) - ear_start
        if shape == ear_shape and reach > 0 and x[1] > ear_floor:
            x = ((ear_start + reach * ear_stretch) * (1 if x[0] >= 0 else -1), x[1] + reach * ear_lift, x[2])
        w = min(1.0, max(0.0, (x[1] - neck_low) / (neck_high - neck_low)))
        return _add(x, _sub(x, head_pivot), (head_scale - 1) * w)

    def move(shape, pts):
        if shape["skin"] != 1:
            return [field(shape["name"], p) for p in pts]
        fmt, off = shape["attrs"]["_i0"]
        out = []
        for j, p in enumerate(pts):
            at = shape["start"] + j * shape["stride"] + off
            slot = struct.unpack_from("<H", data, at)[0] if fmt >> 8 == INDEX_U16 else data[at]
            m = world(skel["mtx"][slot])
            q = tuple(sum(m[r][k] * p[k] for k in range(3)) + m[r][3] for r in range(3))
            t = _sub(field(shape["name"], q), tuple(m[r][3] for r in range(3)))
            out.append(tuple(sum(m[r][k] * t[r] for r in range(3)) for k in range(3)))
        return out

    return bfres.deform(data, {s["name"] for s in bfres.shapes(data)}, move)


def _reshape(game, builder, spec):
    path, amounts = spec["reshape"]
    data = reshape(game.read(path), amounts)
    if "sculpt" in spec:
        data = sculpt(data, spec["sculpt"])
    builder.put(path, data)


def _recolor(game, builder, spec):
    for tex, shifts in spec["recolor"].items():
        path = f"Tex/{tex}.bntx.zs"
        t = Texture(game.read(path))
        t.recolor(cosmetics.chain(*(cosmetics.hue_shift_fn(*OUTFIT_SHIFTS[s]) for s in shifts)))
        builder.put(path, t.dumps())


def build(game, builder, choices, rng):
    summary = {}
    picked = resolve(choices, rng)
    rows = {r["__RowId"]: r for r in builder.placement(ACTOR_INFO)} if any(
        "swap" not in SLOTS[s] for s in picked) else {}
    for slot, value in picked.items():
        if "reshape" in SLOTS[slot] or "recolor" in SLOTS[slot]:
            (_reshape if "reshape" in SLOTS[slot] else _recolor)(game, builder, SLOTS[slot])
            summary[SLOTS[slot]["label"]] = value
            continue
        fmdb, source = MODELS[value]
        for actor, info_name in SLOTS[slot]["actors"].items():
            path = f"Pack/Actor/{actor}.pack.zs"
            pack = sarc.Sarc(game.read(path))
            writer = sarc.SarcWriter.from_sarc(pack)
            name = f"Component/ModelInfo/{info_name}.engine__component__ModelInfo.bgyml"
            info, version, endian = byml.loads(bytes(pack.get_file(name).data))
            info["FmdbName"] = fmdb
            info["ModelProjectName"] = fmdb
            info.pop("ModelVariationAnims", None)
            writer.files[name] = byml.dumps(info, version, endian)
            cloth = SLOTS[slot].get("cloth", {}).get(value)
            if cloth:
                _copy_cloth(game, writer, cloth)
            _, data = writer.write()
            builder.put(path, bytes(data))
            pin = SLOTS[slot].get("pin", {}).get(value)
            if pin:
                model, groups = pin
                data = game.read(model)
                for anchor, bones in groups.items():
                    data = bfres.pin_bones(data, bones, anchor)
                builder.put(model, data)
            row, src = rows.get(actor), rows.get(source)
            if row is not None and src is not None:
                for key in HEAPS:
                    row[key] = max(row.get(key, 0), src.get(key, 0))
        summary[SLOTS[slot]["label"]] = value
    return summary
