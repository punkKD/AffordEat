"""Makes the folder to copy to a NAS (e.g. a UGREEN NAS) to run the phone version there.

    python tools/make_nas_bundle.py            # dist/affordeat-nas, with your data
    python tools/make_nas_bundle.py --no-data  # start the NAS with an empty database

The folder holds only what the server needs (no desktop app, no tests), named the way
NAS Docker apps expect: docker-compose.yml next to its Dockerfile. It also gets:
  - nas-data/affordeat.db  a safe copy of your database (taken even while the app is open)
  - .env                your AI keys from .env, the Tailscale auth key (TS_AUTHKEY, if
                        your .env has one) and the NAS's https:// address, worked out from
                        this PC's Tailscale
  - NAS-SETUP.txt       the steps

The .env holds your keys, so keep the folder to yourself; dist/ stays out of git.
"""
import argparse
import shutil
import sqlite3
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from server import links  # noqa: E402

FOLDERS = ["AI", "Data", "IO", "ImageScanner", "Kitchen", "Logic", "Meals", "Pantry",
           "Prices", "Profile", "Recipes", "server", "web", "docker"]
FILES = ["app_context.py", "meal_plan_service.py", "meal_plan_prompt.txt",
         "ai_providers.toml", "requirements-server.txt", "Dockerfile.server", ".dockerignore"]
HOSTNAME = "affordeat"          # compose.server.yaml: the Tailscale container's hostname

SETUP = """AffordEat on your NAS
=====================

This folder runs the phone version of AffordEat in Docker, with its own private
Tailscale address:

    {url}

Before you start (once, at https://login.tailscale.com/admin):
  1. DNS: MagicDNS and HTTPS Certificates are on.
  2. Settings > Keys: generate an auth key{key_note}
  3. After the first start, Machines > affordeat > "..." > Disable key expiry,
     so the NAS doesn't drop off Tailscale after 180 days.

UGREEN NAS (UGOS Pro)
  1. Copy this whole folder to the NAS, e.g. into the "docker" shared folder, so you
     have docker/affordeat-nas/docker-compose.yml. (.env is a hidden file: make sure
     it was copied too.)
  2. Open the Docker app > Project > Create.
       Name: affordeat
       Storage path: the affordeat-nas folder
     It finds docker-compose.yml there (otherwise upload it), then Deploy.
     The first start builds the app, which takes a few minutes.
  3. Open Container > affordeat-nas-affordeat-1 (or similar) > Log. It shows
       Anywhere, with Tailscale on your phone:  {url}/login?token=...
     Open that link on your phone (Tailscale on), then install it as an app.

If the Docker app can't build it, use SSH instead (Control Panel > Terminal > SSH):
    cd /volume1/docker/affordeat-nas
    sudo docker compose up -d --build
    sudo docker compose logs affordeat

Your data: nas-data/affordeat.db is a copy of the PC's database from {when}. From now on the
NAS keeps its own copy; changes on the desktop app don't reach it, and the other way
round. To start over with the PC's latest data, stop the project, replace
nas-data/affordeat.db, and start it again.

Backups: AffordEat keeps copies of its database in nas-data/backups/: one a day (the
last 14; set AFFORDEAT_BACKUP_DAYS in .env to change that) and one each time it starts,
before any update changes the database. "Back up now" is under Household (first person
only). To restore one: stop the project, rename nas-data/affordeat.db (e.g. to
affordeat-broken.db), copy the backup into nas-data/ as affordeat.db, and start the
project again. Copy nas-data/backups/ to another drive or your PC now and then: a
backup on the same disk doesn't help if the disk fails.

Updating AffordEat later: make a new folder with tools/make_nas_bundle.py, copy it over
the old one but keep the NAS's nas-data/ and tailscale-state/ folders, then rebuild the
project (Docker app: Project > affordeat > Rebuild, or `sudo docker compose up -d --build`).
"""


def read_env(path):
    values, lines = {}, []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            lines.append(line)
            key, sep, value = line.partition("=")
            if sep and not line.lstrip().startswith("#"):
                values[key.strip()] = value.strip()
    return values, lines


def nas_address():
    name = links.tailnet_name(links._tailscale("status"))
    if not name or "." not in name:
        return None
    tailnet = name.split(".", 1)[1]                 # my-pc.tail1234.ts.net -> tail1234.ts.net
    return f"https://{HOSTNAME}.{tailnet}"


def write_env(target, url):
    values, lines = read_env(PROJECT / ".env")
    if not lines:
        _example, lines = read_env(PROJECT / ".env.example")
    wanted = {"TS_AUTHKEY": values.get("TS_AUTHKEY", ""), "AFFORDEAT_PUBLIC_URL": url or ""}
    out, seen = [], set()
    for line in lines:
        key = line.partition("=")[0].strip()
        if key in wanted and not line.lstrip().startswith("#"):
            out.append(f"{key}={wanted[key]}")
            seen.add(key)
        else:
            out.append(line)
    out += [f"{key}={value}" for key, value in wanted.items() if key not in seen]
    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    return wanted["TS_AUTHKEY"]


def copy_database(target):
    source = PROJECT / "affordeat.db"
    if not source.exists():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    # sqlite's own backup, so a copy taken while the desktop app is open is still whole
    with sqlite3.connect(source) as old, sqlite3.connect(target) as new:
        old.backup(new)
    old.close()
    new.close()
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(PROJECT / "dist" / "affordeat-nas"))
    parser.add_argument("--no-data", action="store_true", help="leave out affordeat.db")
    args = parser.parse_args()

    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    skip = shutil.ignore_patterns("__pycache__", "*.pyc", "*.db", "*.db-*")
    for folder in FOLDERS:
        shutil.copytree(PROJECT / folder, out / folder, ignore=skip)
    for name in FILES:
        shutil.copy2(PROJECT / name, out / name)
    shutil.copy2(PROJECT / "compose.server.yaml", out / "docker-compose.yml")

    url = nas_address()
    key = write_env(out / ".env", url)
    has_data = not args.no_data and copy_database(out / "nas-data" / "affordeat.db")
    (out / "nas-data").mkdir(exist_ok=True)

    from datetime import datetime
    shown = url or "https://affordeat.<your-tailnet>.ts.net"
    (out / "NAS-SETUP.txt").write_text(SETUP.format(
        url=shown, when=f"{datetime.now():%d %b %Y %H:%M}" if has_data else "(none: empty)",
        key_note=" and put it in .env as TS_AUTHKEY=..." if not key
        else " (done: .env already has TS_AUTHKEY)."), encoding="utf-8")

    print(f"NAS folder ready: {out}")
    print(f"  Address:   {shown}" + ("" if url else "   (set AFFORDEAT_PUBLIC_URL in .env)"))
    print(f"  Database:  {'copied' if has_data else 'not included (starts empty)'}")
    if not key:
        print("  Still to do: put your Tailscale auth key in its .env as TS_AUTHKEY=...")
    print("  Then follow NAS-SETUP.txt. The .env holds your keys: keep the folder private.")


if __name__ == "__main__":
    main()
