import argparse
import os
import secrets
import socket

import uvicorn

from app_context import build_app_context
from server.app import create_app

# python -m server            starts AffordEat for phones on the same Wi-Fi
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


# this PC's address on the Wi-Fi. Connecting a UDP socket sends nothing; it only
# makes the PC choose the network card it would use
def lan_address() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.255.255.255", 1))
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(description="Run AffordEat for your phone.")
    parser.add_argument("--host", default="0.0.0.0",
                        help="0.0.0.0 lets phones on your Wi-Fi connect (default)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    context = build_app_context()
    token = load_token(context.paths.data_dir)
    app = create_app(context, token=token)
    address = lan_address() if args.host == "0.0.0.0" else args.host
    print("\nAffordEat server")
    print(f"  On your phone (same Wi-Fi), open:  http://{address}:{args.port}/login?token={token}")
    print(f"  On this PC:                        http://127.0.0.1:{args.port}/login?token={token}")
    print("  Keep the link to yourself: anyone with it can use your AI credits.")
    print("  If the phone can't connect, allow Python through Windows Firewall "
          "(Private networks).\n", flush=True)
    try:
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    finally:
        context.meal_plan_service.close()


if __name__ == "__main__":
    main()
