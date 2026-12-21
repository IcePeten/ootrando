"""The randomizer's in-game text in each of the game's languages.

The game ships one text archive per language and region (Mals/<Region><lang>.Product.<n>.sarc.zs). English archives
get exactly the text the randomizer has always written. Every other archive gets:

- sentences from data/game_text.json, keyed by the English, with {0}-style slots for names (a "<lang>@<region>"
  table overrides a few of them for one region, where its version of the game uses other names);
- names of places and items from that archive's own text, so they match what the game calls them there.

Translations put names in quotes after a plain noun ("the item 'Hookshot'", "the area 'Forest Temple'") instead of
declining them, because the names come from the game and a sentence can't know their gender or case."""
import json
import re
import struct
import textwrap
import unicodedata

from game import ROOT

DATA = ROOT / "data" / "game_text.json"
LANG_OF = {"USen": "en", "EUen": "en", "USfr": "fr", "EUfr": "fr", "USes": "es", "EUes": "es", "EUde": "de",
           "EUit": "it", "EUnl": "nl", "EUpl": "pl", "EUru": "ru", "JPja": "ja", "KRko": "ko", "CNzh": "zh-hans",
           "TWzh": "zh-hant", "USpt": "pt"}
LANGS = sorted(set(LANG_OF.values()) - {"en"})
ARCHIVE = re.compile(r"Mals/([A-Z]{2}[a-z]{2})\.Product\.\d+\.sarc\.zs$")
LOCATION_MSBT = "LocationMsg/Location.msbt"
POUCH_MSBT = "ActorMsg/PouchContent.msbt"
LINE = 62
CAPTION = 40
GET = 48
# The longest item name, in half-width columns. The game's own item names stay within about 30 and the English
# randomizer's within 32; a longer name may not fit where the game shows it.
NAME = 36
NAME_WIDE = 30
# (dialog line, caption line, pickup message line) widths in half-width columns, where a language's own text runs
# narrower than English: Cyrillic letters are wider, and the Chinese, Japanese and Korean text keeps its lines short.
WIDTHS = {"ru": (54, 36, 42), "ja": (44, 34, 40), "ko": (48, 38, 36), "zh-hans": (40, 34, 32),
          "zh-hant": (40, 34, 32)}
# Korean particles that change with the word before them, as a template writes them: the form after a final
# consonant, then the form after a vowel.
KO_PARTICLES = {"을(를)": ("을", "를"), "이(가)": ("이", "가"), "은(는)": ("은", "는"), "과(와)": ("과", "와"),
                "(으)로": ("으로", "로"), "(이)라는": ("이라는", "라는"), "(이)나": ("이나", "나")}
KO_DIGIT_CODA = {"0": 21, "1": 8, "2": 0, "3": 16, "4": 0, "5": 0, "6": 1, "7": 8, "8": 8, "9": 0}
CLOSERS = "」』）)\"'”’»"
# Randomizer item names whose pouch text sits under another actor's label.
ITEM_LABELS = {
    "Item_Gauntlet_Gold": "Armor_Adult_Gauntlet_Gold", "Item_Gauntlet_Goron": "Armor_Child_Gauntlet_Goron",
    "Item_Gauntlet_Silver": "Armor_Adult_Gauntlet_Silver", "Item_GlassTruth": "Armor_GlassTruth",
    "Item_HeavyBoot": "Armor_Adult_HeavyBoot", "Item_HoverBoot": "Armor_Adult_HoverBoot",
    "Item_Mask_Truth": "Armor_Child_Mask_Truth", "Item_Range_Bow": "Weapon_Range_Bow",
    "Item_Range_SlingShot": "Weapon_Range_SlingShot", "Item_Shield_Mirror": "Weapon_Shield_Mirror",
    "Item_Sword_Biggoron": "Weapon_Sword_Biggoron", "Item_Sword_Kokiri": "Weapon_Sword_Kokiri",
    "Shop_Armor_Goron": "Armor_Adult_Goron", "Shop_Armor_Zora": "Armor_Adult_Zora",
    "Shop_Weapon_Shield_Deku": "Weapon_Shield_Deku", "TBox_Shield_Deku": "Weapon_Shield_Deku",
}
# The game's own word for these is too short to stand alone in a hint ("Token"), so the table names them.
OWN_NAMES = {"Obj_Token_Gold", "Item_Token_Gold", "Obj_Rando_Rupoor"}
# Characters a line can't start with in Chinese and Japanese.
NO_START = set("、。，．・：；？！）」』】〉》”’ー…‐-～ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ%）]｝")
# ...and characters a line can't end with.
NO_END = set("「『（(【〈《“‘")

_tables = None


def tables():
    global _tables
    if _tables is None:
        _tables = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {}
    return _tables


def lang_of(path):
    m = ARCHIVE.search(path)
    return LANG_OF.get(m.group(1), "en") if m else "en"


def fill(text, args):
    return re.sub(r"\{(\d+)\}", lambda m: str(args[int(m.group(1))]) if int(m.group(1)) < len(args) else m.group(0), text)


def _ko_coda(word):
    """The final consonant (jongseong index, 0 for none) of a word's last syllable, or None when it can't be told."""
    word = word.rstrip(CLOSERS + " ")
    if not word:
        return None
    c = word[-1]
    if "가" <= c <= "힣":
        return (ord(c) - 0xAC00) % 28
    return KO_DIGIT_CODA.get(c)


def ko_pick(word, after_consonant, after_vowel, ro=False):
    """The particle form that follows a word: after_consonant when its last syllable ends in a consonant (for (으)로,
    a final ㄹ counts as a vowel). None when the word's ending can't be told."""
    coda = _ko_coda(word)
    if coda is None:
        return None
    return after_vowel if coda == 0 or (ro and coda == 8) else after_consonant


def ko_particles(text):
    """Resolves the 을(를)-style particles a Korean template writes after a name."""
    def pick(m):
        before, marker = text[:m.start()], m.group(0)
        if not before or before[-1] == " ":
            return marker
        form = ko_pick(before, *KO_PARTICLES[marker], ro=marker == "(으)로")
        return form or marker
    return re.sub("|".join(re.escape(k) for k in KO_PARTICLES), pick, text)


def eu_french(text):
    """European French spacing: a space before ! ? : ; and » and after «, as the EU French text writes them."""
    text = re.sub(r"(?<=[^\s!?:;«])\s?(?=[!?:;»])", " ", text)
    return re.sub(r"«\s?(?=\S)", "« ", text)


def _pieces(m, raw):
    """A message as ("text", str) and ("tag", group, type, params) pieces, for UTF-8 and UTF-16 text alike."""
    out = []
    if m.utf8:
        i = 0
        while i < len(raw):
            b = raw[i]
            if b == 0x0E:
                group, typ, size = struct.unpack_from(m.e + "HHH", raw, i + 1)
                out.append(("tag", group, typ, raw[i + 7:i + 7 + size]))
                i += 7 + size
            elif b == 0x0F:
                i += 5
            elif b == 0:
                i += 1
            else:
                j = i
                while j < len(raw) and raw[j] not in (0, 0x0E, 0x0F):
                    j += 1
                out.append(("text", raw[i:j].decode("utf-8", "replace")))
                i = j
        return out
    units = struct.unpack(m.e + f"{len(raw) // 2}H", raw[:len(raw) // 2 * 2])
    i, buf = 0, []
    while i < len(units):
        u = units[i]
        if u == 0x0E:
            if buf:
                out.append(("text", "".join(buf)))
                buf = []
            group, typ, size = units[i + 1], units[i + 2], units[i + 3]
            out.append(("tag", group, typ, raw[(i + 4) * 2:(i + 4) * 2 + size]))
            i += 4 + size // 2
        elif u == 0x0F:
            i += 3
        elif u == 0:
            i += 1
        else:
            buf.append(chr(u))
            i += 1
    if buf:
        out.append(("text", "".join(buf)))
    return out


def _first_form(m, params):
    """The first (nominative singular) form in a tag that lists a name's declined forms."""
    if len(params) < 2:
        return ""
    n = struct.unpack_from(m.e + "H", params, 0)[0]
    return params[2:2 + n].decode("utf-8" if m.utf8 else ("utf-16-le" if m.e == "<" else "utf-16-be"), "replace")


def plain_name(m, label):
    """A name as the game shows it on its own, without markup. Where the game keeps a list of declined forms (tag
    201.10), the name is the first of them; ruby readings over Japanese kanji are dropped."""
    if label not in m.labels:
        return None
    pieces = _pieces(m, m.text(label))
    forms = [p for p in pieces if p[0] == "tag" and p[1] == 201 and p[2] == 10]
    if forms:
        name = _first_form(m, forms[0][3])
    else:
        name = "".join(p[1] for p in pieces if p[0] == "text")
    name = re.sub(r"\s+", " ", name).strip()
    return name or None


class Names:
    """The names one text archive gives to places and items."""

    def __init__(self, archive_data):
        import sarc
        from msbt import Msbt
        archive = sarc.Sarc(archive_data)
        loc = Msbt(bytes(archive.get_file(LOCATION_MSBT).data))
        pouch = Msbt(bytes(archive.get_file(POUCH_MSBT).data))
        self.places = {label: plain_name(loc, label) for label in loc.labels}
        self.items = {label[:-len("_Name")]: plain_name(pouch, label) for label in pouch.labels if label.endswith("_Name")}


class Text:
    """Turns the randomizer's English text into one language. English passes through untouched."""

    def __init__(self, lang="en", names=None, region=None):
        self.lang = lang
        self.region = region
        self.english = lang == "en"
        # A region can reword a few phrases where its version of the game names things differently ("fr@USfr").
        self.table = {} if self.english else {**tables().get(lang, {}), **tables().get(f"{lang}@{region}", {})}
        self.names = names
        self.line, self.caption_width, self.get_width = WIDTHS.get(lang, (LINE, CAPTION, GET))

    @classmethod
    def for_archive(cls, path, data):
        lang = lang_of(path)
        if lang == "en" or lang not in tables():
            return cls()
        return cls(lang, Names(data), ARCHIVE.search(path).group(1))

    def __call__(self, english, *args):
        if self.english:
            return fill(english, args)
        text = fill(self.table.get(english, english), args)
        # Some names come quoted already (Russian song names are «...»), and a template may quote them again.
        for doubled in ("««", "»»", "„„", "““", "””", "「「", "」」", "『『", "』』", '""'):
            text = text.replace(doubled, doubled[0])
        if self.lang == "ko":
            text = ko_particles(text)
        if self.region == "EUfr":
            text = eu_french(text)
        return text

    def place(self, area):
        import places
        name = self.names.places.get(area) if self.names else None
        return name or self(places.area_name(area))

    def dungeon(self, area):
        return self.place(area)

    def item(self, item):
        import keys
        import places
        import progressive
        item = str(item)
        key = keys.parse(item)
        if key:
            return self("{0} Small Key" if key[0] else "{0} Boss Key", self.dungeon(key[1]))
        if progressive.is_prog(item):
            return self(progressive.name(item))
        name = places.item_name(item)
        if item.startswith("Enemy_") or name.endswith("(trap)"):
            return self("trap")
        if item not in OWN_NAMES and self.names:
            found = self.names.items.get(ITEM_LABELS.get(item, item))
            if found:
                return found
        return self(name)

    def join(self, parts):
        return self(", ").join(parts)

    def wrap(self, text, width=None):
        width = width or self.line
        if self.english or self.lang not in ("ja", "zh-hans", "zh-hant", "ko"):
            # A space the language puts before ! ? : ; » or after « mustn't become a line break.
            glued = re.sub(r" (?=[!?:;»])|(?<=«) ", "\0", text)
            return "\n".join(textwrap.wrap(glued, width)).replace("\0", " ")
        return "\n".join(_wrap_wide(text, width, by_char=self.lang != "ko"))

    def caption(self, text):
        """An item caption, wrapped to the width the game's own captions keep to in this language."""
        return self.wrap(text, self.caption_width)

    def short_name(self, name, label):
        """An item name that fits where the game shows item names: when it runs too long, the game's own name for
        the item under label (a dungeon key's "Small Key" instead of "Small Key (Death Mountain Crater)")."""
        limit = NAME_WIDE if self.lang in ("ja", "ko", "zh-hans", "zh-hant") else NAME
        if self.english or _width(name) <= limit or not self.names:
            return name
        return self.names.items.get(label) or name

    def fit(self, label, text):
        """A translated pouch text wrapped the way the game wraps that kind of text: pickup messages and captions.
        English text is left exactly as it was written."""
        if self.english:
            return text
        if label.endswith("_GetMessage"):
            return self.wrap(text, self.get_width)
        if label.endswith("Caption"):
            return self.caption(text)
        return text

    def centered(self, title, body):
        """A title line roughly centered over the line below it. The English sign pads 13 spaces over a 22 character
        difference; spaces are narrower than letters, so the padding is a bit over half the difference."""
        body = self.wrap(body, self.caption_width)
        gap = max(_width(line) for line in body.split("\n")) - _width(title)
        if gap <= 0:
            return f"{title}\n{body}"
        if self.lang in ("ja", "zh-hans", "zh-hant"):
            return "　" * round(gap / 4) + f"{title}\n{body}"
        return " " * round(gap * 0.59) + f"{title}\n{body}"


def catalog():
    """Every English phrase a translation table covers, with a note on where it shows up. Names the game itself has
    (places, most items) aren't here: those come from each language's own text archive."""
    import hints
    import keys
    import npcs
    import pickups
    import places
    import progressive
    import scrubs
    import skips
    import standins
    import unstuck
    import randomizer

    out = {}

    def add(text, note):
        out.setdefault(text, note)

    for labels in randomizer.TEXT_EDITS.values():
        for text in labels.values():
            add(text, "Title menu entry or the message when you pick up a dungeon item.")
    for text in keys.GENERIC_TEXT.values():
        add(text, "Message and caption when you pick up a key that can be from any dungeon.")
    add(keys.SMALL_TEXT, "Shown for a dungeon's small key. {0} is the dungeon's name as the game writes it.")
    add(keys.BOSS_TEXT, "Shown for a dungeon's boss key. {0} is the dungeon's name as the game writes it.")
    for kind, text in standins.TITLES.items():
        add(text, "An item's name in the item screen. {0} is the dungeon's name.")
    for kind, text in standins.GOT.items():
        add(text, "Message when you get the item. {0} is the dungeon's name, or the item's name for 'You got'.")
    for text in standins.CAPTIONS.values():
        add(text, "One-line caption under an item. {0} is the dungeon's name. Keep it short.")
    for text in pickups.RUPOOR_LOCAL.values():
        add(text, "The Rupoor, a black rupee that takes money. {0} is the number of rupees. Keep captions short.")
    add(skips.SIGN_TITLE, "Title on a wooden sign at the bridge out of Kokiri Forest.")
    add(skips.SIGN_BODY, "Text on that sign, under the title. Keep it short.")
    add(unstuck.TEXT, "A button in the System menu that warps you out when you're stuck. One or two short words.")
    import stuckhelp
    for text, note in stuckhelp.catalog().items():
        add(text, note)
    add(scrubs.PITCH, "A Business Scrub's sales pitch opener; the item's name follows right after, then the game's "
                      "own 'it costs N rupees, want it?'. Keep the trailing space (none in Chinese or Japanese).")
    for kind, text in hints.TEMPLATES.items():
        add(text, {"hero": "Gossip Stone hint. {0} is an area's name.",
                   "foolish": "Gossip Stone hint. {0} is an area's name.",
                   "always": "Gossip Stone hint. {0} is one of the rewards below ('the frogs' reward...'), {1} an "
                             "item's name.",
                   "exact": "Gossip Stone hint. {0} is an item's name, {1} an area's name, {2} a list of details "
                            "such as 'room 3, in a chest, near the Kokiri Shop, as child'.",
                   "vague": "Gossip Stone hint. {0} is an item's name, {1} an area's name."}[kind])
    for text in hints.ALWAYS.values():
        add(text, "Fills {0} of 'They say that {0} is {1}.'")
    add("trap", "An item that's really a trap (a Rupoor or a Keese), named in a hint.")
    for color in ("green", "blue", "red", "purple", "silver", "gold", "huge"):
        add(f"{color} rupee", "A rupee named in a hint, when the game has no name for it.")
    for name in progressive.NAMES.values():
        add(name, "An item that becomes the next one in its line each time you get it.")
    add("Gold Skulltula Token", "Item: the token you get from a Gold Skulltula.")
    add("Rupoor", "Item name: a black rupee that takes money.")
    add("{0} Small Key", "An item's name in a hint. {0} is the dungeon's name.")
    add("{0} Boss Key", "An item's name in a hint. {0} is the dungeon's name.")
    add(", ", "Separator between the details of a hint. Chinese and Japanese use their own comma, no space.")
    add("room {0}", "A detail of a hint: the room number in an area.")
    for text in list(places.SPOT.values()):
        if "{thing}" not in text:
            add(text, "A detail of a hint: where in the area the item is.")
    for kind in ("breakable", "rock"):
        for thing in list(places.THINGS.values()) + ["breakable object"]:
            add(places.SPOT[kind].format(thing=thing), "A detail of a hint: what the item is hidden in or under.")
    for text in list(places.FLOOR.values()) + [places.FLOOR_ELSE]:
        add(text, "A detail of a hint: the item lies loose on the ground.")
    for text in places.NAMED.values():
        add(text, "A detail of a hint.")
    for side in places.SIDES:
        add(f"on the {side} side", "A detail of a hint: which part of the area.")
    add("as child", "A detail of a hint: you can only reach it as young Link.")
    add("as adult", "A detail of a hint: you can only reach it as adult Link.")
    landmarks = sorted({m[0] for marks in json.loads((ROOT / "data" / "landmarks.json").read_text()).values()
                        for m in marks})
    for label in landmarks:
        add(f"near {label}", "A detail of a hint: a landmark close to the item.")
    for npc in npcs.NPC_GIFTS + npcs.EXPERT_GIFTS:
        add(f"reward from {npc['name']}", "A detail of a hint: the item is a character's or minigame's reward.")
    return out


def _width(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def _wrap_wide(text, width, by_char):
    """Greedy wrapping by display width. Chinese and Japanese can break between any two characters, except before
    closing punctuation; Korean breaks at spaces like English."""
    if by_char:
        tokens, glue = [], False
        for c in text:
            word = c.isascii() and c.isalnum() and tokens and tokens[-1][-1].isascii() and tokens[-1][-1].isalnum()
            if tokens and (glue or word or c in NO_START or c == " "):
                tokens[-1] += c
            else:
                tokens.append(c)
            glue = c in NO_END
        sep = ""
    else:
        tokens, sep = text.split(" "), " "
    lines, cur = [], ""
    for tok in tokens:
        trial = cur + (sep if cur and sep else "") + tok
        if cur and _width(trial.rstrip()) > width:
            lines.append(cur.rstrip())
            cur = tok.lstrip()
        else:
            cur = trial
    if cur.strip():
        lines.append(cur.rstrip())
    return lines
