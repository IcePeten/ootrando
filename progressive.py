import copy
import itertools
import re

from evfl.common import StringHolder
from evfl.container import Container
from evfl.event import ActionEvent, Event, SwitchEvent
from evfl.util import make_index, make_rindex

PREFIX = "Rando_Prog_"
CHAINS = {
    "Strength": ["Item_Gauntlet_Goron", "Item_Gauntlet_Silver", "Item_Gauntlet_Gold"],
    "Scale": ["Item_Scale_Silver", "Item_Scale_Gold"],
    "Bombs": ["Item_BombBag_Small", "Item_BombBag_Medium", "Item_BombBag_Large"],
    "Bow": ["Item_Range_Bow", "Item_Quiver_Medium", "Item_Quiver_Large"],
    "Slingshot": ["Item_Range_SlingShot", "Item_BulletBag_Medium", "Item_BulletBag_Large"],
    "Wallet": ["Item_Wallet_Medium", "Item_Wallet_Large"],
    "Ocarina": ["Item_Ocarina_Fairy", "Item_Ocarina_Time"],
    # Only in seeds where the Hookshot is in the item pool (randomizer.generate leaves it out otherwise).
    "Hookshot": ["Item_Hookshot", "Item_Longshot"],
}
NAMES = {
    "Strength": "Progressive Strength", "Scale": "Progressive Scale",
    "Bombs": "Progressive Bomb Bag", "Bow": "Progressive Bow", "Slingshot": "Progressive Slingshot",
    "Wallet": "Progressive Wallet", "Ocarina": "Progressive Ocarina", "Hookshot": "Progressive Hookshot",
}
LOGIC_TIERS = {
    "Strength": ["GoronBracelet", "SilverGauntlets", "GoldGauntlets"],
    "Scale": ["SilverScale", "GoldScale"],
    "Bombs": ["BombBag"],
    "Bow": ["Bow"],
    "Slingshot": ["Slingshot"],
    "Wallet": [],
    "Ocarina": ["FairyOcarina", "OcarinaOfTime"],
    "Hookshot": ["HookshotItem", "Longshot"],
}
DROPS = {"Bombs": "Item_BombBundle_Small"}
CHAIN_OF = {item: chain for chain, items in CHAINS.items() for item in items}
ITEM = re.compile(rf"^{PREFIX}([A-Za-z]+)_(\d+)$")
EVENT = re.compile(rf"^{PREFIX}([A-Za-z]+)(?:_Mark(\d+))?$")
NPC_EXCLUDED = {"FishingChild", "FishingAdult", "DampeDigging", "SariaOcarina"}
POUCH_ACTOR = "PouchSystemActor"
POUCH_QUERY = "EventQueryIsExistInPouch"
TEMPLATE_FLOW = "Event/EventFlow/Goto_HyruleCastle.bfevfl.zs"
GAMEDATA_ACTOR = "GameDataActor"
GAMEDATA_QUERY = "EventQueryIsGameDataBool"
GAMEDATA_FLOW = "Event/EventFlow/Npc_Goron_006_Child.bfevfl.zs"
CHECKS = {
    "Item_BombBag_Small": ("flag", "IsGet.Item_BombBag_Small"),
    "Item_Range_Bow": ("pouch", "Weapon_Range_Bow"),
    "Item_Range_SlingShot": ("pouch", "Weapon_Range_SlingShot"),
}
BAGS = {"Item_Range_SlingShot": "Item_BulletBag_Small", "Item_Range_Bow": "Item_Quiver_Small"}


def item(chain, n):
    return f"{PREFIX}{chain}_{n}"


def parse(name):
    m = ITEM.match(name or "")
    return (m.group(1), int(m.group(2))) if m else None


def is_prog(name):
    return parse(name) is not None


def chain_of(name):
    found = parse(name)
    return found[0] if found else None


def name(item_name):
    return NAMES[chain_of(item_name)]


def token(item_name):
    chain, n = parse(item_name)
    return f"Prog{chain}{n}"


def drop(chain):
    return DROPS.get(chain, CHAINS[chain][0])


def chest_event(chain, marked=None):
    return f"{PREFIX}{chain}" + (f"_Mark{marked}" if marked is not None else "")


def parse_event(event):
    m = EVENT.match(event or "")
    return (m.group(1), m.group(2)) if m else None


def can_hold_npc(npc):
    return npc["id"] not in NPC_EXCLUDED and npc["accepts"] in ("chest", "pouch")


class Numberer:
    def __init__(self):
        self.counts = {}

    def take(self, chain):
        self.counts[chain] = self.counts.get(chain, 0) + 1
        return item(chain, self.counts[chain])


def logic_events(counts):
    out = {}
    for chain, total in counts.items():
        tokens = [f"Prog{chain}{n}" for n in range(1, total + 1)]
        for k, tier in enumerate(LOGIC_TIERS[chain], start=1):
            if k > total:
                break
            groups = [" & ".join(c) for c in itertools.combinations(tokens, k)]
            out[tier] = " | ".join(f"({g})" for g in groups)
    return out


def _find(holders, name):
    for holder in holders:
        if holder.v == name:
            return holder
    holder = StringHolder(name)
    holders.append(holder)
    return holder


def _actor(fc, game, name, query, template):
    actor = next((a for a in fc.actors if str(a.identifier) == name), None)
    if actor is None:
        import evfl
        src = evfl.EventFlow()
        src.read(game.read(template))
        actor = copy.deepcopy(next(a for a in src.flowchart.actors if str(a.identifier) == name))
        actor.actions, actor.queries = [], []
        fc.actors.append(actor)
    return actor, _find(actor.queries, query)


def pouch_actor(fc, game=None):
    return _actor(fc, game, POUCH_ACTOR, POUCH_QUERY, TEMPLATE_FLOW)


def _has(fc, game, tier, yes, no):
    kind, target = CHECKS.get(tier, ("pouch", tier))
    params = Container()
    if kind == "flag":
        actor, query = _actor(fc, game, GAMEDATA_ACTOR, GAMEDATA_QUERY, GAMEDATA_FLOW)
        params.data.update({"GameDataName": target, "Index": -1})
    else:
        actor, query = pouch_actor(fc, game)
        params.data.update({"Actor": target, "Num": 1})
    ev = Event()
    ev.data = SwitchEvent()
    ev.data.actor = make_rindex(actor)
    ev.data.actor_query = make_rindex(query)
    ev.data.params = params
    ev.data.cases = {0: make_index(yes), 1: make_index(no)}
    return ev


def _do(actor, action, values, nxt):
    params = Container()
    params.data.update(values)
    ev = Event()
    ev.data = ActionEvent()
    ev.data.actor = make_rindex(actor)
    ev.data.actor_action = make_rindex(action)
    ev.data.params = params
    ev.data.nxt = make_index(nxt)
    return ev


def bag_events(fc, game, tier, nxt):
    bag = BAGS.get(tier)
    if not bag:
        return []
    pouch, _ = pouch_actor(fc, game)
    data, _ = _actor(fc, game, GAMEDATA_ACTOR, GAMEDATA_QUERY, GAMEDATA_FLOW)
    flag = _do(data, _find(data.actions, "EventTriggerSetGameDataBool"),
               {"GameDataName": f"IsGet.{bag}", "Value": True, "Index": -1}, nxt)
    grant = _do(pouch, _find(pouch.actions, "EventTriggerAddOrRemovePouchContent"),
                {"Actor": bag, "Num": 1, "IsEquipDIrect": False, "IsSetMessageTargetActorName": False,
                 "IsGetEvent": False}, flag)
    return [grant, flag]


def switch_chain(fc, game, chain, gives):
    """Switch events that pick gives[i] for the next tier the player lacks; the first one is the entry."""
    tiers = CHAINS[chain]
    events = []
    no = gives[0]
    for k, tier in enumerate(tiers):
        yes = gives[min(k + 1, len(tiers) - 1)]
        ev = _has(fc, game, tier, yes, no)
        events.append(ev)
        no = ev
    events.reverse()
    return events


def _set(params, key, value):
    current = params.data[key]
    if hasattr(current, "v"):
        current.v = value
    else:
        params.data[key] = value


def rewrite_npc(fc, npc, chain, game=None):
    events = {ev.name: ev for ev in fc.events}
    for event_name, fields in npc["events"].items():
        ev = events[event_name]
        original = ev.data
        gives, bags = [], []
        for tier in CHAINS[chain]:
            give = Event()
            give.name = f"{event_name}_Rando_{tier}"
            give.data = copy.copy(original)
            give.data.params = copy.deepcopy(original.params)
            if hasattr(original, "nxt"):
                extra = bag_events(fc, game, tier, original.nxt.v)
                for n, bag in enumerate(extra):
                    bag.name = f"{event_name}_Rando_{tier}_Bag{n}"
                bags += extra
                give.data.nxt = make_index(extra[0] if extra else original.nxt.v)
            for key in fields:
                _set(give.data.params, key, tier)
            gives.append(give)
        switches = switch_chain(fc, game, chain, gives)
        for n, sw in enumerate(switches[1:], start=1):
            sw.name = f"{event_name}_Rando_Has{n}"
        ev.data = switches[0].data
        fc.events += switches[1:] + gives + bags
