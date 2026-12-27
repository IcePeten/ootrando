import base64
import hashlib
import io
import json
import re
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

import evfl
import savefix_data

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
EXTRA = ROOT / "web_build"
OUT = ROOT.parent / "ootrando-site"

ENGINE_MODULES = ["game", "nup", "sarc", "byml", "msbt", "bntx", "texcodec", "cosmetics", "hints", "logic", "logo",
                  "maps", "mod", "npcs", "pickups", "places", "randomizer", "songs", "starting", "options",
                  "webentry", "folder", "formats", "keys", "skips", "models", "bfres", "lab_export", "lab_web",
                  "progressive", "unstuck", "stuckhelp", "howto", "scrubs", "rupoor", "standins", "tracker_pack",
                  "gametext", "story", "codepatch"]
VENDOR_PACKAGES = ["ainb"]
VENDOR_SKIP = {"graph", "__main__.py"}
ENGINE_DATA = ["data/isget.json", "data/locations.json", "data/logic_data.json", "data/places.json", "data/landmarks.json",
               "data/romfs_needed.json", "data/map_masks.json", "data/underwater.json", "data/gated.json",
               "data/game_text.json", "data/one_spot.json", "data/mod_files.json", "data/gossip_stones.json",
               "data/trap_pots.json",
               "fonts/texgyrepagella-bold.otf", "fonts/GUST-FONT-LICENSE.txt"]
FOLDER_DIRS = ["Event/EventFlow", "Pack/Actor", "Mals", "UI/Tex/Icon", "UI/CustomTex/Map/Field",
               "UI/CustomTex/Map/Dungeon", "Game/MapCaptureInfo", "Game/MapMenuInfo", "UI/Layout2Archive"]
THREE = ROOT / "ui" / "vendor" / "three"
THREE_FILES = {"three/three.module.js": THREE / "build" / "three.module.js",
               "three/three.core.js": THREE / "build" / "three.core.js",
               "three/OrbitControls.js": THREE / "addons" / "controls" / "OrbitControls.js",
               "three/LICENSE": THREE / "LICENSE"}

ADSENSE_CLIENT = "ca-pub-7342449783892085"
ADS_TXT = f"google.com, {ADSENSE_CLIENT.removeprefix('ca-')}, DIRECT, f08c47fec0942fa0\n"
AD_HOSTS = ("https://*.googlesyndication.com https://*.doubleclick.net https://*.google.com https://*.gstatic.com "
            "https://*.googleadservices.com https://*.googletagservices.com https://*.adtrafficquality.google")

SELF = "'self' https://ootrando.com https://www.ootrando.com"
CSP = (f"default-src {SELF}; "
       f"script-src {SELF} https://cdn.jsdelivr.net https://static.cloudflareinsights.com {AD_HOSTS} "
       "'wasm-unsafe-eval' 'unsafe-eval'; "
       f"connect-src {SELF} https://cdn.jsdelivr.net https://cloudflareinsights.com {AD_HOSTS} blob: data:; "
       f"frame-src {AD_HOSTS}; "
       f"img-src {SELF} data: blob: {AD_HOSTS}; "
       f"style-src {SELF} 'unsafe-inline'; "
       f"font-src {SELF}; "
       f"worker-src {SELF} blob:; "
       "object-src 'none'; "
       "base-uri 'self'; "
       "form-action 'self'; "
       "frame-ancestors 'none'; "
       "upgrade-insecure-requests")

HTTPS_RULES = """<IfModule mod_rewrite.c>
  RewriteEngine On
  RewriteCond %{HTTPS} !=on
  RewriteCond %{HTTP:X-Forwarded-Proto} !https
  RewriteRule ^ https://%{HTTP_HOST}%{REQUEST_URI} [L,R=301]
</IfModule>

"""

HSTS = '  Header always set Strict-Transport-Security "max-age=31536000"\n'

HTACCESS = """Options -Indexes
DirectoryIndex index.html
ServerSignature Off

<FilesMatch "^\\.(?!htaccess$)|\\.(env|py|bak|log|ini|sql|md)$">
  Require all denied
</FilesMatch>

<IfModule mod_mime.c>
  AddType application/javascript .js
  AddType application/zip .zip
  AddType application/wasm .wasm
  AddType image/svg+xml .svg
  AddType image/webp .webp
  AddType video/mp4 .mp4
</IfModule>

<IfModule mod_deflate.c>
  AddOutputFilterByType DEFLATE text/html text/css application/javascript application/json text/plain
</IfModule>

<IfModule mod_headers.c>
  Header always set X-Content-Type-Options "nosniff"
  Header always set X-Frame-Options "DENY"
  Header always set Referrer-Policy "strict-origin-when-cross-origin"
  Header always set Permissions-Policy "camera=(), microphone=(), geolocation=(), payment=()"
  Header always set Cross-Origin-Opener-Policy "same-origin-allow-popups"
  Header always set Content-Security-Policy "{csp}"
{hsts}  <FilesMatch "\\.(html|zip)$">
    Header set Cache-Control "no-cache"
  </FilesMatch>
  <FilesMatch "\\.(js|css|otf|webp|jpg|mp4)$">
    Header set Cache-Control "public, max-age=604800"
  </FilesMatch>
</IfModule>
"""


def engine_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in ENGINE_MODULES:
            z.write(ROOT / f"{name}.py", f"{name}.py")
        for rel in ENGINE_DATA:
            z.write(ROOT / rel, rel)
        package = Path(evfl.__file__).parent
        for path in sorted(package.rglob("*.py")):
            rel = path.relative_to(package.parent)
            if "tests" not in rel.parts:
                z.write(path, rel.as_posix())
        for name in VENDOR_PACKAGES:
            base = ROOT / "vendor"
            for path in sorted((base / name).rglob("*")):
                rel = path.relative_to(base)
                if path.is_file() and "__pycache__" not in rel.parts and not VENDOR_SKIP & set(rel.parts):
                    z.write(path, rel.as_posix())
    return buf.getvalue()


def stamp(data):
    return hashlib.sha1(data).hexdigest()[:10]


def updated_stamp(now=None):
    now = now or datetime.now()
    hour = now.hour % 12 or 12
    shown = f"{now:%B} {now.day}, {now.year} at {hour}:{now:%M} {now:%p} ET"
    return now.isoformat(timespec="minutes"), shown


def index_html(versions, langs=()):
    html = (WEB / "index.html").read_text(encoding="utf-8")
    iso, shown = updated_stamp()
    html = html.replace("{{UPDATED_ISO}}", iso).replace("{{UPDATED}}", shown)
    html = html.replace('href="style.css"', f'href="style.css?v={versions["style.css"]}"')
    html = html.replace('<script src="i18n.js"></script>', f'<script src="i18n.js?v={versions["i18n.js"]}"></script>')
    if langs:
        import i18n
        links = ['<link rel="alternate" hreflang="en" href="https://ootrando.com/">'] + [
            f'<link rel="alternate" hreflang="{i18n.HTML_LANG.get(c, c)}" href="https://ootrando.com/{c}/">' for c in langs]
        html = html.replace('<link rel="icon"', "\n".join(links) + '\n<link rel="icon"', 1)
    for name in ("tracker-store.js", "gamefiles.js"):
        html = html.replace(f'<script src="{name}"></script>', f'<script src="{name}?v={versions[name]}"></script>')
    html = html.replace('<script src="app.js"></script>',
                        f'<script src="engine.js?v={versions["engine.js"]}"></script>\n'
                        f'<script src="app.js?v={versions["app.js"]}"></script>')
    html = html.replace('<script type="module" src="lab.js"></script>',
                        f'<script type="module" src="lab.js?v={versions["lab.js"]}"></script>')
    return html


def _js_value(v):
    return ("true" if v else "false") if isinstance(v, bool) else str(v)


def stats_meta():
    import cosmetics
    import models
    import options
    js = (WEB / "app.js").read_text(encoding="utf-8")
    groups_js = js[js.index("const GROUPS"):js.index("];", js.index("const GROUPS"))]
    groups = dict(re.findall(r'\["(\w+)", "([^"]+)", "', groups_js))
    defaults = options.defaults()
    starts = list(re.finditer(r'\{ key: "(\w+)", group: "(\w+)", label: "([^"]+)", type: "(\w+)"', js))
    settings = {}
    for i, m in enumerate(starts):
        key, group, label, kind = m.groups()
        if key not in defaults or isinstance(defaults[key], (list, dict)):
            continue
        body = js[m.end():starts[i + 1].start() if i + 1 < len(starts) else len(js)]
        opts = {}
        if "options:" in body:
            part = body[body.index("options:"):]
            part = part[:part.index("desc:")] if "desc:" in part else part
            opts = dict(re.findall(r'\["([^"]*)", "([^"]*)"\]', part))
        settings[key] = {"label": label, "group": group, "default": _js_value(defaults[key]), "options": opts}
    slots = {k: {"label": v["label"], "default": v["default"]}
             for source in (cosmetics.SLOTS, models.SLOTS) for k, v in source.items()}
    return {"groups": groups, "settings": settings, "cosmetics": slots}


def count_php():
    meta = base64.b64encode(json.dumps(stats_meta()).encode()).decode()
    return (WEB / "count.php").read_text(encoding="utf-8").replace("{{STATS_META}}", meta).encode()


def lang_rules(langs):
    if not langs:
        return ""
    alt = "|".join(re.escape(c) for c in langs)
    return ("<IfModule mod_rewrite.c>\n  RewriteEngine On\n"
            f"  RewriteRule ^({alt})$ /$1/ [R=301,L]\n"
            f"  RewriteRule ^({alt})/$ index-$1.html [L]\n"
            f"  RewriteRule ^({alt})/(savefix|rescue|spoiler)\\.html$ $2-$1.html [L]\n"
            f"  RewriteRule ^({alt})/(.+)$ $2 [L]\n"
            "</IfModule>\n\n")


def htaccess(force_https, langs=()):
    text = HTACCESS.replace("{csp}", CSP).replace("{hsts}", HSTS if force_https else "")
    return (HTTPS_RULES if force_https else "") + lang_rules(langs) + text


def translated_pages(english, versions, files):
    import i18n
    langs = []
    for code in i18n.LANGS:
        table = i18n.load(code)
        if not table.get("html") and not table.get("ui"):
            continue
        langs.append(code)
        ui = {k: v for k, v in table.get("html", {}).items() if "<" not in k and "&" not in k}
        ui.update(table.get("ui", {}))
        data = f"window.OOT_I18N = {json.dumps({'lang': code, 'ui': ui}, ensure_ascii=False)};\n".encode()
        files[f"i18n/{code}.js"] = data
        missing = set()
        html = i18n.translate_html(english, code, table.get("html", {}), missing)
        html = html.replace(f'<script src="i18n.js?v={versions["i18n.js"]}"></script>',
                            f'<script src="i18n/{code}.js?v={stamp(data)}"></script>\n'
                            f'<script src="i18n.js?v={versions["i18n.js"]}"></script>')
        # A hyphen, not a dot: the server runs any name with ".pl" in it as a Perl script.
        files[f"index-{code}.html"] = html.encode()
        for name in ("savefix", "rescue", "spoiler"):
            page = i18n.translate_html(files[f"{name}.html"].decode(), code, table.get("html", {}), missing)
            page = page.replace(f'<script src="i18n.js?v={versions["i18n.js"]}"></script>',
                                f'<script src="i18n/{code}.js?v={stamp(data)}"></script>\n'
                                f'<script src="i18n.js?v={versions["i18n.js"]}"></script>')
            files[f"{name}-{code}.html"] = page.encode()
        if missing:
            print(f"  {code}: {len(missing)} page strings still in English")
    return langs


def main(force_https=False, stats_key=""):
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.iterdir():
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    files = {
        "style.css": (WEB / "style.css").read_bytes(),
        "app.js": (WEB / "app.js").read_bytes(),
        "lab.js": (WEB / "lab.js").read_bytes(),
        "tracker.html": (WEB / "tracker.html").read_bytes(),
        "tracker.css": (WEB / "tracker.css").read_bytes(),
        "tracker.js": (WEB / "tracker.js").read_bytes(),
        "tracker-store.js": (WEB / "tracker-store.js").read_bytes(),
        "gamefiles.js": (WEB / "gamefiles.js").read_bytes(),
        "savefix.html": (WEB / "savefix.html").read_bytes(),
        "savefix.css": (WEB / "savefix.css").read_bytes(),
        "savefix.js": (WEB / "savefix.js").read_bytes(),
        "savefix-page.js": (WEB / "savefix-page.js").read_bytes(),
        "savefix-data.js": savefix_data.script().encode(),
        "rescue.html": (WEB / "rescue.html").read_bytes(),
        "rescue-page.js": (WEB / "rescue-page.js").read_bytes(),
        "spoiler.html": (WEB / "spoiler.html").read_bytes(),
        "spoiler-page.js": (WEB / "spoiler-page.js").read_bytes(),
        "zipread.js": (WEB / "zipread.js").read_bytes(),
        "favicon.svg": (WEB / "favicon.svg").read_bytes(),
        "feedback.php": (WEB / "feedback.php").read_bytes(),
        "log.php": (WEB / "log.php").read_bytes(),
        "count.php": count_php(),
        "seed.php": (WEB / "seed.php").read_bytes(),
        "engine.js": (EXTRA / "site" / "engine.js").read_bytes(),
        "worker.js": (EXTRA / "site" / "worker.js").read_bytes(),
        "astcenc.js": (EXTRA / "astcenc.js").read_bytes(),
        "engine.zip": engine_zip(),
    }
    needed = json.loads((ROOT / "data" / "romfs_needed.json").read_text())
    files["romfs-files.json"] = json.dumps({"files": needed["files"], "dirs": FOLDER_DIRS}).encode()
    for shot in sorted(WEB.glob("shot-*.webp")) + sorted(WEB.glob("request-*.webp")) + sorted(WEB.glob("playthrough*")):
        files[shot.name] = shot.read_bytes()
    for plan in sorted((WEB / "rescue").glob("*.json")):
        files[f"rescue/{plan.name}"] = plan.read_bytes()
    for name, path in THREE_FILES.items():
        files[name] = path.read_bytes()
    files["three/OrbitControls.js"] = files["three/OrbitControls.js"].replace(b"from 'three';", b"from './three.module.js';")
    versions = {k: stamp(v) for k, v in files.items()}
    files["worker.js"] = files["worker.js"].replace(
        b'importScripts("astcenc.js");',
        f'importScripts("astcenc.js?v={versions["astcenc.js"]}");'.encode())
    files["worker.js"] = files["worker.js"].replace(b'fetch("engine.zip"', f'fetch("engine.zip?v={versions["engine.zip"]}"'.encode())
    files["engine.js"] = files["engine.js"].replace(b'new Worker("/worker.js")',
                                                    f'new Worker("/worker.js?v={stamp(files["worker.js"])}")'.encode())
    versions["engine.js"] = stamp(files["engine.js"])
    page = files["tracker.html"].decode()
    for name in ("tracker.css", "tracker-store.js", "tracker.js"):
        page = page.replace(f'"{name}"', f'"{name}?v={versions[name]}"')
    files["tracker.html"] = page.encode()
    import i18n
    ready = [c for c in i18n.LANGS if (i18n.I18N / f"{c}.json").exists()]
    files["i18n.js"] = (WEB / "i18n.js").read_text(encoding="utf-8").replace(
        "window.OOT_LANGS || Object.keys(LANGS)", json.dumps(ready)).encode()
    versions["i18n.js"] = stamp(files["i18n.js"])
    for html in ("savefix.html", "rescue.html", "spoiler.html"):
        page = files[html].decode()
        for name in ("style.css", "savefix.css", "i18n.js", "tracker-store.js", "savefix-data.js", "savefix.js",
                     "savefix-page.js", "gamefiles.js", "engine.js", "rescue-page.js", "spoiler-page.js", "zipread.js"):
            page = page.replace(f'"{name}"', f'"{name}?v={versions[name]}"')
        files[html] = page.encode()
    files["index.html"] = index_html(versions, ready).encode()
    langs = translated_pages(files["index.html"].decode(), versions, files)
    files[".htaccess"] = htaccess(force_https, langs).encode()
    files["ads.txt"] = ADS_TXT.encode()
    if stats_key:
        files["count-key.php"] = f"<?php return '{hashlib.sha256(stats_key.encode()).hexdigest()}';\n".encode()
    for name, data in files.items():
        (OUT / name).parent.mkdir(parents=True, exist_ok=True)
        (OUT / name).write_bytes(data)
    total = sum(len(v) for v in files.values())
    print(f"site written to {OUT} ({len(files)} files, {total / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
