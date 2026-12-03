import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server import links

STATUS = {"BackendState": "Running",
          "Self": {"DNSName": "my-pc.tail1234.ts.net.", "TailscaleIPs": ["100.64.0.5", "fd7a::5"]}}
SERVE = {"TCP": {"443": {"HTTPS": True}},
         "Web": {"my-pc.tail1234.ts.net:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8000"}}}}}


class LinkTests(unittest.TestCase):
    def test_tailnet_name(self):
        self.assertEqual(links.tailnet_name(STATUS), "my-pc.tail1234.ts.net")
        no_name = {"BackendState": "Running", "Self": {"TailscaleIPs": ["fd7a::5", "100.64.0.5"]}}
        self.assertEqual(links.tailnet_name(no_name), "100.64.0.5")
        self.assertIsNone(links.tailnet_name({"BackendState": "NeedsLogin"}))
        self.assertIsNone(links.tailnet_name(None))

    def test_served_https_only_for_our_port(self):
        self.assertEqual(links.served_https(SERVE, 8000), "https://my-pc.tail1234.ts.net")
        self.assertIsNone(links.served_https(SERVE, 8080))
        self.assertIsNone(links.served_https({}, 8000))

    def test_addresses(self):
        answers = {("status",): STATUS, ("serve", "status"): SERVE}
        with mock.patch.dict(os.environ, {"AFFORDEAT_PUBLIC_URL": ""}), \
                mock.patch.object(links, "_tailscale", side_effect=lambda *a: answers.get(a)), \
                mock.patch.object(links, "lan_address", return_value="192.168.1.7"):
            found = links.addresses("0.0.0.0", 8000)
        self.assertEqual([url for _where, url in found],
                         ["https://my-pc.tail1234.ts.net", "http://192.168.1.7:8000",
                          "http://127.0.0.1:8000"])
        # on the NAS: the address the Tailscale container gives it, nothing else to find
        with mock.patch.dict(os.environ, {"AFFORDEAT_PUBLIC_URL": "https://affordeat.tail1234.ts.net/"}), \
                mock.patch.object(links, "_tailscale", return_value=None):
            found = links.addresses("127.0.0.1", 8000)
        self.assertEqual([url for _where, url in found],
                         ["https://affordeat.tail1234.ts.net", "http://127.0.0.1:8000"])


if __name__ == "__main__":
    unittest.main()
