"""Tracking Lab's per-user CA. No system trust-store changes, no remote signing API."""

from __future__ import annotations

import contextlib
import ipaddress
import secrets
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from tools.tracking_transfer import HOME, at_home

DER = serialization.Encoding.DER
PEM = serialization.Encoding.PEM
# The phone trusts the root for every address the root does not rule out, and any
# program of this Windows user can read the signing key. A list of permitted IPs
# alone leaves DNS names free (RFC 5280, 4.2.1.10), so those get a subtree that
# never resolves (RFC 2606).
LIMITS = x509.NameConstraints(
    permitted_subtrees=[*(x509.IPAddress(network) for network in HOME), x509.DNSName("invalid")],
    excluded_subtrees=None,
)


def _name(value):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, value)])


def _builder(name, key, now, end, ca=None):
    public = key.public_key()
    root = ca is None
    issuer = public if root else ca.public_key()
    usage = x509.KeyUsage(
        digital_signature=not root,
        content_commitment=False,
        key_encipherment=False,
        data_encipherment=False,
        key_agreement=False,
        key_cert_sign=root,
        crl_sign=root,
        encipher_only=False,
        decipher_only=False,
    )
    return (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name if root else ca.subject)
        .public_key(public)
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=10))
        .not_valid_after(end)
        .add_extension(x509.BasicConstraints(ca=root, path_length=0 if root else None), True)
        .add_extension(usage, True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(public), False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer), False)
    )


def _dpapi(data, *, protect):
    if sys.platform != "win32":
        raise RuntimeError("The local CA requires Windows. Use --cert and --key or --local-only.")
    import win32crypt

    # User scope. CRYPTPROTECT_UI_FORBIDDEN = 1. Never use machine-wide protection.
    if protect:
        return win32crypt.CryptProtectData(data, "Game Remote Tracking CA", None, None, None, 1)
    return win32crypt.CryptUnprotectData(data, None, None, None, 1)[1]


def _create(path, now):
    key = ec.generate_private_key(ec.SECP256R1())
    name = _name("Game Remote Tracking CA " + secrets.token_hex(4).upper())
    root = (
        _builder(name, key, now, now + timedelta(days=1825))
        .add_extension(LIMITS, True)
        .sign(key, hashes.SHA256())
    )
    raw = key.private_bytes(PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    protected = _dpapi(raw + root.public_bytes(PEM), protect=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Only publish a complete DPAPI blob. Concurrent launches must use the same CA.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        out.write(protected)
    try:
        with contextlib.suppress(FileExistsError):
            # On Windows rename never replaces an existing destination.
            temp.rename(path)
    finally:
        temp.unlink(missing_ok=True)


@dataclass(frozen=True)
class Identity:
    public: bytes
    name: str
    expires: str
    certificate: Path
    key: Path
    password: str
    renew_at: datetime


def issue(store: Path, folder: Path, addresses: list[str]) -> Identity:
    """Issue for this PC's IPv4 interfaces only, with a fresh encrypted server key."""
    if not addresses or not all(at_home(s) for s in addresses):
        raise ValueError("Expected IPv4 addresses of a home network")
    ips = [ipaddress.IPv4Address(s) for s in addresses]
    now = datetime.now(UTC)
    path = store / "authority.dpapi"
    if not path.exists():
        _create(path, now)
    try:
        data = _dpapi(path.read_bytes(), protect=False)
        key = serialization.load_pem_private_key(data, password=None)
        root = x509.load_pem_x509_certificate(data[data.index(b"-----BEGIN CERTIFICATE-----") :])
        root.verify_directly_issued_by(root)
        if root.public_key() != key.public_key():
            raise ValueError("Key mismatch")
    except Exception as exc:
        raise RuntimeError(
            f"Cannot unlock the existing CA at {path}. See docs/tracking.md."
        ) from exc
    try:
        limits = root.extensions.get_extension_for_class(x509.NameConstraints)
    except x509.ExtensionNotFound:
        limits = None
    if not limits or not limits.critical or limits.value != LIMITS:
        # An earlier lab made roots a phone trusts for any site. Never keep serving one.
        raise RuntimeError(
            f"The CA at {path} is not limited to home addresses. "
            "Replace it as docs/tracking.md says: remove it from the phone, move the file away."
        )
    if not root.not_valid_before_utc <= now < root.not_valid_after_utc - timedelta(days=1):
        raise RuntimeError("CA unavailable. Check the PC clock and CA expiry in docs/tracking.md.")
    server = ec.generate_private_key(ec.SECP256R1())
    end = min(now + timedelta(days=30), root.not_valid_after_utc)
    leaf = (
        _builder(_name("Game Remote Tracking"), server, now, end, root)
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip) for ip in ips]), False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
        .sign(key, hashes.SHA256())
    )
    cert = folder / "tracking.pem"
    pem = folder / "server-key.pem"
    password = secrets.token_urlsafe(32)
    cert.write_bytes(leaf.public_bytes(PEM))
    pem.write_bytes(
        server.private_bytes(
            PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(password.encode("ascii")),
        )
    )
    return Identity(
        root.public_bytes(DER),
        root.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value,
        root.not_valid_after_utc.strftime("%d.%m.%Y"),
        cert,
        pem,
        password,
        now + (end - now) * 0.8,
    )
