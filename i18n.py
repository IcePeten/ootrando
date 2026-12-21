import ast
import json
import re
import sys
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
I18N = WEB / "i18n"

LANGS = {
    "fr": "Français", "es": "Español", "de": "Deutsch", "it": "Italiano", "pt": "Português", "nl": "Nederlands",
    "ru": "Русский", "pl": "Polski", "ja": "日本語", "ko": "한국어", "zh-hans": "简体中文", "zh-hant": "繁體中文",
}
HTML_LANG = {"zh-hans": "zh-Hans", "zh-hant": "zh-Hant"}

SKIP_TAGS = {"script", "style", "code", "pre", "kbd", "samp", "svg", "textarea", "noscript"}
ATTRS = ("alt", "title", "aria-label", "placeholder", "data-summary", "data-highlight")
META_NAMES = {"description", "og:title", "og:description", "twitter:title", "twitter:description"}

JS_SOURCES = [WEB / "app.js", WEB / "lab.js", WEB / "savefix.js", WEB / "savefix-page.js",
              WEB / "rescue-page.js", WEB / "spoiler-page.js", WEB / "gamefiles.js",
              ROOT / "web_build" / "site" / "engine.js", ROOT / "web_build" / "site" / "worker.js"]
PAGES = [WEB / "savefix.html", WEB / "rescue.html", WEB / "spoiler.html"]
PY_CALLS = {"progress", "step", "say", "log", "status", "append"}
PY_ERRORS = {"ValueError", "RuntimeError", "FitError", "TooLarge", "Exception"}
NOT_UI = re.compile(r"^They say|gradient\(|^%APPDATA%|^~/|^data:|^text/|^import |^Traceback$|^Playthrough \(|^Round \{0\}|"
                    r" teaches |^(Heart Pieces|Heart Containers|All locations|Gossip Stone hints):$|^&\w+;$|@|"
                    r"^Content-Type$|^figcaption|^game-box|^Escape$|^Enter$|^Pack$|^(near|on the) \{0\}|^as \{0\}$|"
                    r"^OoT Randomizer$|^worker error$|^Unknown RomFS folder version$|^RomFS folder is missing|"
                    r"^Ready$")


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def skipped(el):
    for node in [el, *el.parents]:
        if isinstance(node, Tag) and (node.name in SKIP_TAGS or node.get("translate") == "no"):
            return True
    return False


def has_words(s):
    return len(re.findall(r"[^\W\d_]", s)) >= 2


def segments(soup):
    out = []

    def walk(el):
        for child in el.children:
            if not isinstance(child, Tag) or child.name in SKIP_TAGS or child.get("translate") == "no":
                continue
            if any(isinstance(c, NavigableString) and has_words(str(c)) for c in child.children):
                out.append(child)
            else:
                walk(child)

    walk(soup.body or soup)
    return out


def html_keys(html):
    soup = BeautifulSoup(html, "html.parser")
    keys = []
    for el in segments(soup):
        keys.append(norm(el.decode_contents()))
    if soup.title and soup.title.string:
        keys.append(norm(soup.title.string))
    for el in soup.find_all(True):
        if skipped(el):
            continue
        for a in ATTRS:
            if el.get(a) and has_words(el[a]):
                keys.append(norm(el[a]))
        if el.name == "meta" and (el.get("name") in META_NAMES or el.get("property") in META_NAMES) and el.get("content"):
            keys.append(norm(el["content"]))
    return list(dict.fromkeys(keys))


def tag_signature(html):
    soup = BeautifulSoup(f"<div>{html}</div>", "html.parser")
    return Counter((t.name, tuple(sorted((k, " ".join(v) if isinstance(v, list) else v) for k, v in t.attrs.items())))
                   for t in soup.div.find_all(True))


def translate_html(html, lang, table, missing=None):
    soup = BeautifulSoup(html, "html.parser")
    soup.html["lang"] = HTML_LANG.get(lang, lang)

    def get(key):
        value = table.get(key)
        if value is None and missing is not None:
            missing.add(key)
        return value

    for el in segments(soup):
        key = norm(el.decode_contents())
        value = get(key)
        if value is None:
            continue
        if tag_signature(value) != tag_signature(key):
            if missing is not None:
                missing.add(key)
            continue
        el.clear()
        for node in list(BeautifulSoup(value, "html.parser").contents):
            el.append(node)
    if soup.title and soup.title.string:
        value = get(norm(soup.title.string))
        if value:
            soup.title.string = value
    for el in soup.find_all(True):
        if skipped(el):
            continue
        for a in ATTRS:
            if el.get(a) and has_words(el[a]):
                value = get(norm(el[a]))
                if value:
                    el[a] = value
        if el.name == "meta" and (el.get("name") in META_NAMES or el.get("property") in META_NAMES) and el.get("content"):
            value = get(norm(el["content"]))
            if value:
                el["content"] = value
    return str(soup)


def _unescape_js(s):
    return re.sub(r"\\(u\{[0-9a-fA-F]+\}|u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|.)",
                  lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), chr(int(m.group(1)[2:-1] if m.group(1).startswith("u{") else m.group(1)[1:], 16)) if m.group(1)[0] in "ux" and len(m.group(1)) > 1 else m.group(1)),
                  s)


REGEX_BEFORE = set("(,=:[!&|?{};+-*%<>~^")
REGEX_WORDS = ("return", "typeof", "case", "in", "of", "void", "delete", "throw")


def _js_literals(src):
    out = []
    n = len(src)

    def regex_allowed(i):
        j = i - 1
        while j >= 0 and src[j] in " \t\r\n":
            j -= 1
        if j < 0 or src[j] in REGEX_BEFORE:
            return True
        word = re.search(r"([A-Za-z_$]+)$", src[:j + 1])
        return bool(word and word.group(1) in REGEX_WORDS)

    def skip_regex(i):
        j, in_class = i + 1, False
        while j < n and src[j] != "\n":
            c = src[j]
            if c == "\\":
                j += 2
                continue
            if c == "[":
                in_class = True
            elif c == "]":
                in_class = False
            elif c == "/" and not in_class:
                j += 1
                while j < n and src[j].isalpha():
                    j += 1
                return j
            j += 1
        return j

    def marked(i):
        return bool(re.search(r"(?<![\w$.])T\(\s*$", src[max(0, i - 20):i]))

    def read_string(i):
        q, j = src[i], i + 1
        while j < n and src[j] != q:
            j += 2 if src[j] == "\\" else 1
        out.append((_unescape_js(src[i + 1:j]), marked(i)))
        return j + 1

    def read_template(i):
        whole = marked(i)
        j, buf, k = i + 1, "", 0
        while j < n and src[j] != "`":
            if src[j] == "\\":
                buf += src[j:j + 2]
                j += 2
            elif src.startswith("${", j):
                j = scan(j + 2, True)
                buf += "{" + str(k) + "}"
                k += 1
            else:
                buf += src[j]
                j += 1
        out.append((_unescape_js(buf), whole))
        return j + 1

    def scan(i, stop):
        depth = 0
        while i < n:
            c = src[i]
            if src.startswith("//", i):
                i = src.find("\n", i)
                i = n if i < 0 else i
            elif src.startswith("/*", i):
                i = src.find("*/", i + 2) + 2
            elif c == "/" and regex_allowed(i):
                i = skip_regex(i)
            elif c in "\"'":
                i = read_string(i)
            elif c == "`":
                i = read_template(i)
            elif c == "{":
                depth += 1
                i += 1
            elif c == "}":
                if stop and depth == 0:
                    return i + 1
                depth -= 1
                i += 1
            else:
                i += 1
        return i

    scan(0, False)
    return out


def _fragments(text):
    for piece in re.split(r"<[^>]+>", text):
        piece = norm(piece)
        if piece:
            yield piece


def _looks_like_text(s):
    if not has_words(s) or len(s) > 600:
        return False
    if re.fullmatch(r"[\w./:#\-\[\]=*,%{}()]+", s) and not re.fullmatch(r"[A-Z][a-z]+(?:[ '\-][A-Za-z]+)*\.?", s):
        return False
    if re.search(r"=>|\(\)|;\s*\w+:|^\s*[.#\[]|https?://|^[a-z_]+$|\.(js|zs|json|php|css|html)\b", s):
        return False
    if re.fullmatch(r"[a-z][\w\-]*( [a-z][\w\-]*)*", s) and " " not in s:
        return False
    return True


def ui_keys_js():
    keys = []
    for path in JS_SOURCES:
        for lit, whole in _js_literals(path.read_text(encoding="utf-8")):
            if whole:
                keys.append(norm(lit))
                continue
            for frag in _fragments(lit):
                if _looks_like_text(frag) and not re.fullmatch(r"\{\d+\}", frag):
                    keys.append(frag)
    return keys


def _py_text(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        out, k = "", 0
        for v in node.values:
            if isinstance(v, ast.Constant):
                out += v.value
            else:
                out += "{" + str(k) + "}"
                k += 1
        return out
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a, b = _py_text(node.left), _py_text(node.right)
        if a is not None and b is not None:
            return a + b
        return a if a is not None else b
    return None


def ui_keys_py():
    import build_site
    keys = []
    for name in build_site.ENGINE_MODULES:
        tree = ast.parse((ROOT / f"{name}.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            func = node.func
            fname = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
            if fname in PY_ERRORS or fname in PY_CALLS:
                text = _py_text(node.args[0])
                if text and _looks_like_text(norm(text)):
                    keys.append(norm(text))
    return keys


def ui_keys_data():
    import options
    d = options.defaults()
    keys = list(d["starting_choices"].values())
    for slot in d["cosmetic_slots"].values():
        keys.append(slot["label"])
        keys.extend(slot["palette"])
    for slot in d["model_slots"].values():
        keys.append(slot["label"])
        if slot.get("desc"):
            keys.append(slot["desc"])
        keys.extend(slot["choices"])
    keys += ["Default", "Random Choice", "Completely Random", "Custom", "Contrast", "Match Tunic", "Part"]
    return keys


def ui_keys_php():
    text = (WEB / "feedback.php").read_text(encoding="utf-8")
    return [norm(m) for m in re.findall(r"""(?:fail|error|done)\w*\(\s*(?:\d+\s*,\s*)?'([^']{6,})'""", text)]


def built_index():
    import build_site
    return build_site.index_html({k: "0" for k in ("style.css", "engine.js", "app.js", "lab.js", "i18n.js", "tracker-store.js", "gamefiles.js")})


def catalog():
    html = html_keys(built_index())
    for page in PAGES:
        html += [k for k in html_keys(page.read_text(encoding="utf-8")) if k not in html]
    seen = set(html)
    ui = list(dict.fromkeys(k for k in ui_keys_js() + ui_keys_py() + ui_keys_data() + ui_keys_php()
                            if k not in seen and not NOT_UI.search(k)))
    return {"html": html, "ui": ui}


def load(lang):
    path = I18N / f"{lang}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"html": {}, "ui": {}}


def todo():
    cat = catalog()
    (I18N / "en.json").write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
    report = {}
    for lang in LANGS:
        have = load(lang)
        miss = {part: [k for k in cat[part] if k not in have.get(part, {})] for part in ("html", "ui")}
        bad = [k for k in cat["html"] if k in have.get("html", {}) and tag_signature(have["html"][k]) != tag_signature(k)]
        report[lang] = {"missing_html": len(miss["html"]), "missing_ui": len(miss["ui"]), "broken_tags": len(bad)}
        out = I18N / "todo" / f"{lang}.json"
        if miss["html"] or miss["ui"] or bad:
            out.parent.mkdir(exist_ok=True)
            out.write_text(json.dumps({"html": miss["html"] + bad, "ui": miss["ui"]}, ensure_ascii=False, indent=1),
                           encoding="utf-8")
        elif out.exists():
            out.unlink()
    return cat, report


PARTS = I18N / "parts"


def split(source=None, chunk=24000):
    cat = source or json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    PARTS.mkdir(exist_ok=True)
    chunks, cur, size = [], [], 0
    for key in cat["html"]:
        if cur and size + len(key) > chunk:
            chunks.append(cur)
            cur, size = [], 0
        cur.append(["html", key])
        size += len(key)
    if cur:
        chunks.append(cur)
    chunks.append([["ui", k] for k in cat["ui"]])
    for i, part in enumerate(chunks, 1):
        (PARTS / f"en-{i}.json").write_text(json.dumps({k: "" for _, k in part}, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
        (PARTS / f"en-{i}.kind").write_text(part[0][0])
    return len(chunks)


def check(path):
    path = Path(path)
    m = re.fullmatch(r"(.+)-(\d+)\.json", path.name)
    english = json.loads((PARTS / f"en-{m.group(2)}.json").read_text(encoding="utf-8"))
    got = json.loads(path.read_text(encoding="utf-8"))
    problems = []
    for key in english:
        if key not in got or not str(got[key]).strip():
            problems.append(f"missing: {key[:90]}")
            continue
        value = got[key]
        if sorted(re.findall(r"\{\d+\}", key)) != sorted(re.findall(r"\{\d+\}", value)):
            problems.append(f"placeholders differ: {key[:90]}")
        if tag_signature(value) != tag_signature(key):
            problems.append(f"tags/attributes differ: {key[:90]}")
    extra = [k for k in got if k not in english]
    problems += [f"unknown key (must match English exactly): {k[:90]}" for k in extra]
    return problems


def _plural_fix(value):
    value = value.replace("gamebestandje{1}", "gamebestand(en)").replace("File{1}", "Datei(en)").replace("{1}", "")
    return value.replace("{2}", "{1}")


RENAMED = {
    "This RomFS folder is missing {0} game file{1} the randomizer needs (for example {2}). The extraction probably "
    "didn't finish or only part of the folder was copied. Extract the RomFS again, or use a .nup file instead.":
    ("This RomFS folder is missing {0} game file(s) the randomizer needs (for example {1}). The extraction probably "
     "didn't finish or only part of the folder was copied. Extract the RomFS again, or use a .nup file instead.", _plural_fix),
}


def merge():
    for lang in LANGS:
        table = load(lang)
        changed = False
        for old, (new, fix) in RENAMED.items():
            for part in PARTS.glob(f"{lang}-*.json"):
                got = json.loads(part.read_text(encoding="utf-8"))
                if old in got:
                    got[new] = fix(got.pop(old))
                    part.write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
            for en in PARTS.glob("en-*.json"):
                got = json.loads(en.read_text(encoding="utf-8"))
                if old in got:
                    got[new] = got.pop(old)
                    en.write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
        for part in sorted(PARTS.glob(f"{lang}-*.json")):
            n = re.search(r"-(\d+)\.json$", part.name).group(1)
            kind = (PARTS / f"en-{n}.kind").read_text().strip()
            english = json.loads((PARTS / f"en-{n}.json").read_text(encoding="utf-8"))
            got = json.loads(part.read_text(encoding="utf-8"))
            for k, v in got.items():
                if k in english and str(v).strip():
                    if kind == "html" and tag_signature(v) != tag_signature(k):
                        continue
                    table.setdefault(kind, {})[k] = v
                    changed = True
        if changed:
            table.setdefault("html", {})
            table.setdefault("ui", {})
            (I18N / f"{lang}.json").write_text(json.dumps(table, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["split"]:
        print(split(), "parts")
        sys.exit()
    if sys.argv[1:2] == ["check"]:
        issues = check(sys.argv[2])
        print("\n".join(issues) or "OK")
        sys.exit(1 if issues else 0)
    if sys.argv[1:2] == ["merge"]:
        merge()
    cat, report = todo()
    print(f"{len(cat['html'])} page strings, {len(cat['ui'])} interface strings")
    for lang, r in report.items():
        print(f"{lang:8} missing page {r['missing_html']:4}  missing interface {r['missing_ui']:4}  broken tags {r['broken_tags']}")
    if "--strict" in sys.argv and any(sum(r.values()) for r in report.values()):
        sys.exit(1)
