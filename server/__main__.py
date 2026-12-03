import argparse
import os
import secrets
import sqlite3

import uvicorn

from dotenv import load_dotenv

from app_context import PROJECT_DIR, AppPaths, build_app_context
from Data.backups import START, Backups
from server import links
from server.app import create_app

# python -m server            starts AffordEat for your phone: on the same Wi-Fi, or
#                             anywhere with Tailscale (see server/links.py)
# python -m server --port 8080


# the token phones need, kept next to the database so the link stays the same;
# AFFORDEAT_SERVER_TOKEN in .env overrides it
def load_token(data_dir) -> str:
    token = os.getenv("AFFORDEAT_SERVER_TOKEN")
    if token:
        return token
    path = data_dir / "server_token.txt"
    if path.exists():
        token = path.read_text(encoding="utf-8").strip()
    if not token:
        token = secrets.token_urlsafe(16)
        path.write_text(token, encoding="utf-8")
    return token


def main():
    parser = argparse.ArgumentParser(description="Run AffordEat for your phone.")
    parser.add_argument("--host", default="0.0.0.0",
                        help="0.0.0.0 lets phones on your Wi-Fi connect (default)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    # a copy before anything in the database is upgraded, then one a day
    load_dotenv(PROJECT_DIR / ".env")
    backups = Backups(AppPaths.from_env().data_dir)
    try:
        backups.take(START)
    except (OSError, sqlite3.Error) as error:
        print(f"AffordEat couldn't back up the database: {error}")
    context = build_app_context()
    backups.start_daily()
    if context.catalogue is not None:       # the shared catalogue: now, then every 6 hours
        context.catalogue.start()
    token = load_token(context.paths.data_dir)
    app = create_app(context, token=token)
    print()
    print("AffordEat server")
    found = links.addresses(args.host, args.port)
    for where, address in found:
        print(f"  {where + ':':<40} {address}/login?token={token}")
    if any(address.startswith("https://") for _where, address in found):
        print("  To install it as an app on the phone, open the https:// link.")
    else:
        print("  To install it as an app on the phone, it needs an https:// link: "
              "run `tailscale serve` (see README).")
    print("  These links sign in as the first person. Everyone else gets their own link")
    print("  from Household in the app.")
    print("  Keep the links to yourself: anyone with one can use your AI credits.")
    if args.host == "0.0.0.0" and os.name == "nt":
        print("  If the phone can't connect, allow Python through Windows Firewall "
              "(Private networks).")
    print(flush=True)
    try:
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    finally:
        context.meal_plan_service.close()


if __name__ == "__main__":
    main()
