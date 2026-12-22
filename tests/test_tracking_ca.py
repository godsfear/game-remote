"""Optional Tracking Lab dependencies. Run on Windows with .[tracking,dev]."""

import hashlib
import ssl
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI")
pytest.importorskip("win32crypt")
pytest.importorskip("cryptography")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import UTC, datetime, timedelta  # noqa: E402

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402

from tools.tracking_ca import LIMITS, PEM, _builder, _dpapi, _name, issue  # noqa: E402
from tools.tracking_lab import make_lab  # noqa: E402
from tools.tracking_transfer import HOME  # noqa: E402


def test_protected_ca_survives_address_change(tmp_path):
    store = tmp_path / "profile"
    first = issue(store, tmp_path, ["192.168.1.4"])
    root = x509.load_der_x509_certificate(first.public)
    pem = first.certificate.read_bytes()
    root.verify_directly_issued_by(root)
    assert root.extensions.get_extension_for_class(x509.BasicConstraints).value.path_length == 0
    limits = root.extensions.get_extension_for_class(x509.NameConstraints)
    assert limits.critical
    assert limits.value == LIMITS
    assert [str(s.value) for s in limits.value.permitted_subtrees] == [*map(str, HOME), "invalid"]
    assert b"ENCRYPTED PRIVATE KEY" in first.key.read_bytes()
    assert b"PRIVATE KEY" not in (store / "authority.dpapi").read_bytes()
    second = issue(store, tmp_path, ["192.168.1.18"])
    assert first.public == second.public
    assert pem != second.certificate.read_bytes()
    for data, addr in [(pem, "192.168.1.4"), (second.certificate.read_bytes(), "192.168.1.18")]:
        cert = x509.load_pem_x509_certificate(data)
        cert.verify_directly_issued_by(root)
        assert not cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        assert [str(ip) for ip in san.get_values_for_type(x509.IPAddress)] == [addr]
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(second.certificate, second.key, second.password)


def test_damaged_authority_is_never_silently_replaced(tmp_path):
    path = tmp_path / "authority.dpapi"
    path.write_bytes(b"damaged")
    with pytest.raises(RuntimeError, match="existing CA"):
        issue(tmp_path, tmp_path, ["192.168.1.1"])
    assert path.read_bytes() == b"damaged"


def test_a_root_for_any_site_is_refused(tmp_path):
    """As the first lab made them. The phone would trust it for the whole internet."""
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(UTC)
    name = _name("Game Remote Tracking CA 0BADF00D")
    free = _builder(name, key, now, now + timedelta(days=9)).sign(key, hashes.SHA256())
    raw = key.private_bytes(PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    path = tmp_path / "authority.dpapi"
    path.write_bytes(_dpapi(raw + free.public_bytes(PEM), protect=True))
    before = path.read_bytes()
    with pytest.raises(RuntimeError, match="not limited to home addresses"):
        issue(tmp_path, tmp_path, ["192.168.1.1"])
    assert path.read_bytes() == before
    assert not (tmp_path / "tracking.pem").exists()


def test_no_public_or_unspecified_address(tmp_path):
    # The loopback and the benchmark network are private, but no phone reaches the PC there.
    for value in ("0.0.0.0", "8.8.8.8", "example.org", "127.0.0.1", "198.18.0.1"):
        with pytest.raises(ValueError):
            issue(tmp_path, tmp_path, [value])
    assert not (tmp_path / "authority.dpapi").exists()


def test_export_only_from_pc_and_camera_arrival(tmp_path):
    root = issue(tmp_path, tmp_path, ["192.168.1.4"])
    origin = "https://192.168.1.4:8741"
    app = make_lab(8740, [origin, "http://localhost:8740"], {}, authority=root)
    with TestClient(app, base_url="http://127.0.0.1:8740", client=("127.0.0.1", 1)) as pc:
        info = pc.get("/setup").json()
        export = pc.get("/tracking-ca.crt")
        assert export.content == root.public
        assert info["authority"]["sha256"] == hashlib.sha256(root.public).hexdigest().upper()
        assert export.headers["cache-control"] == "no-store"
        assert pc.get(origin + "/tracking-ca.crt").status_code == 403
        assert pc.get(origin + "/setup").status_code == 403
        assert pc.post(origin + "/arrived", headers={"Origin": origin}).status_code == 403
        pair = info["urls"][0].split("#pair=")[1]
        headers = {"Origin": origin, "X-Pair": pair}
        assert pc.post(origin + "/arrived", headers=headers).status_code == 204
        app.state.update_network(["https://192.168.1.5:8741"])
        updated = pc.get("/setup").json()
        assert updated["generation"] == info["generation"] + 1
        assert updated["urls"][0].startswith("https://192.168.1.5:8741/")
        assert pair not in updated["urls"][0]
        assert pc.post(origin + "/arrived", headers=headers).status_code == 403
