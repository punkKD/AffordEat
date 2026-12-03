import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

# the addresses the phone can open AffordEat at, printed when the server starts:
#   - AFFORDEAT_PUBLIC_URL, when set (e.g. on the NAS, where the Tailscale container
#     gives AffordEat its own https://affordeat.<tailnet>.ts.net address)
#   - this computer's Tailscale address, when Tailscale is installed here: https if
#     `tailscale serve` passes it on to the server, else http (still encrypted by Tailscale)
#   - this computer's address on the Wi-Fi

WINDOWS_TAILSCALE = Path(r"C:\Program Files\Tailscale\tailscale.exe")


# this PC's address on the Wi-Fi. Connecting a UDP socket sends nothing; it only
# makes the PC choose the network card it would use
def lan_address() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.255.255.255", 1))
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def _tailscale(*args):
    program = shutil.which("tailscale") or (str(WINDOWS_TAILSCALE)
                                            if WINDOWS_TAILSCALE.exists() else None)
    if program is None:
        return None
    try:
        done = subprocess.run([program, *args, "--json"], capture_output=True, text=True,
                              timeout=4)
        return json.loads(done.stdout) if done.returncode == 0 and done.stdout.strip() else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


# this machine's name on the tailnet, e.g. "my-pc.tail1234.ts.net", from
# `tailscale status --json`; None when Tailscale isn't running or logged in
def tailnet_name(status) -> str | None:
    if not isinstance(status, dict) or status.get("BackendState") != "Running":
        return None
    me = status.get("Self") or {}
    name = (me.get("DNSName") or "").rstrip(".")
    if name:
        return name
    addresses = me.get("TailscaleIPs") or []
    return next((a for a in addresses if ":" not in a), None)


# the https address `tailscale serve` passes on to this port, from
# `tailscale serve status --json`, e.g. "https://my-pc.tail1234.ts.net"; else None
def served_https(serve, port) -> str | None:
    if not isinstance(serve, dict):
        return None
    for host, site in (serve.get("Web") or {}).items():
        for handler in ((site or {}).get("Handlers") or {}).values():
            target = str((handler or {}).get("Proxy", "")).rstrip("/")
            if target.endswith(f":{port}"):
                host = host.removesuffix(":443")
                return f"https://{host}"
    return None


# (where, base address) pairs, best first
def addresses(host, port) -> list[tuple[str, str]]:
    found = []
    public = os.getenv("AFFORDEAT_PUBLIC_URL", "").strip().rstrip("/")
    if public:
        found.append(("Anywhere, with Tailscale on your phone", public))
    else:
        name = tailnet_name(_tailscale("status"))
        if name:
            https = served_https(_tailscale("serve", "status"), port)
            found.append(("Anywhere, with Tailscale on your phone",
                          https or f"http://{name}:{port}"))
    if host == "0.0.0.0":
        found.append(("On the same Wi-Fi", f"http://{lan_address()}:{port}"))
    found.append(("On this computer", f"http://127.0.0.1:{port}"))
    return found
