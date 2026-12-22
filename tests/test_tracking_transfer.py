"""The certificate goes in a local QR image, never in an HTTP download service."""

import asyncio
import base64
import hashlib
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tools.tracking_lab as lab  # noqa: E402
from tools.tracking_lab import make_lab  # noqa: E402
from tools.tracking_transfer import PAGES, certificate_url  # noqa: E402

PC = "http://127.0.0.1:8740"
PHONE = "https://192.168.1.2:8741"


def test_only_fragment_contains_certificate_and_digest():
    for size in (449, 450, 451, 452):
        public = bytes(i % 256 for i in range(size))
        url = urlsplit(certificate_url(public))
        assert url._replace(fragment="").geturl() == "https://godsfear.github.io/game-remote/"
        version, payload, digest = url.fragment.split(".")
        assert version == "v1"
        assert base64.urlsafe_b64decode(payload + "==") == public
        assert base64.urlsafe_b64decode(digest + "=") == hashlib.sha256(public).digest()


def test_local_qr_and_camera_are_independent():
    root = SimpleNamespace(public=bytes(range(256)) * 2, name="Test 01234567", expires="2031")
    app = make_lab(8740, [PHONE, "http://localhost:8740"], {}, authority=root)
    with TestClient(app, base_url=PC, client=("127.0.0.1", 1)) as pc:
        before = pc.get("/setup").json()
        svg = pc.get("/tracking-ca.svg")
        assert svg.status_code == 200
        assert svg.headers["content-type"] == "image/svg+xml"
        assert svg.headers["cache-control"] == "no-store"
        assert svg.content == pc.get("/tracking-ca.svg").content
        assert svg.content != pc.get("/qr/0").content
        assert pc.get(PHONE + "/tracking-ca.svg").status_code == 403
        assert pc.get(PHONE + "/tracking-ca.crt").status_code == 403
        assert pc.post("/transfer/start/0", headers={"Origin": PC}).status_code == 404
        assert pc.get("/setup").json()["urls"] == before["urls"]


def test_no_local_ca_has_no_certificate_qr():
    app = make_lab(8740, ["http://localhost:8740"], {})
    with TestClient(app, base_url=PC, client=("127.0.0.1", 1)) as pc:
        assert pc.get("/tracking-ca.svg").status_code == 403
        assert pc.get("/tracking-ca.crt").status_code == 403


def test_the_network_watch_outlives_a_pc_without_addresses(monkeypatch):
    """A router that restarts must not end the renewal of the certificate."""
    home = ["192.168.1.4", "192.168.1.9", "192.168.1.7"]
    answers = [
        [],  # no network for a moment
        [home[0], home[2], home[1]],  # the same addresses, the tail in another order
        [home[1], home[0], home[2]],  # another default route: the QR code must follow
    ]
    asked = []

    def addresses():
        asked.append(1)
        return answers[min(len(asked), len(answers)) - 1]

    async def at_once(_seconds):
        await asyncio.sleep(0)

    never = datetime.max.replace(tzinfo=UTC)
    identity = SimpleNamespace(
        public=b"root", certificate="cert", key="key", password="word", renew_at=never
    )
    updates = []
    app = SimpleNamespace(state=SimpleNamespace(update_network=updates.append, fingerprint=""))
    tls = SimpleNamespace(load_cert_chain=lambda *files: None)
    server = SimpleNamespace(config=SimpleNamespace(ssl=tls))
    quick = SimpleNamespace(sleep=at_once, to_thread=asyncio.to_thread)
    monkeypatch.setattr(lab, "asyncio", quick)
    monkeypatch.setattr(lab, "local_ips", addresses)
    monkeypatch.setattr(lab, "issue_for_pc", lambda folder, current: identity)
    monkeypatch.setattr(lab, "fingerprint_of", lambda certificate: "AA")

    async def watch():
        task = asyncio.create_task(lab.refresh_network(app, server, None, 8740, home, identity))
        while len(asked) < 6 and not task.done():
            await asyncio.sleep(0.01)
        alive = not task.done()
        task.cancel()
        return alive

    assert asyncio.run(watch())
    assert updates == [[f"https://{ip}:8741" for ip in answers[2]]]


def test_static_page_csp_matches_verifier():
    html = (Path(__file__).parents[1] / "tools/tracking_pages/index.html").read_text(
        encoding="utf-8"
    )
    script = html.split("<script>")[1].split("</script>")[0]
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in html
    assert "default-src 'none'" in html
    assert "<script src=" not in html
    assert urlsplit(PAGES).scheme == "https"
