"""Builds the site and uploads it to ootrando.com (GoDaddy, over FTPS).

    py deploy_site.py           build, check the FTP folder is the live one, upload, then confirm the site updated
    py deploy_site.py --check   only check that the FTP folder in .env is the one ootrando.com serves
    py deploy_site.py --force   upload even if that check fails (first upload into an empty folder, say)
"""
import ftplib
import io
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

import build_site

ROOT = Path(__file__).resolve().parent
SITE_URL = "https://ootrando.com/"


def load_env():
    env = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    env.update({k: v for k, v in os.environ.items() if k.startswith("FTP_")})
    return env


ENTRY_POINTS = (".html", ".htaccess", ".php")


def upload_order(path):
    """Assets first, then the pages that point at them, then the rules that point at the pages.

    Pages name each asset with a ?v= stamp. If a page went up before its assets, a visitor in between would fetch the
    new stamp, get the old file, and keep it cached for a week under the new name."""
    rel = path.relative_to(build_site.OUT).as_posix()
    entry = path.name == ".htaccess" or path.suffix in ENTRY_POINTS
    return (entry, path.name == ".htaccess", path.name == "engine.js", rel)


def page_stamp(html):
    """The app.js version stamp in a built index.html. Every build has its own, so it tells builds apart."""
    m = re.search(r"app\.js\?v=(\w+)", html)
    return m.group(1) if m else None


def live_stamp(site):
    req = urllib.request.Request(f"{site}?deploy-check={int(time.time())}",
                                 headers={"Cache-Control": "no-cache", "User-Agent": "Mozilla/5.0 (ootrando deploy check)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return page_stamp(r.read().decode("utf-8", "replace"))


def folder_stamp(ftp):
    buf = io.BytesIO()
    try:
        ftp.retrbinary("RETR index.html", buf.write)
    except ftplib.error_perm:
        return None
    return page_stamp(buf.getvalue().decode("utf-8", "replace"))


WRONG_FOLDER = """
The FTP folder in .env is not the folder {site} serves.
  index.html in the FTP folder is build {folder}, but the live site is showing build {live}.
Uploading there changes nothing on the site. In cPanel > FTP Accounts, the account used here must have
public_html as its directory (cPanel fills in public_html/<name> by default; remove the /<name> part).
Fix the account or the FTP_ settings in .env, then run this again. Use --force to upload anyway."""


def check_folder(ftp, site):
    """Stops a deploy that would land in a folder the website doesn't read from."""
    try:
        live = live_stamp(site)
    except Exception as e:
        print(f"warning: couldn't read {site} to check the FTP folder ({e}); carrying on")
        return True
    folder = folder_stamp(ftp)
    if folder is None:
        print(f"\nThe FTP folder in .env has no index.html, but {site} has a page, so this isn't the folder the site\n"
              "serves. In cPanel > FTP Accounts, the account used here must have public_html as its directory\n"
              "(cPanel fills in public_html/<name> by default; remove the /<name> part). Only use --force if you\n"
              "emptied public_html on purpose.")
        return False
    if folder != live:
        print(WRONG_FOLDER.format(site=site, folder=folder, live=live))
        return False
    print(f"FTP folder matches {site} (build {live}).")
    return True


def connect(env):
    conn = ftplib.FTP_TLS()
    conn.connect(env["FTP_HOST"], int(env.get("FTP_PORT", 21)), timeout=60)
    conn.login(env["FTP_USERNAME"], env["FTP_PASSWORD"])
    conn.prot_p()
    conn.set_pasv(True)
    conn.cwd(env.get("FTP_DIR", "/"))
    return conn


def main():
    env = load_env()
    site = env.get("SITE_URL", SITE_URL)
    if "--check" in sys.argv:
        ftp = connect(env)
        ok = check_folder(ftp, site)
        ftp.quit()
        return 0 if ok else 1
    build_site.main(force_https=env.get("FORCE_HTTPS", "").lower() in ("1", "true", "yes"),
                    stats_key=env.get("STATS_KEY", ""))
    ftp = connect(env)
    if not check_folder(ftp, site) and "--force" not in sys.argv:
        ftp.quit()
        return 1
    made = set()
    for path in sorted((p for p in build_site.OUT.rglob("*") if p.is_file()), key=upload_order):
        rel = path.relative_to(build_site.OUT).as_posix()
        folder = rel.rpartition("/")[0]
        if folder and folder not in made:
            try:
                ftp.mkd(folder)
            except ftplib.error_perm:
                pass
            made.add(folder)
        for attempt in range(1, 5):
            try:
                with open(path, "rb") as f:
                    ftp.storbinary(f"STOR {rel}", f)
                break
            except (OSError, EOFError, ftplib.error_temp) as e:
                if attempt == 4:
                    raise
                print(f"retrying {rel} after {type(e).__name__}: {e}")
                time.sleep(3 * attempt)
                try:
                    ftp.close()
                except OSError:
                    pass
                ftp = connect(env)
        print(f"uploaded {rel} ({path.stat().st_size:,} bytes)")
    listing = []
    ftp.retrlines("LIST -a", listing.append)
    ftp.quit()
    print("\n".join(listing))
    built = page_stamp((build_site.OUT / "index.html").read_text(encoding="utf-8"))
    try:
        now = live_stamp(site)
    except Exception as e:
        print(f"\nUploaded, but couldn't read {site} to confirm it ({e}). Check it in a browser.")
        return 1
    if now != built:
        print(f"\nUploaded, but {site} still shows build {now}, not the new build {built}.")
        print("The FTP folder is probably not the site's public_html. Run with --check after fixing it.")
        return 1
    print(f"\n{site} is now serving the new build ({built}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
