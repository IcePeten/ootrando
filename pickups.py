import copy
import math
import sys
import uuid
from pathlib import Path

import byml
import mmh3
import numpy as np
import sarc
from bntx import Texture

sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
from ainb import AINB
from ainb.param_common import ParamFlag

TEMPLATE = "Obj_Rupee_Blue"
ITEM_BASE = "Work/Actor/Obj_Item_Base.engine__actor__ActorParam.gyml"
TABLES = {
    "ActorInfo": "RSDB/ActorInfo.Product.111.rstbl.byml.zs",
    "GameActorInfo": "RSDB/GameActorInfo.Product.111.rstbl.byml.zs",
    "PouchActorInfo": "RSDB/PouchActorInfo.Product.111.rstbl.byml.zs",
}
FROM_ITEM = ("ActorNameRef", "AnimationRef", "ModelInfoRef", "PouchContentRef", "ASRef")


RUPOOR = "Obj_Rando_Rupoor"
RUPOOR_LOOK = "Obj_Rupee_Gold"
KEY_ITEM_HASH = byml.U32(1879595265)
NOT_PUSH_TO_POUCH_HASH = byml.U32(2292023464)
RUPOOR_MODEL = "Obj_Rupee_Void"
RUPOOR_COST = 10
RUPOOR_TEXT = {
    f"{RUPOOR}_Name": "Rupoor",
    f"{RUPOOR}_GetMessage": "Ugh! You got a Rupoor!",
    f"{RUPOOR}_GetCaption": f"A cursed black rupee. Touching it just\ncost you {RUPOOR_COST} rupees!",
    f"{RUPOOR}_Caption": f"A cursed black rupee. It takes {RUPOOR_COST} rupees\nfrom anyone who picks it up.",
}
RUPOOR_LOCAL = {
    f"{RUPOOR}_Name": "Rupoor",
    f"{RUPOOR}_GetMessage": "Ugh! You got a Rupoor!",
    f"{RUPOOR}_GetCaption": "A cursed black rupee. Touching it just cost you {0} rupees!",
    f"{RUPOOR}_Caption": "A cursed black rupee. It takes {0} rupees from anyone who picks it up.",
}


def rupoor_text(tr=None):
    if tr is None or tr.english:
        return dict(RUPOOR_TEXT)
    return {label: tr.fit(label, tr(text, RUPOOR_COST)) for label, text in RUPOOR_LOCAL.items()}


HEART_PIECE = "Obj_Heart_Piece"
HEART_CONTAINER = "Obj_Heart_Container"
SHAPE = "Phive/ShapeParam/Rupee_Body_0.phive__ShapeParam.bgyml"
CONTROLLER = "Phive/ControllerSetParam/Rupee.phive__ControllerSetParam.bgyml"
PHYSICS_BASE = "Work/Component/Physics/ProjectBase.engine__component__PhysicsParam.gyml"
BASE_LIFT = 0.15
SPOT_LIFT = 0.2
MAX_LIFT = 0.6
FLOAT_MARGIN = 0.03
CENTERS = ("Center", "CenterA", "CenterB", "OffsetTranslation")
AXES = ("X", "Y", "Z")
DYNAMIC = mmh3.hash("Dynamic", signed=False)
SPARKLE = "Obj_Heart_Piece"


def _clone(game, builder, source_name, name, pouch=None, actor_edit=None, info_edit=None, game_edit=None,
           extra=None):
    source = sarc.Sarc(game.read(_pack_path(source_name)))
    writer = sarc.SarcWriter.from_sarc(source)
    writer.files.update(extra or {})
    old = f"Actor/{source_name}.engine__actor__ActorParam.bgyml"
    actor, version, endian = _load(source.get_file(old).data)
    comps = actor.setdefault("Components", {})
    if pouch is not None:
        pouch_path = f"Component/PouchContentParam/{name}.game__component__PouchContentParam.bgyml"
        parent = "Work/" + _work_to_file(comps["PouchContentRef"]).replace(".bgyml", ".gyml")
        writer.files[pouch_path] = byml.dumps({"$parent": parent, **pouch}, version, endian)
        comps["PouchContentRef"] = _file_ref(pouch_path)
    if actor_edit:
        actor_edit(comps)
    del writer.files[old]
    writer.files[f"Actor/{name}.engine__actor__ActorParam.bgyml"] = byml.dumps(actor, version, endian)
    _, packed = writer.write()
    builder.put_new(_pack_path(name), bytes(packed), _pack_path(source_name))
    for key, path in TABLES.items():
        table = builder.placement(path)
        row = next((r for r in table if r["__RowId"] == source_name), None)
        if row is None:
            continue
        row = copy.deepcopy(row)
        row["__RowId"] = name
        if key == "ActorInfo" and info_edit:
            info_edit(row)
        if key == "GameActorInfo" and game_edit:
            game_edit(row)
        table.append(row)
        table.sort(key=lambda r: r["__RowId"])


def _void_info(row):
    row["FmdbName"] = RUPOOR_MODEL
    row["ActorName"] = RUPOOR
    for k in [k for k in row if k.startswith("ModelVariation")]:
        row.pop(k)


def _void(img):
    v = img[..., :3].astype(np.float32).max(axis=-1, keepdims=True) / 255
    tint = np.array([0.9, 0.75, 1.1], np.float32)
    out = img.copy()
    out[..., :3] = np.clip((0.03 + 0.2 * v) * tint * 255 + 0.5, 0, 255).astype(np.uint8)
    return out


def _void_model(game, builder):
    old, new = RUPOOR_LOOK.encode(), RUPOOR_MODEL.encode()
    model = f"Model/Obj_Rupee.{RUPOOR_LOOK}.bfres.zs"
    builder.put_new(model.replace(RUPOOR_LOOK, RUPOOR_MODEL), game.read(model).replace(old, new), model)
    tex = f"Tex/{RUPOOR_LOOK}_Alb.bntx.zs"
    t = Texture(game.read(tex).replace(old, new))
    t.recolor(_void)
    builder.put_new(tex.replace(RUPOOR_LOOK, RUPOOR_MODEL), t.dumps(), tex)


def rupoor(game, builder):
    _void_model(game, builder)
    source = sarc.Sarc(game.read(_pack_path(RUPOOR_LOOK)))
    info, version, endian = _load(source.get_file(
        f"Component/ModelInfo/{RUPOOR_LOOK}.engine__component__ModelInfo.bgyml").data)
    info["FmdbName"] = RUPOOR_MODEL
    info_path = f"Component/ModelInfo/{RUPOOR}.engine__component__ModelInfo.bgyml"

    def void(comps):
        comps["ModelInfoRef"] = _file_ref(info_path)
    _clone(game, builder, RUPOOR_LOOK, RUPOOR,
           pouch={"BundleActorNum": 0, "IsBundle": False, "Category": KEY_ITEM_HASH,
                  "SpecialDeal": NOT_PUSH_TO_POUCH_HASH, "EnableStock": False,
                  "PlayGetEventManyTimes": True, "IsAutoSaveAfterPlayGet": False},
           actor_edit=void, info_edit=_void_info, extra={info_path: byml.dumps(info, version, endian)})
    row = next(r for r in builder.placement(TABLES["PouchActorInfo"]) if r["__RowId"] == RUPOOR)
    row["BundleActorNum"] = 0
    row["PouchCategory"] = "KeyItem"
    row["PouchSpecialDeal"] = "NotPushToPouch"
    row["PouchGetType"] = "Small"


MAGIC_FIELDS = ("ExpansionAvility", "MPMax")
MAGIC_SOURCES = ("FairyBlessMP", "FairyBlessMPDouble")
PARAM_TABLES = "GameParameter/GameParameterTable/"


def magic_only_from_meter(game, builder):
    names = []
    for row in builder.placement(TABLES["PouchActorInfo"]):
        if row.get("ExpansionAvility") == "MPMaxUP" and row.get("PouchSpecialDeal") not in MAGIC_SOURCES:
            for key in MAGIC_FIELDS:
                row.pop(key, None)
            names.append(row["__RowId"])
    for name in names:
        path = _pack_path(name)
        if path not in builder.files and path not in game.files:
            continue
        source = _pack_sarc(game, builder, name)
        writer = sarc.SarcWriter.from_sarc(source)
        changed = False
        for f in source.get_files():
            if not f.name.startswith(PARAM_TABLES):
                continue
            params, version, endian = _load(f.data)
            if params.get("Components", {}).pop("ExpansionAbilityActor", None):
                writer.files[f.name] = byml.dumps(params, version, endian)
                changed = True
        if not changed:
            continue
        _, packed = writer.write()
        if path in game.files:
            builder.put(path, bytes(packed))
        else:
            key = path[:-len(".zs")]
            size = builder.restbl.get(key) or 0
            builder.put_new(path, bytes(packed), _pack_path(TEMPLATE))
            builder.restbl.set(key, max(size, builder.restbl.get(key)))


BOMB = "Item_Bomb"
BOMB_LIFT = f"Component/LiftableParam/{BOMB}.game__component__LiftableParam.bgyml"
NO_LIFT_GRADE = mmh3.hash("None", signed=False)


def bombs_without_bracelet(game, builder):
    source = _pack_sarc(game, builder, BOMB)
    writer = sarc.SarcWriter.from_sarc(source)
    lift, version, endian = _load(source.get_file(BOMB_LIFT).data)
    lift["LiftGrade"] = type(lift["LiftGrade"])(NO_LIFT_GRADE)
    writer.files[BOMB_LIFT] = byml.dumps(lift, version, endian)
    _, packed = writer.write()
    builder.put(_pack_path(BOMB), bytes(packed))


SHOP_PARAM_DIR = "Component/ShopParam/"
SHOP_BOMBS = ("Work/Actor/Shop_BombBundle_", "Work/Actor/Shop_BombchuBundle_")


def _shop_slots(game):
    slots = {}
    for path in game.glob("Banc/*/*.bcett.byml.zs"):
        raw = game.read(path)
        if b"ShopItemIndex" not in raw:
            continue
        actors = byml.loads(raw)[0].get("Actors", [])
        index = {int(a["Hash"]): (a.get("Dynamic") or {}).get("ShopItemIndex") for a in actors}
        for a in actors:
            for link in a.get("Links") or []:
                h = int(link["Dst"])
                if h in index and index[h] is not None:
                    slots[h] = (a["Gyaml"], int(index[h]), path)
    return slots


def _shop_groups(game, builder, owners):
    files = {o: sorted(f.name for f in _pack_sarc(game, builder, o).get_files() if f.name.startswith(SHOP_PARAM_DIR))
             for o in owners if _pack_path(o) in game.files}
    group = {o: o for o in files}

    def root(o):
        while group[o] != o:
            o = group[o]
        return o
    first = {}
    for o, names in files.items():
        for name in names:
            if name in first:
                group[root(o)] = root(first[name])
            else:
                first[name] = o
    return {o: root(o) for o in files}, files


def shop_stock(game, builder, shelf_items):
    slots = _shop_slots(game)
    groups, files = _shop_groups(game, builder, {owner for owner, _, _ in slots.values()})
    chosen = {}
    for h in sorted(shelf_items):
        if h in slots and slots[h][0] in groups:
            owner, i, _ = slots[h]
            chosen.setdefault((groups[owner], i), shelf_items[h])
    for h, (owner, i, path) in slots.items():
        item = chosen.get((groups.get(owner), i))
        actor = next((a for a in builder.placement(path)["Actors"] if int(a["Hash"]) == h), None)
        if item and actor and actor["Gyaml"] != item:
            actor["Gyaml"] = item
            shelf_items[h] = item
    edits = {}
    for (g, i), item in chosen.items():
        for owner in (o for o, r in groups.items() if r == g):
            for name in files[owner]:
                edits.setdefault(name, {})[i] = item
    for path in game.glob("Pack/Actor/Npc_*.pack.zs"):
        name = path[len("Pack/Actor/"):-len(".pack.zs")]
        source = _pack_sarc(game, builder, name)
        writer = sarc.SarcWriter.from_sarc(source)
        changed = False
        for f in source.get_files():
            wanted = edits.get(f.name)
            if not wanted:
                continue
            param, version, endian = _load(f.data)
            goods = param.get("GoodsList", [])
            for i, item in wanted.items():
                if i >= len(goods):
                    continue
                actor = f"Work/Actor/{item}.engine__actor__ActorParam.gyml"
                if goods[i].get("Actor") == actor:
                    continue
                goods[i] = {"Actor": actor, "StockNum": -1}
                changed = True
            writer.files[f.name] = byml.dumps(param, version, endian)
        if changed:
            _, packed = writer.write()
            builder.put(path, bytes(packed))


def shop_bombs_need_bag(game, builder, flag):
    for path in game.glob("Pack/Actor/Npc_*Shop*.pack.zs"):
        name = path[len("Pack/Actor/"):-len(".pack.zs")]
        source = _pack_sarc(game, builder, name)
        writer = sarc.SarcWriter.from_sarc(source)
        changed = False
        for f in source.get_files():
            if not f.name.startswith(SHOP_PARAM_DIR):
                continue
            param, version, endian = _load(f.data)
            gated = [goods["Release"] for goods in param.get("GoodsList", [])
                     if str(goods.get("Actor", "")).startswith(SHOP_BOMBS)
                     and (goods.get("Release") or {}).get("SoldOutGameData")]
            for release in gated:
                release["SoldOutGameData"] = flag
            if gated:
                writer.files[f.name] = byml.dumps(param, version, endian)
                changed = True
        if changed:
            _, packed = writer.write()
            builder.put(path, bytes(packed))


LIFT_ROCK = "Obj_LiftRock_A_01"
RESPAWN_ROCK = "Obj_Rando_LiftRock_A_01"
ALWAYS_RESPAWN = "?Component/ActorGameDataSetting/AlwaysRespawn.game__component__ActorGameDataSetting.bgyml"
RESPAWN_POT = "Obj_Pot_A_05_Respawn"
RESPAWN_DEATH = ("Component/DeathParam/Obj_AllowDeathDuringEventIfNotAffiliationAIGroup_AlwaysRespawn"
                 ".game__component__DeathParam.bgyml")


def respawn_name(game, name):
    if name.endswith("_Respawn"):
        return name
    if _pack_path(name + "_Respawn") in game.files:
        return name + "_Respawn"
    return "Obj_Rando_" + name.split("_", 1)[1]


def respawn_clones(game, builder, names):
    clones = {name: source for name, source in names.items() if _pack_path(name) not in game.files}
    if not clones:
        return
    death = bytes(sarc.Sarc(game.read(_pack_path(RESPAWN_POT))).get_file(RESPAWN_DEATH).data)

    def always(comps):
        comps["ActorGameDataSetting"] = ALWAYS_RESPAWN
        comps["DeathRef"] = _file_ref(RESPAWN_DEATH)
    for name, source in sorted(clones.items()):
        _clone(game, builder, source, name, actor_edit=always,
               game_edit=lambda row: row.pop("IsRespawn", None), extra={RESPAWN_DEATH: death})
        actor_file = f"Actor/{name}.engine__actor__ActorParam.bgyml"
        _size_like(game, builder, actor_file, _pack_files(game, builder, name)[actor_file],
                   f"Actor/{source}.engine__actor__ActorParam.bgyml",
                   {f.name: bytes(f.data) for f in sarc.Sarc(game.read(_pack_path(source))).get_files()})


PROCEDURES_DIR = "System/CombinationDataTableData/"
PROCEDURES_SUFFIX = "_game__death__DeathReasonProcedures.pp__CombinationDataTableData.bgyml"
DEFAULT_PROCEDURES = PROCEDURES_DIR + "Default" + PROCEDURES_SUFFIX
CELL_TYPE = "game__death__DeathReasonProceduresCell"
TAKEN_DEATH = "Component/DeathParam/Rando_KeepUntilTaken.game__component__DeathParam.bgyml"
# Their "come back until taken" copy crashed Death Mountain Trail while it loaded. The copy that always comes back is fine.
NO_TAKEN = {"Obj_BrokenRock_A_01", "Obj_BrokenRock_A_02"}


def taken_death_path(source):
    return TAKEN_DEATH.replace("Rando_KeepUntilTaken.", f"Rando_KeepUntilTaken_{source}.")


def taken_name(name):
    return "Obj_Rando_" + name.split("_", 1)[1] + "_UntilTaken"


def _work_path(path):
    return "Work/" + path.replace(".bgyml", ".gyml")


def _resolve(files, game, work):
    path = _work_to_file(work)
    if path in files:
        return path, byml.loads(files[path])[0]
    if path in game.files:
        return path, byml.loads(game.read(path))[0]
    return path, None


def _inherited(files, game, doc, key, section=None):
    while doc is not None:
        values = doc.get(section, {}) if section else doc
        if key in values:
            return values[key]
        parent = doc.get("$parent")
        if not parent:
            return None
        _, doc = _resolve(files, game, parent)
    return None


def taken_clones(game, builder, names):
    if not names:
        return
    reasons = set(byml.loads(game.read(DEFAULT_PROCEDURES))[0]["CellList"])
    for name, source in sorted(names.items()):
        if _pack_path(name) in game.files:
            continue
        pack = sarc.Sarc(game.read(_pack_path(source)))
        files = {f.name: bytes(f.data) for f in pack.get_files()}
        _, actor = _resolve(files, game, f"Actor/{source}.engine__actor__ActorParam.bgyml")
        death_ref = _inherited(files, game, actor, "DeathRef", "Components") or \
            "?Component/DeathParam/Default.game__component__DeathParam.bgyml"
        death_path, death = _resolve(files, game, death_ref)
        procedures = _inherited(files, game, death, "DeathProcedures") or _work_path(DEFAULT_PROCEDURES)
        _, table = _resolve(files, game, procedures)
        cells = set(reasons)
        while table is not None:
            cells |= set(table.get("CellList", {}))
            _, table = _resolve(files, game, table["$parent"]) if table.get("$parent") else (None, None)
        table_path = f"{PROCEDURES_DIR}Rando_KeepUntilTaken_{source}{PROCEDURES_SUFFIX}"
        table = {"$parent": procedures, "CellList": {c: {"$type": CELL_TYPE, "IsSetGmdRespawnFlagToFalse": False}
                                                      for c in sorted(cells)},
                 "TableType": "Work/System/CombinationDataTable/game__death__DeathReasonProcedures.pp__"
                              "CombinationDataTable.gyml"}
        _, version, endian = byml.loads(game.read(DEFAULT_PROCEDURES))
        builder.put_new(table_path, byml.dumps(table, version, endian), DEFAULT_PROCEDURES)
        death_file = byml.dumps({"$parent": _work_path(death_path), "DeathProcedures": _work_path(table_path)},
                                version, endian)
        taken_death = taken_death_path(source)

        def edit(comps, taken_death=taken_death):
            comps["DeathRef"] = _file_ref(taken_death)
        _clone(game, builder, source, name, actor_edit=edit, extra={taken_death: death_file})
        _size_like(game, builder, taken_death, death_file, death_path, files)
        actor_file = f"Actor/{name}.engine__actor__ActorParam.bgyml"
        packed = _pack_files(game, builder, name)
        _size_like(game, builder, actor_file, packed[actor_file],
                   f"Actor/{source}.engine__actor__ActorParam.bgyml", files)


SPOT_PREFIX = "Obj_Rando_Spot_"
SPOT_FLAG = "Rando_TakenSpot_"
DEATH_NODE = "ExecuteDeathSignalDeathProcedure"
SET_FLAG_PACK = "Enemy_MiddleBoss_GerudoThief"
SET_FLAG_AI = "AI/EnemyMiddleBossGerudoThief.action.InterruptDie.module.ainb"
SET_FLAG_NODE = "OneShotSetNonStructGameDataBool"
WAIT_AI_PACK = HEART_PIECE
WAIT_AI_DROP = "OneShotHeartPieceTakenDeadAfter"
WAIT_DEATH_PACK = "Obj_Token_Gold"
WAIT_DEATH = "Component/DeathParam/Item_Token_Gold.game__component__DeathParam.bgyml"
GLOBAL_AI = "Pack/AI.Global.Product.111.pack.zs"
LOOK_REFS = ("ModelInfoRef", "ActorNameRef", "ELinkRef", "SLinkRef", "CaptureRef", "AttentionSenderRef",
             "PouchContentRef", "GameParameterTableRef", "ActorPositionCalculatorRef")
PICKUP_REFS = ("EventPerformerRef", "ASRef", "ASInfoRef", "AnimationRef", "LiftableRef", "CaptureRef", "SLinkRef")
HEAP_FIELDS = ("InstanceHeapSize", "PreActorRenderInfoHeapSize")
BODY_LAYER = "MainRigidBodyLayer"
DROP_REFS = ("LiftableRef", "AttentionSenderRef")
FALL_REFS = ("PhysicsRef", "GameParameterTableRef")
FLOAT_BODY_PACK = "Obj_Token_Gold"
LITERAL = 0x800000


INFO_SIZE_LIKE = "AI/AIInfo/Item_Token_Gold.engine__actor__AIInfo.bgyml"
INFO_SIZE_PACK = "Obj_Token_Gold"
DEFAULT_OVERHEAD = 1024


def _size_like(game, builder, path, data, like, files):
    original = files.get(like)
    if original is None and like == INFO_SIZE_LIKE:
        original = sarc.Sarc(game.read(_pack_path(INFO_SIZE_PACK))).get_file(like).data
    if original is None and like in game.files:
        original = game.read(like)
    entry = builder.restbl.get(like)
    overhead = entry - len(original) if entry and original is not None else DEFAULT_OVERHEAD
    builder.restbl.set(path, len(data) + max(overhead, DEFAULT_OVERHEAD // 4))


# What an enemy drops besides the shuffled items, that a spot's own copy can stand in for: they all share the logic of a
# dropped rupee, which every shuffled item's floor copy is made from too. A Rupoor works by its name, so it can't.
SPOT_JUNK = {"Obj_Heart", "Obj_MagicJar_Small", "Obj_MagicJar_Large", "Obj_ArrowBundle_Small",
             *(f"Obj_Rupee_{color}" for color in ("Green", "Blue", "Red", "Purple", "Gold"))}


def spot_name(hash_):
    return f"{SPOT_PREFIX}{int(hash_):016X}"


def spot_flag(hash_):
    return f"{SPOT_FLAG}{int(hash_):016X}"


def _pack_sarc(game, builder, name):
    path = _pack_path(name)
    if path in builder.files:
        import zstandard
        dctx = zstandard.ZstdDecompressor(dict_data=game.dictionary_for(path))
        return sarc.Sarc(dctx.decompressobj().decompress(builder.files[path]))
    return sarc.Sarc(game.read(path))


def _pack_files(game, builder, name):
    return {f.name: bytes(f.data) for f in _pack_sarc(game, builder, name).get_files()}


def _ai_files(game, files, source):
    actor = byml.loads(files[f"Actor/{source}.engine__actor__ActorParam.bgyml"])[0]
    info_path = _work_to_file(_inherited(files, game, actor, "AIInfoRef", "Components"))
    info = files.get(info_path) or game.read(info_path)
    ai_path = "AI/" + byml.loads(info)[0]["RootAIRef"].rsplit("/", 1)[1] + "b"
    if ai_path in files:
        return ai_path, files[ai_path]
    return ai_path, bytes(sarc.Sarc(game.read(GLOBAL_AI)).get_file(ai_path).data)


def _set_flag_node(game):
    thief = AINB.from_binary(bytes(sarc.Sarc(game.read(_pack_path(SET_FLAG_PACK))).get_file(SET_FLAG_AI).data))
    return next(n for n in thief.nodes if n.name == SET_FLAG_NODE)


def _flagged_ai(data, template, flag, drop_node=None):
    a = AINB.from_binary(data)
    death = next(i for i, n in enumerate(a.nodes) if n.name == DEATH_NODE)
    group = next(n for n in a.nodes if any(c.node_index == death for c in n.child_plugs))
    if drop_node:
        drop = next(i for i, n in enumerate(a.nodes) if n.name == drop_node)
        group.child_plugs[:] = [c for c in group.child_plugs if c.node_index != drop]
    node = copy.deepcopy(template)
    node.index, node.guid = len(a.nodes), str(uuid.uuid4())
    name = next(p for p in node.params.string_inputs if p.name == "GameDataFullName")
    name.default_value = flag
    name.source.flags = ParamFlag(LITERAL)
    next(p for p in node.params.bool_inputs if p.name == "Value").default_value = True
    a.nodes.append(node)
    plug = copy.deepcopy(next(c for c in group.child_plugs if c.node_index == death))
    plug.node_index = node.index
    group.child_plugs.insert(0, plug)
    return a


def _merge_blackboards(game, writer, comps, name, owners, version, endian):
    tables = []
    for files, doc in owners:
        ref = _inherited(files, game, doc, "BlackboardRef", "Components")
        info = _resolve(files, game, ref)[1] if ref else None
        for table in (info or {}).get("BlackboardParamTables", []):
            if table not in tables:
                tables.append(table)
    if tables:
        board = f"Component/Blackboard/BlackboardInfo/{name}.engine__component__BlackboardInfo.bgyml"
        writer.files[board] = byml.dumps({"BlackboardParamTables": tables}, version, endian)
        comps["BlackboardRef"] = _file_ref(board)


def _float_like_token(game, builder, writer, files, actor, name, version, endian):
    """The heart's own shape on a Gold Skulltula token's body. The game's heart body only lets Link touch it, so the
    Boomerang and Hookshot went straight through. The token's body stays where it appears too, and they can hit it."""
    token = _pack_files(game, builder, FLOAT_BODY_PACK)
    token_actor = byml.loads(token[f"Actor/{FLOAT_BODY_PACK}.engine__actor__ActorParam.bgyml"])[0]
    _, token_physics = _resolve(token, game, _inherited(token, game, token_actor, "PhysicsRef", "Components"))
    _, token_controller = _resolve(token, game, _inherited(token, game, token_physics, "ControllerSetPath"))
    body = next(e for e in _inherited(token, game, token_controller, "RigidBodyEntityNamePathAry")
                if e["Name"] == "Body")
    body_file = _work_to_file(body["FilePath"])
    if body_file in token:
        writer.files.setdefault(body_file, token[body_file])
    physics_path, physics = _resolve(files, game, _inherited(files, game, actor, "PhysicsRef", "Components"))
    _, controller = _resolve(files, game, _inherited(files, game, physics, "ControllerSetPath"))
    controller = copy.deepcopy(controller)
    bodies = copy.deepcopy(_inherited(files, game, controller, "RigidBodyEntityNamePathAry"))
    for entry in bodies:
        if entry["Name"] == "Body":
            entry["FilePath"] = body["FilePath"]
    controller["RigidBodyEntityNamePathAry"] = bodies
    controller_path = f"Phive/ControllerSetParam/{name}.phive__ControllerSetParam.bgyml"
    writer.files[controller_path] = byml.dumps(controller, version, endian)
    floating_path = f"Component/Physics/{name}.engine__component__PhysicsParam.bgyml"
    writer.files[floating_path] = byml.dumps(
        {"$parent": _work_path(physics_path), "ControllerSetPath": _work_path(controller_path)}, version, endian)
    return _file_ref(floating_path)


def _grab_like_item(game, builder, writer, files, actor, item, name, version, endian, falling=False):
    """A boomerang or hookshot can't grab the game's own hearts, so they get a dropped item's grab and pickup.

    Falling hearts also take its body, and its game parameters, which say how fast a dropped item falls and bounces.
    Without those the heart's AI drifted down for ages and couldn't be picked up until it landed (BZ, December 17)."""
    drop = _pack_files(game, builder, floor_name(item))
    drop_actor = byml.loads(drop[f"Actor/{floor_name(item)}.engine__actor__ActorParam.bgyml"])[0]
    comps = actor["Components"]
    for key in DROP_REFS + FALL_REFS if falling else DROP_REFS:
        comps[key] = _inherited(drop, game, drop_actor, key, "Components")
    if not falling:
        comps["PhysicsRef"] = _float_like_token(game, builder, writer, files, actor, name, version, endian)
    for path, data in drop.items():
        if not path.startswith(("Actor/", "AI/")):
            writer.files.setdefault(path, data)
    _merge_blackboards(game, writer, comps, name, ((drop, drop_actor), (files, actor)), version, endian)


def spot_clones(game, builder, spots, flag_ai=True, falling_hearts=False):
    if not spots:
        return
    template = _set_flag_node(game)
    sources = {}
    for name, (item, flag) in sorted(spots.items()):
        if item not in sources:
            sources[item] = _pack_sarc(game, builder, item)
        item_files = {f.name: bytes(f.data) for f in sources[item].get_files()}
        source = item
        if DEATH_NODE.encode() not in _ai_files(game, item_files, item)[1]:
            source = WAIT_AI_PACK
            if source not in sources:
                sources[source] = _pack_sarc(game, builder, source)
        files = {f.name: bytes(f.data) for f in sources[source].get_files()}
        ai_path, ai_data = _ai_files(game, files, source)
        if flag_ai:
            a = _flagged_ai(ai_data, template, flag)
        else:
            a = AINB.from_binary(ai_data)
        a.filename = f"{name}.root"
        ai_file = f"AI/{name}.root.ainb"
        info_file = f"AI/AIInfo/{name}.engine__actor__AIInfo.bgyml"
        old_actor = f"Actor/{source}.engine__actor__ActorParam.bgyml"
        actor, version, endian = _load(files[old_actor])
        comps = actor.setdefault("Components", {})
        comps["AIInfoRef"] = _file_ref(info_file)
        writer = sarc.SarcWriter.from_sarc(sources[source])
        del writer.files[old_actor]
        own_body = False
        vessel = item in (HEART_PIECE, HEART_CONTAINER)
        if source != item:
            item_actor = byml.loads(item_files[f"Actor/{item}.engine__actor__ActorParam.bgyml"])[0]
            for key in LOOK_REFS if vessel else dict.fromkeys(LOOK_REFS + PICKUP_REFS):
                value = _inherited(item_files, game, item_actor, key, "Components")
                if value is not None:
                    comps[key] = value
                elif not vessel and key in PICKUP_REFS:
                    comps.pop(key, None)
            if not vessel:
                body = _inherited(item_files, game, item_actor, "PhysicsRef", "Components")
                if body:
                    comps["PhysicsRef"] = body
                    own_body = True
            for path, data in item_files.items():
                if not path.startswith(("Actor/", "AI/")):
                    writer.files.setdefault(path, data)
            if not vessel:
                _merge_blackboards(game, writer, comps, name, ((item_files, item_actor), (files, actor)),
                                   version, endian)
        if vessel:
            _grab_like_item(game, builder, writer, files, actor, item, name, version, endian, falling_hearts)
            own_body = True
        if not own_body and f"Phive/ShapeParam/{source}_Body_0.phive__ShapeParam.bgyml" not in files and \
                (b"ExecuteDropBound" in ai_data or _dynamic(files, game, actor)):
            row = next((r for r in builder.placement(TABLES["ActorInfo"]) if r["__RowId"] == item), {})
            low = float((row.get("ModelAabbMin") or {}).get("Y", 0.0))
            lifted = _lifted_physics(game, files, writer, actor, name, -min(MAX_LIFT, SPOT_LIFT + max(0.0, -low)),
                                     version, endian)
            if lifted:
                comps["PhysicsRef"] = lifted
        if item in (HEART_PIECE, HEART_CONTAINER) and "PouchContentRef" in comps:
            pouch_file = f"Component/PouchContentParam/{name}.game__component__PouchContentParam.bgyml"
            parent = "Work/" + _work_to_file(comps["PouchContentRef"]).replace(".bgyml", ".gyml")
            writer.files[pouch_file] = byml.dumps({"$parent": parent, "DefaultAutoGet": True}, version, endian)
            comps["PouchContentRef"] = _file_ref(pouch_file)
        writer.files[ai_file] = a.to_binary()
        writer.files[info_file] = byml.dumps({"RootAIRef": f"Work/AI/Root/{name}.root.ain"}, version, endian)
        actor_file = f"Actor/{name}.engine__actor__ActorParam.bgyml"
        writer.files[actor_file] = byml.dumps(actor, version, endian)
        for path, like in ((ai_file, ai_path), (info_file, INFO_SIZE_LIKE), (actor_file, old_actor)):
            _size_like(game, builder, path, writer.files[path], like, files)
        _, packed = writer.write()
        builder.put_new(_pack_path(name), bytes(packed), _pack_path(WAIT_DEATH_PACK))
        for key, path in TABLES.items():
            table = builder.placement(path)
            row = next((r for r in table if r["__RowId"] == item), None)
            if row is None:
                continue
            row = copy.deepcopy(row)
            row["__RowId"] = name
            row.pop("IsRespawn", None)
            like = {source, floor_name(item)} if vessel else {source}
            for base in [r for r in table if r["__RowId"] in like]:
                for heap in HEAP_FIELDS:
                    if heap in row and heap in base:
                        row[heap] = max(row[heap], base[heap])
                if vessel and BODY_LAYER in base and base["__RowId"] != source:
                    row[BODY_LAYER] = base[BODY_LAYER]
            table.append(row)
    for path in TABLES.values():
        builder.placement(path).sort(key=lambda r: r["__RowId"])


def _shift(info):
    low = float((info.get("ModelAabbMin") or {}).get("Y", 0.0))
    return max(-MAX_LIFT, min(0.0, low - BASE_LIFT))


def _raised_physics(template, writer, name, shift, version, endian):
    shape, sv, se = _load(template.get_file(SHAPE).data)
    _sink(shape, shift)
    shape_path = f"Phive/ShapeParam/{name}_Body_0.phive__ShapeParam.bgyml"
    writer.files[shape_path] = byml.dumps(shape, sv, se)
    controller, cv, ce = _load(template.get_file(CONTROLLER).data)
    for entry in controller["ShapeNamePathAry"]:
        if entry["Name"] == "Body_Body":
            entry["FilePath"] = "Work/" + shape_path.replace(".bgyml", ".gyml")
    controller_path = f"Phive/ControllerSetParam/{name}.phive__ControllerSetParam.bgyml"
    writer.files[controller_path] = byml.dumps(controller, cv, ce)
    physics_path = f"Component/Physics/{name}.engine__component__PhysicsParam.bgyml"
    writer.files[physics_path] = byml.dumps(
        {"$parent": PHYSICS_BASE, "ControllerSetPath": "Work/" + controller_path.replace(".bgyml", ".gyml")},
        version, endian)
    return _file_ref(physics_path)


def _sink(shape, shift, grow=True):
    prims = [(kind, p) for kind, v in shape.items() if isinstance(v, list) for p in v if isinstance(p, dict)]
    if not prims or any(kind not in ("Sphere", "Capsule") for kind, _ in prims):
        return
    lo, hi = {}, {}
    for _, prim in prims:
        keys = [k for k in CENTERS if k in prim]
        move = min(0.0, max(shift, -min((float(prim[k]["Y"]) for k in keys), default=0.0)))
        for k in keys:
            prim[k]["Y"] = float(prim[k]["Y"]) + move
        if grow:
            prim["Radius"] = float(prim["Radius"]) + move - shift
        radius = float(prim["Radius"])
        for point in [prim[k] for k in keys] or [dict.fromkeys(AXES, 0.0)]:
            for a in AXES:
                lo[a] = min(lo.get(a, math.inf), float(point[a]) - radius)
                hi[a] = max(hi.get(a, -math.inf), float(point[a]) + radius)
    auto = shape.get("AutoCalc")
    if not auto:
        return
    for a in AXES:
        auto["Min"][a], auto["Max"][a], auto["Center"][a] = lo[a], hi[a], (lo[a] + hi[a]) / 2
    if len(prims) == 1:
        auto["Volume"], auto["Tensor"] = _mass(*prims[0])


def _mass(kind, prim):
    r = float(prim["Radius"])
    ball = 4 / 3 * math.pi * r ** 3
    axis = {a: float(prim["CenterA"][a]) - float(prim["CenterB"][a]) for a in AXES} if kind == "Capsule" else {}
    length = math.sqrt(sum(v * v for v in axis.values()))
    if not length:
        return ball, dict.fromkeys(AXES, 0.4 * r * r)
    across, along = (3 * r * r + length * length) / 12, r * r / 2
    return (math.pi * r * r * length + ball,
            {a: across + (along - across) * (axis[a] / length) ** 2 for a in AXES})


def _lifted_physics(game, files, writer, actor, name, shift, version, endian):
    physics_ref = _inherited(files, game, actor, "PhysicsRef", "Components")
    if not physics_ref:
        return None
    physics_path, physics = _resolve(files, game, physics_ref)
    controller_ref = _inherited(files, game, physics, "ControllerSetPath")
    if not controller_ref:
        return None
    _, controller = _resolve(files, game, controller_ref)
    if controller is None or "ShapeNamePathAry" not in controller:
        return None
    controller = copy.deepcopy(controller)
    for entry in controller["ShapeNamePathAry"]:
        if not entry["Name"].startswith("Body"):
            continue
        _, shape = _resolve(files, game, entry["FilePath"])
        if shape is None:
            continue
        shape = copy.deepcopy(shape)
        _sink(shape, shift, grow=False)
        shape_path = f"Phive/ShapeParam/{name}_{entry['Name']}.phive__ShapeParam.bgyml"
        writer.files[shape_path] = byml.dumps(shape, version, endian)
        entry["FilePath"] = _work_path(shape_path)
    controller_path = f"Phive/ControllerSetParam/{name}.phive__ControllerSetParam.bgyml"
    writer.files[controller_path] = byml.dumps(controller, version, endian)
    lifted_path = f"Component/Physics/{name}.engine__component__PhysicsParam.bgyml"
    writer.files[lifted_path] = byml.dumps(
        {"$parent": _work_path(physics_path), "ControllerSetPath": _work_path(controller_path)}, version, endian)
    return _file_ref(lifted_path)


def _dynamic(files, game, actor):
    physics_ref = _inherited(files, game, actor, "PhysicsRef", "Components")
    if not physics_ref:
        return True
    _, physics = _resolve(files, game, physics_ref)
    controller_ref = _inherited(files, game, physics, "ControllerSetPath")
    if not controller_ref:
        return True
    _, controller = _resolve(files, game, controller_ref)
    bodies = _inherited(files, game, controller, "RigidBodyEntityNamePathAry") or []
    body = next((e for e in bodies if e["Name"] == "Body"), None)
    if body is None:
        return True
    _, rigid = _resolve(files, game, body["FilePath"])
    return int(_inherited(files, game, rigid, "MotionType") or DYNAMIC) == DYNAMIC


def float_lift(game, builder, name):
    if not name.startswith(("Obj_", "Item_")) or _pack_path(name) not in game.files:
        return 0.0
    files = {f.name: bytes(f.data) for f in sarc.Sarc(game.read(_pack_path(name))).get_files()}
    actor_file = f"Actor/{name}.engine__actor__ActorParam.bgyml"
    if actor_file not in files or _dynamic(files, game, byml.loads(files[actor_file])[0]):
        return 0.0
    return floor_lift(builder, name)


def floor_lift(builder, name):
    look = LOOK_OVERRIDES.get(name, name)
    rows = {r["__RowId"]: r for r in builder.placement(TABLES["ActorInfo"]) if r["__RowId"] == look}
    row = look_row(rows, name) if rows else {}
    low = float((row.get("ModelAabbMin") or {}).get("Y", 0.0))
    return min(MAX_LIFT, FLOAT_MARGIN - low) if low < 0 else 0.0


def floor_name(item):
    return "Obj_Rando_" + item.split("_", 1)[1]


def is_pickup(item):
    return item.startswith("Item_") or item in (HEART_PIECE, HEART_CONTAINER)


def _pack_path(name):
    return f"Pack/Actor/{name}.pack.zs"


def _work_to_file(ref):
    return ref.lstrip("?").replace("Work/", "", 1).replace(".gyml", ".bgyml")


def _file_ref(path):
    return "?" + path


def _load(data):
    root, version, endian = byml.loads(bytes(data))
    return root, version, endian


def build(game, builder, items):
    items = sorted({i for i in items if is_pickup(i) and _pack_path(i) in game.files})
    if not items:
        return {}
    template = sarc.Sarc(game.read(_pack_path(TEMPLATE)))
    tables = {k: builder.placement(p) for k, p in TABLES.items()}
    rows = {k: {r["__RowId"]: r for r in t} for k, t in tables.items()}
    made = {}
    for item in items:
        name = floor_name(item)
        floor_clone(game, builder, template, tables, rows, item, name, sarc.Sarc(game.read(_pack_path(item))))
        made[item] = name
    for t in tables.values():
        t.sort(key=lambda r: r["__RowId"])
    return made


LOOK_OVERRIDES = {}
LOOK_MODELS = {}


def look_row(rows, item):
    row = dict(rows[LOOK_OVERRIDES.get(item, item)])
    model = LOOK_MODELS.get(item)
    if model:
        row["FmdbName"] = model["fmdb"]
        for key in ("ModelAabbMin", "ModelAabbMax"):
            if key in row:
                row[key] = {axis: float(value) * model["scale"] for axis, value in row[key].items()}
    return row


def _borrow_look(game, writer, item):
    donor = LOOK_OVERRIDES.get(item)
    if not donor:
        return None
    model = LOOK_MODELS.get(item)
    pack = sarc.Sarc(game.read(_pack_path(donor)))
    ref = None
    for f in pack.get_files():
        if f.name.startswith("Component/ModelInfo/"):
            name, data = f.name, bytes(f.data)
            if model:
                info, version, endian = _load(data)
                info["FmdbName"] = model["fmdb"]
                name = f"Component/ModelInfo/{model['fmdb']}.engine__component__ModelInfo.bgyml"
                data = byml.dumps(info, version, endian)
            writer.files[name] = data
            ref = _file_ref(name)
    return ref


def floor_clone(game, builder, template, tables, rows, item, name, source, pouch=None, pouch_row=None):
    writer = sarc.SarcWriter.from_sarc(template)
    for f in template.get_files():
        if f.name.startswith("Actor/Obj_Rupee"):
            del writer.files[f.name]
    item_actor_path = f"Actor/{item}.engine__actor__ActorParam.bgyml"
    for f in source.get_files():
        if f.name.startswith("Actor/"):
            continue
        writer.files[f.name] = bytes(f.data)
    item_actor, version, endian = _load(source.get_file(item_actor_path).data)
    item_comp = item_actor["Components"]

    base_table_path = "GameParameter/GameParameterTable/Obj_Item_Base.engine__actor__GameParameterTable.bgyml"
    table, tv, te = _load(template.get_file(base_table_path).data)
    if "GameParameterTableRef" in item_comp:
        src = source.get_file(_work_to_file(item_comp["GameParameterTableRef"]))
        if src is not None:
            table["Components"].update(_load(src.data)[0].get("Components", {}))
    table_path = f"GameParameter/GameParameterTable/{name}.engine__actor__GameParameterTable.bgyml"
    writer.files[table_path] = byml.dumps(table, tv, te)

    comps = {k: item_comp[k] for k in FROM_ITEM if k in item_comp}
    look_ref = _borrow_look(game, writer, item)
    if look_ref:
        comps["ModelInfoRef"] = look_ref
    comps["GameParameterTableRef"] = _file_ref(table_path)
    if pouch is not None:
        files = {f.name: bytes(f.data) for f in source.get_files()}
        for key in FROM_ITEM:
            inherited = None if key in comps else _inherited(files, game, item_actor, key, "Components")
            if inherited:
                comps[key] = inherited
    if "PouchContentRef" in comps:
        pouch_path = f"Component/PouchContentParam/{name}.game__component__PouchContentParam.bgyml"
        parent = "Work/" + _work_to_file(comps["PouchContentRef"]).replace(".bgyml", ".gyml")
        writer.files[pouch_path] = byml.dumps({"$parent": parent, "DefaultAutoGet": True, **(pouch or {})},
                                              version, endian)
        comps["PouchContentRef"] = _file_ref(pouch_path)
    comps["ASInfoRef"] = "?Component/ASInfo/Item_Obj.engine__component__ASInfo.bgyml"
    look_info = look_row(rows["ActorInfo"], item)
    comps["PhysicsRef"] = _raised_physics(template, writer, name, _shift(look_info), version, endian)
    elink_path = f"Component/ELink/{name}.engine__component__ELinkParam.bgyml"
    writer.files[elink_path] = byml.dumps({"UserName": SPARKLE}, version, endian)
    comps["ELinkRef"] = _file_ref(elink_path)
    actor = {"$parent": ITEM_BASE, "Components": comps}
    writer.files[f"Actor/{name}.engine__actor__ActorParam.bgyml"] = byml.dumps(actor, version, endian)
    _, packed = writer.write()
    builder.put_new(_pack_path(name), bytes(packed), _pack_path(TEMPLATE))

    info = copy.deepcopy(rows["ActorInfo"][TEMPLATE])
    src_info = rows["ActorInfo"][item]
    for key in ("FmdbName", "ModelProjectName", "AnimationResources", "ModelAabbMax", "ModelAabbMin"):
        if key in look_info:
            info[key] = copy.deepcopy(look_info[key])
        else:
            info.pop(key, None)
    for key in [k for k in info if k.startswith("ModelVariation")]:
        info.pop(key)
    info["ActorName"] = name if pouch is not None else src_info.get("ActorName", item)
    info["ELinkUserName"] = SPARKLE
    for key in ("InstanceHeapSize", "PreActorRenderInfoHeapSize"):
        info[key] = max(info.get(key, 0), src_info.get(key, 0), look_info.get(key, 0)) * 2
    info["__RowId"] = name
    tables["ActorInfo"].append(info)

    game_info = {k: v for k, v in rows["GameActorInfo"].get(TEMPLATE, {}).items()
                 if not k.startswith("ModelVariation")}
    game_info["__RowId"] = name
    tables["GameActorInfo"].append(game_info)

    if item in rows["PouchActorInfo"]:
        row = copy.deepcopy(rows["PouchActorInfo"][item])
        row["__RowId"] = name
        for key, value in (pouch_row or {}).items():
            if value is None:
                row.pop(key, None)
            else:
                row[key] = value
        tables["PouchActorInfo"].append(row)


DISPLAY_TEMPLATE = "Item_Boomerang"
DISPLAY_FROM_TEMPLATE = ("ASInfoRef", "ASRef")
DISPLAY_FROM_ITEM = ("ActorNameRef", "GameParameterTableRef", "ModelInfoRef", "PouchContentRef", "AnimationRef")


def chest_name(item):
    return item + "_Get"


def needs_display(game, item):
    if not item.startswith("Item_") or _pack_path(item) not in game.files:
        return False
    actor, _, _ = _load(sarc.Sarc(game.read(_pack_path(item))).get_file(
        f"Actor/{item}.engine__actor__ActorParam.bgyml").data)
    return "ASRef" not in actor.get("Components", {})


def chest_displays(game, builder, items):
    if not items:
        return
    template = sarc.Sarc(game.read(_pack_path(DISPLAY_TEMPLATE)))
    base, version, endian = _load(template.get_file(
        f"Actor/{DISPLAY_TEMPLATE}.engine__actor__ActorParam.bgyml").data)
    tables = {k: builder.placement(p) for k, p in TABLES.items()}
    rows = {k: {r["__RowId"]: r for r in t} for k, t in tables.items()}
    for item in sorted(items):
        name = chest_name(item)
        source = sarc.Sarc(game.read(_pack_path(item)))
        writer = sarc.SarcWriter.from_sarc(template)
        del writer.files[f"Actor/{DISPLAY_TEMPLATE}.engine__actor__ActorParam.bgyml"]
        for f in source.get_files():
            if not f.name.startswith("Actor/"):
                writer.files[f.name] = bytes(f.data)
        item_comps = _load(source.get_file(f"Actor/{item}.engine__actor__ActorParam.bgyml").data)[0]["Components"]
        comps = {k: base["Components"][k] for k in DISPLAY_FROM_TEMPLATE if k in base["Components"]}
        comps.update({k: item_comps[k] for k in DISPLAY_FROM_ITEM if k in item_comps})
        look_ref = _borrow_look(game, writer, item)
        if look_ref:
            comps["ModelInfoRef"] = look_ref
        anims = []
        pouch_name = "Pouch_" + item[len("Item_"):]
        if _pack_path(pouch_name) in game.files:
            pouch = sarc.Sarc(game.read(_pack_path(pouch_name)))
            for f in pouch.get_files():
                if not f.name.startswith("Actor/"):
                    writer.files[f.name] = bytes(f.data)
            pouch_comps = _load(pouch.get_file(
                f"Actor/{pouch_name}.engine__actor__ActorParam.bgyml").data)[0]["Components"]
            for k in ("AnimationRef", "GameParameterTableRef"):
                if k in pouch_comps:
                    comps[k] = pouch_comps[k]
            anim_file = comps.get("AnimationRef", "").lstrip("?")
            if anim_file in writer.files:
                anims = byml.loads(writer.files[anim_file])[0].get("AnimationResources", [])
        actor = {"$parent": base["$parent"], "Components": comps}
        writer.files[f"Actor/{name}.engine__actor__ActorParam.bgyml"] = byml.dumps(actor, version, endian)
        _, packed = writer.write()
        builder.put_new(_pack_path(name), bytes(packed), _pack_path(item))
        for key, table in tables.items():
            if item not in rows[key]:
                continue
            row = copy.deepcopy(rows[key][item])
            row["__RowId"] = name
            if key == "ActorInfo":
                row["ActorName"] = row.get("ActorName", item)
                donor = look_row(rows[key], item) if item in LOOK_OVERRIDES else None
                if donor:
                    for k in ("FmdbName", "ModelProjectName", "ModelAabbMax", "ModelAabbMin",
                              "InstanceHeapSize", "PreActorRenderInfoHeapSize"):
                        if k in donor:
                            row[k] = copy.deepcopy(donor[k])
                shown = anims or rows[key][DISPLAY_TEMPLATE].get("AnimationResources", [])[:1]
                row["AnimationResources"] = list(shown) + [r for r in row.get("AnimationResources", [])
                                                           if r not in shown]
            table.append(row)
    for t in tables.values():
        t.sort(key=lambda r: r["__RowId"])
