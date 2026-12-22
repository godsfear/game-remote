"""The certificate goes in a local QR image, never in an HTTP download service."""

import asyncio
import base64
import hashlib
import math
import socket
import struct
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tools.tracking_lab as lab  # noqa: E402
from tools.tracking_lab import make_lab  # noqa: E402
from tools.tracking_opentrack import Found, look  # noqa: E402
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


def turned(yaw, pitch, roll):
    """The nine numbers a phone sends for a head turned so, by the count of the lab."""
    cy, cp, cr = (math.cos(math.radians(a)) for a in (yaw, pitch, roll))
    sy, sp, sr = (math.sin(math.radians(a)) for a in (yaw, pitch, roll))
    return [
        cy * cr + sy * sp * sr,
        cp * sr,
        sy * cr - cy * sp * sr,
        -cy * sr + sy * sp * cr,
        cp * cr,
        -sy * sr - cy * sp * cr,
        -sy * cp,
        sp,
        cy * cp,
    ]


def test_the_pc_counts_the_angles_as_its_page_does():
    """The numbers of the check of math.mjs in tests/browser/tracking.js."""
    c, s = math.cos(math.radians(27)), math.sin(math.radians(27))
    a, b = math.cos(math.radians(14)), math.sin(math.radians(14))
    base = [c, s, 0, -s, c, 0, 0, 0, 1]
    tilted = [c * a, s * a, -b, -s, c, 0, c * b, s * b, a]
    yaw, pitch, roll = lab.angles(base, tilted)
    assert abs(yaw + 14) < 1e-6 and math.hypot(pitch, roll) < 1e-6
    r = math.radians(6.4)
    combined = list(tilted)
    for i in range(3):
        combined[i] = tilted[i] * math.cos(r) + tilted[i + 3] * math.sin(r)
        combined[i + 3] = -tilted[i] * math.sin(r) + tilted[i + 3] * math.cos(r)
    yaw, pitch, roll = lab.angles(base, combined)
    assert abs(yaw + 14) < 1e-6 and abs(roll - 6.4) < 1e-6
    for pose in ((-8, 0, 0), (0, 8, 0), (0, 0, -8), (10, 5, -3)):
        counted = lab.angles(turned(0, 0, 0), turned(*pose))
        assert all(abs(x - y) < 1e-6 for x, y in zip(counted, pose, strict=True))


def test_the_head_pose_reaches_opentrack():
    """What the input "UDP over network" of opentrack reads: six doubles, 48 bytes."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.settimeout(0.3)
        app = make_lab(8740, ["http://localhost:8740"], {}, opentrack=listener.getsockname())
        with TestClient(app, base_url=PC, client=("127.0.0.1", 1)) as pc:
            setup = pc.get("/setup").json()
            assert pc.get("/opentrack").json() == {
                "state": "fixed",
                "address": f"127.0.0.1:{listener.getsockname()[1]}",
                "centred": False,
            }
            assert pc.get(PHONE + "/opentrack").status_code == 403
            centre = {"neutral": turned(0, 0, 0)}
            # No camera: there is no pose to count from.
            assert pc.post("/centre", json=centre, headers={"Origin": PC}).json() == {
                "centred": False
            }
            key = setup["urls"][-1].split("#pair=")[1]
            with pc.websocket_connect("/stream", headers={"origin": "http://localhost:8740"}) as ws:
                ws.send_text(key)
                assert ws.receive_json()["resume"]
                frame = [*turned(10, 5, -3), 0.5, -0.1, 1, 30, 0]
                ws.send_json(frame)  # before the centre: nothing goes out
                assert (
                    pc.post("/centre", json=centre, headers={"Origin": "http://evil"}).status_code
                    == 403
                )
                assert (
                    pc.post(
                        "/centre", json={"neutral": [2] * 9}, headers={"Origin": PC}
                    ).status_code
                    == 422
                )
                with pytest.raises(TimeoutError):
                    listener.recvfrom(64)
                assert pc.post("/centre", json=centre, headers={"Origin": PC}).json() == {
                    "centred": True
                }
                ws.send_json(frame)
                packet = listener.recvfrom(64)[0]
                assert len(packet) == 48
                x, y, z, yaw, pitch, roll = struct.unpack("<6d", packet)
                # opentrack counts the pitch down and the roll to the left.
                assert (x, y, z) == (0, 0, 0)
                assert abs(yaw - 10) < 1e-6 and abs(pitch + 5) < 1e-6 and abs(roll - 3) < 1e-6
                ws.send_json([])  # the face is lost: the last pose stands
                with pytest.raises(TimeoutError):
                    listener.recvfrom(64)
            # The camera stopped. The same tab will come back, and the phone has not
            # moved: the centre stays, the player need not leave the game for it.
            assert pc.get("/opentrack").json()["centred"] is True
            # Another phone, by a new QR code: another pose at rest.
            again = pc.get("/setup").json()["urls"][-1].split("#pair=")[1]
            with pc.websocket_connect("/stream", headers={"origin": "http://localhost:8740"}) as ws:
                ws.send_text(again)
                assert ws.receive_json()["resume"]
                assert pc.get("/opentrack").json()["centred"] is False


def test_the_address_of_opentrack():
    assert lab.opentrack_address("127.0.0.1:4242") == ("127.0.0.1", 4242)
    assert lab.opentrack_address("auto") == "auto"
    assert lab.opentrack_address("off") is None
    # A name is looked up once, at the start, and not with every packet.
    assert lab.opentrack_address("localhost:4343") == ("127.0.0.1", 4343)
    # A wrong address is said at the start. It used to send nothing, silently.
    wrong = ("4242", "127.0.0.1:", "127.0.0.1:0", "127.0.0.1:70000", ":4242", "[::1]:4242")
    for address in (*wrong, "no-such-pc.invalid:4242"):
        with pytest.raises(lab.argparse.ArgumentTypeError):
            lab.opentrack_address(address)


def test_the_lab_aims_at_the_port_opentrack_listens_on():
    app = make_lab(8740, ["http://localhost:8740"], {}, opentrack="auto")
    with TestClient(app, base_url=PC, client=("127.0.0.1", 1)) as pc:

        def said():
            reply = pc.get("/opentrack").json()
            return reply["state"], reply["address"]

        assert said() == ("unknown", "127.0.0.1:4242")
        for found, state, port in (
            (Found(False), "absent", 4242),
            (Found(True), "silent", 4242),  # it runs, but "Start" was not pressed
            (Found(True, (5005,)), "listening", 5005),  # the user chose another port
            (Found(True, (4000, 4242)), "listening", 4242),
            (None, "unknown", 4242),  # this PC cannot tell
        ):
            app.state.aim(found)
            assert said() == (state, f"127.0.0.1:{port}")
    assert make_lab(8740, ["http://localhost:8740"], {}).state.aim is None


def test_windows_tells_the_ports_of_a_program():
    """Asked about this very process, which has two sockets of its own."""
    if sys.platform != "win32":
        assert look() is None  # the lab then keeps to the usual port
        return
    with (
        socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as four,
        socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as six,
    ):
        four.bind(("0.0.0.0", 0))
        six.bind(("::", 0))  # as Qt binds "any address", and opentrack is made with Qt
        found = look(Path(sys.executable).name)
        assert found.running
        assert {four.getsockname()[1], six.getsockname()[1]} <= set(found.ports)
    assert look("no-such-program.exe") == Found(False)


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
