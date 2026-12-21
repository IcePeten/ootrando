import copy
import struct
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
from ainb import AINB

LAYOUT_ARCHIVE = "UI/Layout2Archive/Common.Product.100.Nin_Ounce_NVN2.blarc.zs"
LAYOUT = "PaSystemMenu_00.buil"
PANE = "Pa_Btn_00"
PANE_HASH = 0xC5524E51B4A38934
TEMPLATE_PANE = "Pa_Button_04"
BUTTON_SPACING = 188.0

MSBT = "LayoutMsg/PlusMenu_00.msbt"
LABEL = f"Pa_System_00-{PANE}-T_Btn_00"
TEXT = "Unstuck"

PLUS_MENU = "Sequence/PlusMenu.module.ainb"
LOAD_MODULE = "Sequence/_LocalModule_bde133631675.module.ainb"
MODULE = "Sequence/Unstuck.module.ainb"
SAFETY_MODULE = "Sequence/Retry.module.ainb"
STOP_SAFETY = "SeqOneShotGameSafetyMgrStopSafety"
CONDITION = f"Pa_System_00/{PANE}"
DISPATCH_TEMPLATE = "Pa_System_00/Pa_Button_04"


def _u64(b, off):
    return struct.unpack_from("<Q", b, off)[0]


def _cstr(b, off):
    return b[off:b.index(b"\0", off)].decode("latin1")


def _sections(b):
    table, count = struct.unpack_from("<I", b, 0x10)[0], struct.unpack_from("<I", b, 0x18)[0]
    out = {}
    for i in range(count):
        at = table + 0x28 * i
        assert b[at:at + 4] == b"BFSI"
        off, size = struct.unpack_from("<II", b, at + 4)
        out[_cstr(b, at + 0x18)] = (at, off, size)
    return out


def _table(b, at):
    names, ptrs, hashes, count = struct.unpack_from("<QQQI", b, at)
    return names, ptrs, hashes, count


def patch_layout(b):
    return add_button(b, PANE, PANE_HASH, TEMPLATE_PANE)


def add_button(b, pane, pane_hash, template):
    """Adds a System menu button named pane, a copy of template one button's spacing lower. template must be the
    layout's last pane. pane_hash is the hash every layout of the game gives that pane name."""
    b = bytearray(b)
    secs = _sections(b)
    pool_hdr, pool, pool_size = secs["StringPool"]
    main_hdr, main, main_size = secs["Default"]
    assert main + main_size == pool and pool + pool_size == len(b)
    root = main
    assert b[root:root + 3] == b"UIL"
    pane_desc, part_desc = root + 0x20, root + 0xC0

    p_names, p_ptrs, p_hashes, p_count = _table(b, pane_desc)
    panes = [_cstr(b, _u64(b, p_names + 8 * i)) for i in range(p_count)]
    assert pane not in panes
    t_pane = panes.index(template)
    assert t_pane == p_count - 1
    t_rec = _u64(b, p_ptrs + 8 * t_pane)

    q_names, q_ptrs, q_hashes, q_count = _table(b, part_desc)
    parts = [_cstr(b, _u64(b, q_names + 8 * i)) for i in range(q_count)]
    t_part = parts.index(template)
    t_part_rec = _u64(b, q_ptrs + 8 * t_part)
    header_end = min(p_names, p_ptrs, p_hashes)
    t_part_end = min([_u64(b, q_ptrs + 8 * i) for i in range(q_count) if _u64(b, q_ptrs + 8 * i) > t_part_rec]
                     + [v for v in (_u64(b, a) for a in range(root, header_end, 8)) if t_part_rec < v < pool]
                     + [pool])
    part_blob = bytes(b[t_part_rec:t_part_end])

    new_index = p_count
    new_part_index = q_count
    index_text = str(t_pane).encode()
    new_index_text = str(new_index).encode()

    extra_strings = bytearray()
    def add_string(s):
        off = pool_size + len(extra_strings)
        extra_strings.extend(s + b"\0")
        return off

    name_rel = add_string(pane.encode())
    index_rel = add_string(new_index_text)

    block = bytearray()
    base = pool

    def place(data, align=8):
        while (base + len(block)) % align:
            block.append(0)
        at = base + len(block)
        block.extend(data)
        return at

    rec = bytearray(b[t_rec:t_rec + 0x44])
    x, y = struct.unpack_from("<ff", rec, 0x1C)
    struct.pack_into("<f", rec, 0x20, y - BUTTON_SPACING)
    struct.pack_into("<I", rec, 0x34, new_index + 1)
    lo, hi = struct.unpack_from("<HH", rec, 0x40)
    struct.pack_into("<HH", rec, 0x40, lo, new_part_index)
    rec_at = place(rec)

    new_part_at = place(part_blob)

    p_names_new = [("str", _u64(b, p_names + 8 * i)) for i in range(p_count)] + [("new", name_rel)]
    p_ptrs_new = [("abs", _u64(b, p_ptrs + 8 * i)) for i in range(p_count)] + [("abs", rec_at)]
    p_hash_new = [("abs", _u64(b, p_hashes + 8 * i)) for i in range(p_count)] + [("abs", pane_hash)]
    q_names_new = [("str", _u64(b, q_names + 8 * i)) for i in range(q_count)] + [("new", name_rel)]
    q_ptrs_new = [("abs", _u64(b, q_ptrs + 8 * i)) for i in range(q_count)] + [("abs", new_part_at)]
    q_hash_new = [("abs", _u64(b, q_hashes + 8 * i)) for i in range(q_count)] + [("abs", pane_hash)]

    pending = []
    def place_array(values):
        at = place(bytes(8 * len(values)))
        for i, v in enumerate(values):
            pending.append((at + 8 * i, v))
        return at

    p_names_at, p_ptrs_at, p_hash_at = place_array(p_names_new), place_array(p_ptrs_new), place_array(p_hash_new)
    q_names_at, q_ptrs_at, q_hash_at = place_array(q_names_new), place_array(q_ptrs_new), place_array(q_hash_new)
    while len(block) % 8:
        block.append(0)
    shift = len(block)

    out = bytearray(b[:pool]) + block + b[pool:] + extra_strings

    for at in range(root, pool, 8):
        v = _u64(out, at)
        if pool <= v < pool + pool_size:
            struct.pack_into("<Q", out, at, v + shift)
    for at, (kind, v) in pending:
        if kind == "str":
            v += shift
        elif kind == "new":
            v = pool + shift + v
        struct.pack_into("<Q", out, at, v)

    reloc = new_part_at - t_part_rec
    for off in range(0, len(part_blob) - 7, 8):
        at = new_part_at + off
        v = _u64(part_blob, off)
        if t_part_rec <= v < t_part_end:
            struct.pack_into("<Q", out, at, v + reloc)
        elif pool <= v < pool + pool_size:
            if b[v:v + len(index_text) + 1] == index_text + b"\0":
                struct.pack_into("<Q", out, at, pool + shift + index_rel)
            else:
                struct.pack_into("<Q", out, at, v + shift)
        elif v == t_pane and off >= 0x38:
            struct.pack_into("<Q", out, at, new_index)

    struct.pack_into("<QQQI", out, pane_desc, p_names_at, p_ptrs_at, p_hash_at, p_count + 1)
    struct.pack_into("<QQQI", out, part_desc, q_names_at, q_ptrs_at, q_hash_at, q_count + 1)

    for i in range(p_count):
        r = _u64(out, p_ptrs_at + 8 * i)
        end = struct.unpack_from("<I", out, r + 0x34)[0]
        if i < t_pane and end == p_count:
            struct.pack_into("<I", out, r + 0x34, p_count + 1)

    struct.pack_into("<I", out, 0x08, len(out))
    struct.pack_into("<I", out, main_hdr + 8, main_size + shift)
    struct.pack_into("<II", out, pool_hdr + 4, pool + shift, pool_size + len(extra_strings))
    struct.pack_into("<Q", out, pool_hdr + 0x10, pool + shift)
    return bytes(out)


def _sarc_entries(d):
    count = struct.unpack_from("<H", d, 0x1A)[0]
    names_off = 0x20 + 16 * count + 8
    out = []
    for i in range(count):
        h, attr, start, end = struct.unpack_from("<IIII", d, 0x20 + 16 * i)
        name = ""
        if attr >> 24:
            p = names_off + (attr & 0xFFFF) * 4
            name = d[p:d.index(b"\0", p)].decode()
        out.append((name, start, end))
    return out


def replace_in_sarc(d, name, patch):
    data_off = struct.unpack_from("<I", d, 0xC)[0]
    entries = _sarc_entries(d)
    head = bytearray(d[:data_off])
    body = bytearray()
    shift = 0
    for i, (n, start, end) in enumerate(entries):
        blob = d[data_off + start:data_off + end]
        if n == name:
            blob = patch(blob)
        at = start + shift
        body.extend(bytes(at - len(body)))
        body.extend(blob)
        struct.pack_into("<II", head, 0x20 + 16 * i + 8, at, at + len(blob))
        growth = len(blob) - (end - start)
        if growth > 0:
            shift += (growth + 0xFFF) // 0x1000 * 0x1000
    tail = d[data_off + entries[-1][2]:] if entries else b""
    out = head + body + tail
    struct.pack_into("<I", out, 0x8, len(out))
    return bytes(out)


def unstuck_module(game):
    a = AINB.from_binary(game.read(LOAD_MODULE))
    a.filename = Path(MODULE).name.removesuffix(".ainb")
    a.commands[0].name = "Root"
    a.commands[0].guid = str(uuid.uuid4())
    change_index = next(i for i, n in enumerate(a.nodes) if n.name == "ChangeBanc.module")
    change = a.nodes[change_index]
    for p in change.params.bool_inputs:
        if p.name in ("IsLoadFromSaveData", "IsOverrideTraverseBasePos", "IsOverrideCancelSleepRot"):
            p.default_value = False
    change.child_plugs[:] = [c for c in change.child_plugs if c.name != "DoAfterDestroyBanc"]
    flag_index = next(i for i, n in enumerate(a.nodes) if n.name == "SeqOneShotSetNonStructGameDataBool")
    flag = a.nodes[flag_index]
    next(p for p in flag.params.string_inputs if p.name == "GameDataFullName").default_value = \
        "Sequence_IsAlreadyResetForLoadSave"
    next(p for p in flag.params.bool_inputs if p.name == "Value").default_value = True
    root = a.nodes[0]
    kids = root.child_plugs
    flag_plug = next(c for c in kids if c.node_index == flag_index)
    kids.remove(flag_plug)
    kids.insert(next(i for i, c in enumerate(kids) if c.node_index == change_index), flag_plug)
    stop = copy.deepcopy(next(n for n in AINB.from_binary(game.read(SAFETY_MODULE)).nodes if n.name == STOP_SAFETY))
    stop.index, stop.guid = len(a.nodes), str(uuid.uuid4())
    a.nodes.append(stop)
    stop_plug = copy.deepcopy(flag_plug)
    stop_plug.node_index = stop.index
    kids.insert(next(i for i, c in enumerate(kids) if c.node_index == change_index), stop_plug)
    save_list = next(i for i, n in enumerate(a.nodes) if n.name == "SeqExecuteCloseAndUnloadScreen"
                     and any(p.default_value == "SystemSaveLoad_00" for p in n.params.string_inputs))
    for n in a.nodes:
        if any(c.node_index == save_list for c in n.child_plugs):
            n.child_plugs[:] = [c for c in n.child_plugs if c.node_index != save_list]
    return a.to_binary()


def _selector_target(node, condition):
    return next(c for c in node.child_plugs if c.condition == condition)


def plus_menu(data):
    a = AINB.from_binary(data)
    nodes = a.nodes
    selectors = [n for n in nodes if n.type.name == "Element_StringSelector"
                 and any(c.condition == DISPATCH_TEMPLATE for c in n.child_plugs)]
    dispatch = next(n for n in selectors if nodes[_selector_target(n, DISPATCH_TEMPLATE).node_index].name == "SeqOneShotEnd")
    press = next(n for n in selectors if n is not dispatch)
    load = next(n for n in nodes if n.name == "_LocalModule_bde133631675.module")
    end_template = nodes[_selector_target(dispatch, DISPATCH_TEMPLATE).node_index]

    end_node = copy.deepcopy(end_template)
    run_node = copy.deepcopy(load)
    end_node.index, run_node.index = len(nodes), len(nodes) + 1
    end_node.guid, run_node.guid = str(uuid.uuid4()), str(uuid.uuid4())
    end_node.transition_plugs[0].node_index = run_node.index
    run_node.name = "Unstuck.module"
    nodes += [end_node, run_node]

    def insert(selector, target):
        template = _selector_target(selector, DISPATCH_TEMPLATE)
        plug = copy.deepcopy(template)
        plug.node_index, plug.condition = target, CONDITION
        kids = selector.child_plugs
        kids.insert(next(i for i, c in enumerate(kids) if c.is_default), plug)

    insert(dispatch, end_node.index)
    insert(press, _selector_target(press, "Pa_System_00/Pa_Button_00").node_index)
    module = next(m for m in a.modules if m.path == "_LocalModule_bde133631675.module.ainb")
    a.modules.append(type(module)("Unstuck.module.ainb", module.category, 1))
    return a.to_binary()


def build(game, builder):
    builder.put(LAYOUT_ARCHIVE, replace_in_sarc(builder.current(LAYOUT_ARCHIVE), LAYOUT, patch_layout))
    builder.put(PLUS_MENU, plus_menu(builder.current(PLUS_MENU)))
    builder.put_new(MODULE, unstuck_module(game), LOAD_MODULE)
