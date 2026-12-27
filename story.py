"""Keeps the story whole when it's played out of order, which a randomizer does all the time.

The game tracks each quest by the step it's on. It was built for one order, so a scene sets its step without looking, also
backward, and some rewards only wait at one exact step. Out of order that locks people out for good. Everything here
makes a scene look first, or makes a reward ask "did you get this yet?" instead of "which step are we on?".
"""
import io

import evfl
import mmh3
from ainb import AINB
from evfl.event import ActionEvent, SwitchEvent
from evfl.util import make_index, make_rindex

import byml
import keys
import pickups
import progressive
import sarc
import skips

PUSH, AND, OR, NOT, PUSH_EXP, ENUM_AFTER, VALUE = 0, 3, 4, 5, 10, 12, 2
IS_BOOL, IS_EXP = "EventQueryIsGameDataBool", "EventQueryIsGameDataBoolExp"
PROGRESS, ROLLBACK = "EventExecuteProgressChallengeStep", "EventExecuteRollbackChallengeStep"
STEP_KEY = {PROGRESS: "StepName", ROLLBACK: "ChallengeStep"}
PLAYED = "HavePlayedEvent."

# (flow, event, quest, step): this scene's quest step is skipped when the quest is already past that one.
FORWARD_ONLY = [
    # Leaving the Deku Tree starts the castle quest. With the forest open you can be at the castle already: you'd wake
    # Talon, then Zelda would never show up, because she waits for the step after that.
    ("Dm_SY_BancChange_EscapeDungeon", "Event4", "Goto_HyruleCastle", "Step01"),
    # Zelda's Light Arrows scene needs the sages' quest to stay on its last step. Doing the Forest Temple late, or
    # hearing the Prelude late, set it back.
    ("Dm_SY_BancChange_EscapeDungeon", "Event208", "AllSage", "Step01_01"),
    ("AllSage", "Event34", "AllSage", "Step01_01"),
    # Darunia's dance and Impa's farewell would reopen a Dodongo's Cavern quest that's further along.
    ("Dm_Goron_0030", "Event121", "Get_StoneOfFire", "DodongoCavernOpne"),
    ("DoorOfTime", "Event62", "Get_StoneOfFire", "KakarikoVillageNpc"),
    # Malon's gift, when you take it after Talon woke up.
    ("Goto_HyruleCastle", "Event46", "Goto_HyruleCastle", "Step03"),
    # The rest of the castle visit: the market, Malon and waking Talon. Played late, each would set the castle quest
    # back to a step whose scene already played, and Zelda waits further on. (A finished quest can't be moved at all,
    # so this only matters before you meet her.)
    ("Goto_HyruleCastle", "Event14", "Goto_HyruleCastle", "Step02"),
    ("Goto_HyruleCastle", "Event51", "Goto_HyruleCastle", "Step02_01"),
    ("Goto_HyruleCastle", "Event88", "Goto_HyruleCastle", "Step03_02"),
    ("Dm_HrlCastle_0020", "Event121", "Goto_HyruleCastle", "Step04"),
]

HAS_BOMB_BAG = "Rando_HasBombBag_Exp"
# (flow, event): the flag this check asks about instead.
ASKS = {
    # Darunia dances once, and it's the dance that gives his gift.
    ("Get_StoneOfFire", "Event39"): (IS_BOOL, PLAYED + "Dm_Goron_0030"),
    # The windmill man teaches his song once, also when you already know it.
    ("Npc_Hylia_009_Adult", "Event17"): (IS_BOOL, PLAYED + "Dm_MelodyGet_Storm"),
    ("Npc_Hylia_009_Adult", "Event69"): (IS_BOOL, PLAYED + "Dm_MelodyGet_Storm"),
    # The rolling Goron is fine with any bomb bag.
    ("Npc_Goron_006_Child", "Event12"): (IS_EXP, HAS_BOMB_BAG),
    ("Npc_Goron_006_Child", "Event21"): (IS_EXP, HAS_BOMB_BAG),
}

# The two Kokiri with a chore in their yard stop offering it after the Deku Tree or the castle. They keep offering it
# until they've paid.
CHORES = {
    "Npc_Kokiri_005_Child": ("HaveTalked_Special.Npc_Kokiri_005_Child_Talk_Event35", ("Event10", "Event11")),
    "Npc_Kokiri_008_Child": ("KokiriForest_Npc_Kokiri_008_Child_AlreadyPaid", ("Event8", "Event15")),
}

# Mido and the guard at the bridge each stand in front of an invisible wall that only goes away when you talk to them, and
# both leave for good once you've met Zelda. When that came first, or Skip Zelda did it for you, the wall stayed with
# nobody there to ask. (our formula, what it waits for next to meeting Zelda)
GUARDS = {
    # He goes home once the Deku Tree's story is over, as if you had met Zelda after it.
    "Npc_Kokiri_Mido_Child": ("Rando_Mido_GoesHome_Exp", [[PUSH, "Get_StoneOfForest_Complete_Mido_TalkEnd"], [AND]]),
    "Npc_Kokiri_007_Child": ("Rando_BridgeGuard_Leaves_Exp",
                             [[PUSH, "KokiriForest_Npc_Kokiri_007_Child_Blocker_00"], [NOT], [AND]]),
}
MET_ZELDA = "Goto_HyruleCastle_IsCompleted_Exp"

DOOR_FLOW = "DoorOfTime"
STONES = "DoorOfTime_CheckStoneNum"
FAREWELL = "Event62"
QUEST_STARTED = "DoorOfTime_IsAfter_Ready_Exp"
GOT_OCARINA = "DoorOfTime_IsAfter_Step04_Exp"

MALON_GAVE = "HaveTalked_Special.Goto_HyruleCastle_Goto_HyruleCastle_AfterMalonAppear_Event38"
MALON_BACK = "IsMalonAppear_HyruleCastleSecondTime"
MALON_WAITS = ("Goto_HyruleCastle_IsAfter_Step02_01_Exp", "Goto_HyruleCastle_IsAfter_Step03_02_Exp")
MALON_PACK = "Npc_Hylia_Malon_Child"
MALON_SONG = f"GameParameter/ReplaceEventParam/{MALON_PACK}.game__ocarina__ReplaceEventParam.bgyml"
MALON_BUSY = "Rando_Malon_WontTeach_Exp"

CRATER_LOGIC = "Logic/DeathMountainCrater_Adult_Prefab_e63c.logic.module.ainb"
SWORD_LOGIC = "Logic/Market_Child_Prefab_e700.logic.module.ainb"
PEDESTAL_LOGIC = "Logic/Market_Adult_Prefab_89da.logic.module.ainb"
PEDESTAL_WAITS, PEDESTAL_READY = "SageOfForest_IsCompleted_Exp", "Rando_Pedestal_Ready_Exp"
RETURN_FLOW, ERA_SWAP = "Market_Adult_Field_AdultToChild", "ReplaceEquipmentForEraChange"
HELD, MASTER_SWORD, KOKIRI_SWORD = "PlayerStatus.EquipWeapon", "Weapon_Sword_Master", "Weapon_Sword_Kokiri"
ADULT_TEMPLE = "Banc/Market/Market_Adult_Static.bcett.byml.zs"
# Sheik in the Temple of Time, and the two places she walks to, all on the line through the middle of the pedestal.
SHEIK_SPOTS = (2669233513522124871, 3082534610608980032, 9054844105649494018)
SHEIK_STEP = -3.0
MASK_SELLER = "Npc_Hylia_023_Shop_Child"
MASK_SHOP = "Banc/Market/Market_Child_Static.bcett.byml.zs"
MASK_QUEST, MASK_QUEST_DONE, MASK_TALK = "SubEvent_MaskSalesman", "Event46", "Talk"
OWL = "Npc_Kaepora_DeathMountainTrail"
OWL_PERCH = "Banc/DeathMountainTrail/DeathMountainTrail_Child_Static.bcett.byml.zs"
OWL_ASKS, OWL_WANTED = "Event4", "IsGet.Item_DinFire"
RUNNER_LOGIC = "Logic/HyruleField_Child_Prefab_592d.logic.module.ainb"
STEP_CHECK = "HoldChallengeCurrentStepCheckOrder"

CAVERN_BOULDER = "Obj_DeathMtTrail_BrokenRock_A_01"
CRACKED_ROCK = "Obj_BrokenRock_A_01"
BREAKABLE_PARTS = ("LifeRef", "GameParameterTableRef")
BREAKABLE_FILES = ("Component/LifeParam/", "Life/", "GameParameter/")
BOULDER_HEAP = 32 * 1024  # more than an ordinary cracked rock has over this one, for the life it never had

SHOP_FLOW, BOMBS_WAIT = "DisplayShop", "Get_StoneOfFire_IsCompleted_Exp"
BOMB_CHECKS = ("Event327", "Event372")  # whether you can pick bombs, and what the shopkeeper says when you can't
KEEPER, KEEPER_CHECK = "Npc_Kokiri_001_Shop_Child", "Event45"
IS_WORN, DEKU_SHIELD = "EventQueryPlayerIsEquipWeapon", "Weapon_Shield_Deku"

FIELD_SKY = "WorldMgr/WorldParam/HyruleField_Child.game__wm__WorldParam.bgyml"
FIELD_SKY_FLAG = "HyruleField_ChangeENV"


def h(name):
    return mmh3.hash(name, signed=False)


def step_enum(quest):
    return h(f"Step_{quest}")


def after(quest, step):
    """The name and formula of our flag that says a quest is past this step."""
    return f"Rando_{quest}_After_{step}_Exp", [[ENUM_AFTER, step_enum(quest)], [VALUE, h(step)]]


class _Flows:
    def __init__(self, game, builder):
        self.game, self.builder, self.open = game, builder, {}

    def __getitem__(self, name):
        if name not in self.open:
            f = evfl.EventFlow()
            f.read(self.builder.current(f"Event/EventFlow/{name}.bfevfl.zs"))
            self.open[name] = f
        return self.open[name].flowchart

    def event(self, name, event):
        return next(ev for ev in self[name].events if ev.name == event)

    def save(self):
        for name, f in self.open.items():
            out = io.BytesIO()
            f.write(out)
            self.builder.put(f"Event/EventFlow/{name}.bfevfl.zs", out.getvalue())


def _switch(game, fc, flag, yes, no):
    """A check of one of the story's formulas. A way out that leads nowhere is left out, as the game's own checks do."""
    data = keys._data_actor(game, fc)
    ev = keys._if_false(data, keys._find_query(data, IS_EXP), flag, yes, no)
    ev.data.params.data.pop("Index")
    if yes is None:
        del ev.data.cases[0]
    return ev


def _skip_if(flows, flow, event, flag, wanted=True):
    """Puts a check in front of an event: it's skipped while the flag has this value."""
    fc, ev = flows[flow], flows.event(flow, event)
    nxt = ev.data.nxt.v
    moved = keys._copy_event(ev)
    moved.name = f"{event}_RandoStep"
    fc.events.append(moved)
    ev.data = _switch(flows.game, fc, flag, *((nxt, moved) if wanted else (moved, nxt))).data


def _forward_only(flows, exps):
    for flow, event, quest, step in FORWARD_ONLY:
        d = flows.event(flow, event).data
        if not (isinstance(d, ActionEvent) and d.actor_action.v.v in STEP_KEY
                and str(d.params.data["ChallengeName"]) == quest):
            raise LookupError(f"{flow} {event} isn't a step of {quest}")
        name, exps[name] = after(quest, step)
        _skip_if(flows, flow, event, name)


def _ask(flows, flow, event, query, flag):
    d = flows.event(flow, event).data
    if not (isinstance(d, SwitchEvent) and d.actor_query.v.v in (IS_BOOL, IS_EXP)):
        raise LookupError(f"{flow} {event} doesn't check a flag")
    old = d.actor_query.v.v
    d.actor_query = make_rindex(keys._find_query(d.actor.v, query))
    d.params.data["GameDataName"] = flag
    if query == IS_BOOL and old != IS_BOOL:
        d.params.data["Index"] = -1
    elif query != IS_BOOL:
        d.params.data.pop("Index", None)


def _goron_any_bag(flows):
    """He looks in your pouch for the small and the middle bag, so with the biggest one he had nothing for you."""
    small = flows.event("Npc_Goron_006_Child", "Event13").data
    if str(small.params.data["Actor"]) != "Item_BombBag_Small":
        raise LookupError("the rolling Goron looks for another bag now")
    small.cases[1] = make_index(flows.event("Npc_Goron_006_Child", "Event21"))


def _chores(flows, exps):
    for flow, (paid, events) in CHORES.items():
        for event in events:
            d = flows.event(flow, event).data
            story = str(d.params.data["GameDataName"])
            name = f"Rando_{flow}_{event}_Exp"
            exps[name] = [[PUSH_EXP, h(story)], [PUSH, h(paid)], [AND]]
            _ask(flows, flow, event, IS_EXP, name)


def guard_schedule(who):
    return f"Component/AIScheduleParam/{who}.game__component__AIScheduleParam.bgyml"


def _guards_stay(builder, exps):
    for who, (name, also) in GUARDS.items():
        plans = [p for p in builder.placement(guard_schedule(who))["ConditionalSchedule"] if p["ConditionFlag"] == MET_ZELDA]
        if len(plans) != 1:
            raise LookupError(f"{who} doesn't leave after meeting Zelda")
        plans[0]["ConditionFlag"] = name
        exps[name] = [[PUSH_EXP, h(MET_ZELDA)]] + [[op, *map(h, flag)] for op, *flag in also]


def _stones_after_zelda(flows):
    """Collecting the stones before meeting Zelda closed the drawbridge for good, and Zelda's escape never came.

    The stones are only counted once her quest has begun, and once more when Impa sees you off."""
    fc = flows[DOOR_FLOW]
    entry = next(e for e in fc.entry_points if e.name == STONES)
    count = entry.main_event.v
    started = _switch(flows.game, fc, QUEST_STARTED, count, None)
    started.name = "Rando_CheckStones_AfterZelda"
    fc.events.append(started)
    entry.main_event = make_index(started)
    last = flows.event(DOOR_FLOW, FAREWELL)
    if last.data.nxt.v is not None:
        raise LookupError("Impa's farewell doesn't end there anymore")
    last.data.nxt = make_index(count)


def _open_door(flows, builder):
    """With the Door of Time open from the start, the Master Sword asks for the end of Zelda's quest, which meeting Zelda
    set back, and pulling it ended that quest, so the moat and Zelda were gone.

    Now the sword is ready whenever you are, and only ends a quest that has had its last scene."""
    _skip_if(flows, DOOR_FLOW, "Event93", GOT_OCARINA, wanted=False)
    # You come out of the moat with the door already open, so there's no song left to play at it.
    got_song = flows.event(DOOR_FLOW, "Event14").data
    if str(got_song.params.data["StepName"]) != "Step05":
        raise LookupError("the moat scene sets another step now")
    got_song.params.data["StepName"] = "Step06"
    a = AINB.from_binary(bytes(builder.current(SWORD_LOGIC)))
    wanted = {"ChallengeName": "Work/Challenge/AllSage.game__challenge__Challenge.gyml", "ChallengeStepName": "Ready"}
    node = next(n for n in a.nodes if any(p.default_value == "Step06" for p in n.params.string_inputs))
    for p in node.params.string_inputs:
        p.default_value = wanted[p.name]
    builder.put(SWORD_LOGIC, bytes(a.to_binary()))


def _bolero(builder):
    """Sheik's scene in the Crater only came at one step of the Fire Temple's quest, so going in first lost his gift. He
    waits for you until you've had it."""
    a = AINB.from_binary(bytes(builder.current(CRATER_LOGIC)))
    step = next(i for i, n in enumerate(a.nodes) if n.name == "HoldChallengeCurrentStepCheckOrder")
    for node in a.nodes:
        for p in node.params.bool_inputs:
            if isinstance(p.source, list) and any(s.src_node_index == step for s in p.source):
                first = next(s for s in p.source if s.src_node_index != step)
                for s in p.source:
                    s.src_node_index, s.src_output_index = first.src_node_index, first.src_output_index
                builder.put(CRATER_LOGIC, bytes(a.to_binary()))
                return
    raise LookupError("Sheik's scene in the Crater isn't there")


def _pedestal_stays(builder, exps):
    """The sword that takes adult Link back to his childhood is only there once the Forest Temple is done. Logic counts on
    both ages from the start, so without it a seed could need something from his childhood to get through that temple.

    Sheik waits right where you'd stand to use it, so she moves over."""
    exps[PEDESTAL_READY] = [[PUSH, h(skips.SKIP_FLAG)]]
    a = AINB.from_binary(bytes(builder.current(PEDESTAL_LOGIC)))
    waits = [p for n in a.nodes for p in n.params.string_inputs if p.default_value == PEDESTAL_WAITS]
    if len(waits) != 1:
        raise LookupError("the pedestal doesn't wait for the Forest Temple")
    waits[0].default_value = PEDESTAL_READY
    builder.put(PEDESTAL_LOGIC, bytes(a.to_binary()))
    spots = [actor for actor in builder.placement(ADULT_TEMPLE)["Actors"] if int(actor.get("Hash", 0)) in SHEIK_SPOTS]
    if len(spots) != len(SHEIK_SPOTS):
        raise LookupError("Sheik isn't in the Temple of Time")
    for actor in spots:
        x, y, z = actor["Translate"]
        actor["Translate"] = [x, y, type(z)(z + SHEIK_STEP)]


def _owl_flies(flows, builder):
    """The owl on top of Death Mountain is the only way onto the roof of Impa's house, and from there into the yard
    behind it, where a spot is. He only offered child Link the ride once he had Din's Fire, and he was gone for good after
    a scene in the Temple of Time. Now he's always up there and always offers it. (Eloctinar, December 17, 2026)"""
    asks = flows.event(OWL, OWL_ASKS).data
    if not (isinstance(asks, SwitchEvent) and str(asks.params.data.get("GameDataName")) == OWL_WANTED):
        raise LookupError("the owl on Death Mountain doesn't ask for Din's Fire anymore")
    asks.cases[1] = make_index(asks.cases[0].v)
    owls = [actor for actor in builder.placement(OWL_PERCH)["Actors"] if actor.get("Gyaml") == OWL]
    if len(owls) != 1:
        raise LookupError("the owl isn't on top of Death Mountain")
    owls[0].pop("Presence", None)


def _childs_own_sword(flows):
    """Going back to his childhood puts the Kokiri Sword in Link's hand even if he never found it, or leaves him with the
    Master Sword. Now he holds the Kokiri Sword if he has it, and nothing otherwise."""
    fc = flows[RETURN_FLOW]
    swap = next(ev for ev in fc.events if getattr(ev.data, "entry_point_name", None) == ERA_SWAP)
    after_swap = swap.data.nxt.v
    data = keys._data_actor(flows.game, fc)
    hold = keys._find_action(data, "EventTriggerSetGameDataString64")
    own, nothing = (keys._action(data, hold, keys._game_data(HELD, sword), after_swap) for sword in (KOKIRI_SWORD, ""))
    master = keys._if_false(data, keys._find_query(data, "EventQueryIsGameDataString64"), HELD, own, after_swap)
    master.data.params.data["Value"] = MASTER_SWORD
    has = progressive._has(fc, flows.game, KOKIRI_SWORD, master, nothing)
    for n, ev in enumerate((has, master, own, nothing)):
        ev.name = f"Rando_ChildsSword_{n}"
        fc.events.append(ev)
    swap.data.nxt = make_index(has)


def _malon_teaches(game, builder, exps):
    """Winning Epona as an adult first closed Malon's song as a child, with whatever she holds."""
    exps[MALON_BUSY] = [
        [PUSH_EXP, h("Get_Epona_IsAfter_ReadyForGetEponaSong_Exp")],
        [PUSH, h("IsNpc_Hylia_Malon_Child_Talk_00_Played")], [AND],
        [PUSH, h(PLAYED + "Dm_MelodyGet_Epona")], [NOT], [AND], [NOT],
        [PUSH, h("Forbid_MelodyGet_Epona")], [AND]]
    source = pickups._pack_sarc(game, builder, MALON_PACK)
    writer = sarc.SarcWriter.from_sarc(source)
    param, version, endian = pickups._load(source.get_file(MALON_SONG).data)
    param["InvalidGameData"] = MALON_BUSY
    param["InvalidGameDataHash"] = type(param["InvalidGameDataHash"])(h(MALON_BUSY))
    writer.files[MALON_SONG] = byml.dumps(param, version, endian)
    _, packed = writer.write()
    builder.put(pickups._pack_path(MALON_PACK), bytes(packed))


def _malon_waits(game, builder, gamedata, exps):
    """With story gifts shuffled you can wake Talon without Malon's egg. She stays at the castle until she's given you
    hers, and only then goes home."""
    for entry in gamedata:
        if int(entry["Hash"]) in {h(name) for name in MALON_WAITS}:
            entry["Values"] = list(entry["Values"]) + [[byml.U64(PUSH), byml.U64(h(MALON_GAVE))], [byml.U64(AND)]]
    name = "Rando_Malon_BackAtCastle_Exp"
    exps[name] = [[PUSH, h(MALON_BACK)], [PUSH, h(MALON_GAVE)], [AND]]
    for path in game.glob("Banc/HyruleCastle/*.bcett.byml.zs"):
        for actor in builder.placement(path).get("Actors", []):
            presence = actor.get("Presence")
            if presence and presence.get("FlagName") == MALON_BACK:
                presence["FlagName"] = name


def _all_masks(game, builder, gamedata):
    """The shop and its shelves are open from the start, and each mask is there unless you have it or it's lent out."""
    always = [byml.U64(PUSH), byml.U64(h(skips.SKIP_FLAG))]
    shelf = {h("HappyMaskShop_AppearMask_Keaton")} | {
        h(f"HappyMaskShop_HasMask_{m}") for m in ("Keaton", "Skull", "Spooky", "Bunny", "Truth", "Goron", "Zora", "Gerudo")}
    found = 0
    for entry in gamedata:
        if int(entry["Hash"]) in shelf:
            # The formula starts with the part of the story it waits for.
            entry["Values"] = [list(always)] + list(entry["Values"])[1:]
            found += 1
    if found != len(shelf):
        raise LookupError("the mask shop's formulas aren't all there")
    for actor in builder.placement(MASK_SHOP)["Actors"]:
        if actor.get("Gyaml") == MASK_SELLER:
            actor["Presence"] = {"FlagName": skips.SKIP_FLAG, "IsCheckLazy": False, "IsNegation": False}


def _masks_done(flows):
    """The seller only lets you swap masks once his own quest is done. Until then he wants each mask sold and paid for
    before he lends the next, so with every shelf open he still wouldn't swap. Talking to him ends his quest first, with
    his own last step, which leaves a finished quest alone. (BZ, December 19, 2026)"""
    fc = flows[MASK_SELLER]
    done = flows.event(MASK_SELLER, MASK_QUEST_DONE).data
    if not (isinstance(done, ActionEvent) and done.actor_action.v.v == PROGRESS
            and str(done.params.data["ChallengeName"]) == MASK_QUEST and str(done.params.data["StepName"]) == "Complete"
            and done.params.data["IsIgnoreCompletedChallenge"]):
        raise LookupError("the mask seller's quest doesn't end there anymore")
    entry = next(e for e in fc.entry_points if e.name == MASK_TALK)
    finish = keys._copy_event(flows.event(MASK_SELLER, MASK_QUEST_DONE))
    finish.name = "Rando_MaskQuestDone"
    finish.data.params.data["IsIgnoreChallengeProgressUI"] = True
    finish.data.nxt = make_index(entry.main_event.v)
    fc.events.append(finish)
    entry.main_event = make_index(finish)


def _bombs_with_bag(flows):
    """Shops sell bombs once you have a bomb bag. The shelf already waited for the bag (pickups.shop_bombs_need_bag), but
    picking the bombs still asked for the Goron's Ruby, so every shop kept them until then. (BZ, December 27, 2026)"""
    for event in BOMB_CHECKS:
        if str(flows.event(SHOP_FLOW, event).data.params.data.get("GameDataName")) != BOMBS_WAIT:
            raise LookupError(f"{SHOP_FLOW} {event} doesn't ask for the Goron's Ruby anymore")
        _ask(flows, SHOP_FLOW, event, IS_EXP, HAS_BOMB_BAG)


def _keeper_sells(flows):
    """Between meeting the Deku Tree and finishing his story, the Kokiri shopkeeper replaces a lost Deku Shield, and ends
    the talk there. He takes any other shield on your back, or none, for a lost one. With the forest open that time can
    last most of a seed, so his shop stayed shut and the shields kept coming. Now he looks in your pouch: he sells if you
    have a Deku Shield, and still gives you one if you don't. (BZ, December 27, 2026)"""
    check = flows.event(KEEPER, KEEPER_CHECK)
    d = check.data
    if not (isinstance(d, SwitchEvent) and d.actor_query.v.v == IS_WORN
            and str(d.params.data["ArmorName"]) == DEKU_SHIELD and set(d.cases) == {0, 1}):
        raise LookupError("the Kokiri shopkeeper doesn't look at your shield anymore")
    check.data = progressive._has(flows[KEEPER], flows.game, DEKU_SHIELD, d.cases[0].v, d.cases[1].v).data


def _field_sky(builder):
    """While one flag is on, child Hyrule Field uses its first-morning sky, whose sun is held low whatever the clock says.
    Saria's goodbye turns it on and the owl's first scene in the field turns it off. Skip Child Zelda takes that scene
    away, so after her goodbye it looked like the same morning for good: Sun's Song and sleeping flashed to night and
    back. The field always uses its usual sky now, which also frees a save that's already stuck. (BZ, December 19,
    2026)"""
    param = builder.placement(FIELD_SKY)
    if [c.get("GameDataCondition") for c in param.get("ConditionEnvTimePalette") or []] != [FIELD_SKY_FLAG]:
        raise LookupError("Hyrule Field's sky doesn't wait on that flag anymore")
    param["ConditionEnvTimePalette"] = []  # as GrumblingGanonCastle's has it


def _runner_stays(builder):
    """The running man is in Hyrule Field whenever you're a child. The game only has him there between the third
    Spiritual Stone and the Ocarina of Time, and a seed can go past that without ever stopping in it, so nobody was
    there to buy the Bunny Hood. (carlos, December 26, 2026)

    His logic asks for a step that is at or after "Step03", and not after "Step04". It now asks for one that is before
    "Step04" or after "Step03", which every step is."""
    a = AINB.from_binary(bytes(builder.current(RUNNER_LOGIC)))
    steps = {p.default_value: n for n in a.nodes if n.name == STEP_CHECK
             for p in n.params.string_inputs if p.name == "ChallengeStepName"}
    either = [n for n in a.nodes if n.name == "OperateORFixInputTrue"]
    both = [n for n in a.nodes if n.name == "OperateAND"]
    if set(steps) != {"Step03", "Step04"} or len(either) != 1 or len(both) != 1:
        raise LookupError("the running man's logic isn't as expected")

    def sources(node):
        found = next(p for p in node.params.bool_inputs if p.name == "BoolMulti").source
        if len(found) != 2:
            raise LookupError("the running man's logic isn't as expected")
        return found
    for source, (step, answer) in zip(sources(either[0]), (("Step04", "IsBefore"), ("Step03", "IsAfter"))):
        outputs = steps[step].params.bool_outputs
        source.src_node_index = steps[step].index
        source.src_output_index = next(i for i, p in enumerate(outputs) if p.name == answer)
        outputs[source.src_output_index].is_output = True
    first, second = sources(both[0])
    if first.src_node_index != either[0].index:
        first, second = second, first
    second.src_node_index, second.src_output_index = first.src_node_index, first.src_output_index
    builder.put(RUNNER_LOGIC, bytes(a.to_binary()))


def _bombs_open_cavern(game, builder):
    """Bombs break the boulder in front of Dodongo's Cavern, like any cracked rock.

    The game gives this one no life, so nothing hurts it: only the bomb flower on the ledge above opens the way, in a
    scene of its own, and that takes the Goron's Bracelet. The logic counts on your bombs too, as in the first game. The
    rock's death already moves the story on, whatever broke it, and the scene doesn't play after that. (carlos,
    December 26, 2026)"""
    rock = pickups._pack_files(game, builder, CRACKED_ROCK)
    rock_actor = byml.loads(rock[f"Actor/{CRACKED_ROCK}.engine__actor__ActorParam.bgyml"])[0]
    source = pickups._pack_sarc(game, builder, CAVERN_BOULDER)
    files = {f.name: bytes(f.data) for f in source.get_files()}
    path = f"Actor/{CAVERN_BOULDER}.engine__actor__ActorParam.bgyml"
    actor, version, endian = pickups._load(files[path])
    writer = sarc.SarcWriter.from_sarc(source)
    for key in BREAKABLE_PARTS:
        part = pickups._inherited(rock, game, rock_actor, key, "Components")
        if key in actor["Components"] or not part:
            raise LookupError(f"the boulder at Dodongo's Cavern isn't as expected: {key}")
        actor["Components"][key] = part
    for name, data in rock.items():
        if name.startswith(BREAKABLE_FILES):
            writer.files.setdefault(name, data)
    writer.files[path] = byml.dumps(actor, version, endian)
    pickups._size_like(game, builder, path, writer.files[path], path, files)
    _, packed = writer.write()
    builder.put(pickups._pack_path(CAVERN_BOULDER), bytes(packed))
    rows = {(key, r["__RowId"]): r for key in ("ActorInfo", "GameActorInfo")
            for r in builder.placement(pickups.TABLES[key]) if r["__RowId"] in (CAVERN_BOULDER, CRACKED_ROCK)}
    info = rows["ActorInfo", CAVERN_BOULDER]
    info["InstanceHeapSize"] = type(info["InstanceHeapSize"])(info["InstanceHeapSize"] + BOULDER_HEAP)
    rows["GameActorInfo", CAVERN_BOULDER]["MaxLife"] = rows["GameActorInfo", CRACKED_ROCK]["MaxLife"]


def build(game, builder, settings):
    """Makes all of the changes in the mod. Their formulas go in with the save's other flags at the end."""
    import randomizer
    exps = {}
    tiers = progressive.CHAINS["Bombs"]
    exps[HAS_BOMB_BAG] = [op for n, tier in enumerate(tiers)
                          for op in ([[PUSH, h(f"IsGet.{tier}")]] + ([[OR]] if n else []))]
    flows = _Flows(game, builder)
    _stones_after_zelda(flows)  # before _forward_only, which puts a check in front of the same farewell
    _forward_only(flows, exps)
    for (flow, event), (query, flag) in ASKS.items():
        _ask(flows, flow, event, query, flag)
    _goron_any_bag(flows)
    _chores(flows, exps)
    _childs_own_sword(flows)
    _owl_flies(flows, builder)
    _keeper_sells(flows)
    if settings.shop_bombs_with_bag:
        _bombs_with_bag(flows)
    if settings.door_of_time == "open":
        _open_door(flows, builder)
    if settings.mask_quest:
        _masks_done(flows)
    flows.save()
    _field_sky(builder)
    _bombs_open_cavern(game, builder)
    _runner_stays(builder)
    _guards_stay(builder, exps)
    _bolero(builder)
    _pedestal_stays(builder, exps)
    _malon_teaches(game, builder, exps)
    gamedata = builder.placement(randomizer.GAMEDATA)["Data"]["BoolExp"]
    if settings.shuffle_story_gifts and not settings.met_zelda:
        _malon_waits(game, builder, gamedata, exps)
    if settings.mask_quest:
        _all_masks(game, builder, gamedata)
    randomizer.add_bool_exps(builder, exps)
