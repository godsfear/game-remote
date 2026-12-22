"""What the lab and its CA share without cryptography: the scanned link and the home networks.

The link carries only the public DER certificate and its digest, in the fragment.
"""

import base64
import hashlib
import ipaddress

PAGES = "https://godsfear.github.io/game-remote/"
# The root may vouch for these addresses and nothing else. The verifier page in
# tools/tracking_pages compares the same list byte for byte.
HOME = tuple(
    ipaddress.ip_network(n)
    for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")
)


def at_home(address: str) -> bool:
    try:
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        return False
    return any(ip in network for network in HOME)


def _encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def certificate_url(public: bytes) -> str:
    return f"{PAGES}#v1.{_encode(public)}.{_encode(hashlib.sha256(public).digest())}"
