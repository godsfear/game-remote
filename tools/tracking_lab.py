"""Standalone phone tracking experiment. See docs/tracking.md."""

import argparse
import asyncio
import contextlib
import hashlib
import io
import logging
import math
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import webbrowser
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import segno
import truststore
import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from game_remote.config import default_data_dir  # noqa: E402
from game_remote.netinfo import is_local_client, lan_addresses  # noqa: E402
from tools.tracking_opentrack import look  # noqa: E402
from tools.tracking_transfer import at_home, certificate_url  # noqa: E402

WEB = ROOT / "tools" / "tracking"
CACHE = ROOT / "build" / "tracking"
ASSETS = {
    "tasks.tgz": (
        "https://registry.npmjs.org/@mediapipe/tasks-vision/-/tasks-vision-0.10.32.tgz",
        "b362a2b56aafcce7857047c25dc8fd69612fd8e75018e264717d24290e7815c1",
    ),
    "face_landmarker.task": (
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
        "face_landmarker/float16/1/face_landmarker.task",
        "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
    ),
}


def prepare() -> dict[str, bytes]:
    """Only serve the pinned runtime, never the build folder or test images."""
    CACHE.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, (url, digest) in ASSETS.items():
        path = CACHE / name
        data = path.read_bytes() if path.exists() else b""
        if hashlib.sha256(data).hexdigest() != digest:
            print(f"Downloading {name} …", flush=True)
            ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            with urllib.request.urlopen(url, context=ctx, timeout=60) as response:
                data = response.read(12_000_000)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Unexpected checksum: {name}")
            path.write_bytes(data)
        if name.endswith(".tgz"):
            with tarfile.open(fileobj=io.BytesIO(data)) as bundle:
                for member in bundle:
                    if member.name.endswith((".js", ".mjs", ".wasm")):
                        files[member.name.removeprefix("package/")] = bundle.extractfile(
                            member
                        ).read()
        else:
            files[name] = data
    return files


class CameraData(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class CameraMode(CameraData):
    width: int
    height: int
    frameRate: float
    exposure: float | None = None
    zoom: float | None = None
    focus: Literal["none", "manual", "single-shot", "continuous"] | None = None


class Trial(CameraData):
    requested: CameraMode
    actual: CameraMode | None = None
    status: Literal["ok", "duplicate", "unavailable", "noFrames", "lowerResolution"]
    error: str | None = Field(default=None, max_length=80)
    irisPx: float | None = Field(default=None, ge=0)
    frames: int = 0
    eyes: int = 0
    fps: float = 0
    gapMs: int = 0
    lost: int = 0
    small: int = 0
    closed: int = 0
    edge: int = 0


class CameraReport(CameraData):
    stage: Literal["waiting", "align", "testing", "ready"]
    initial: CameraMode
    selected: CameraMode | None = None
    current: CameraMode | None = None
    trials: list[Trial] = Field(max_length=12)
    total: int = Field(ge=0, le=12)
    result: Literal["auto", "default", "fallback"] | None = None

    @model_validator(mode="after")
    def check_stage(self):
        if self.stage == "ready" and (self.selected is None or self.result is None):
            raise ValueError("Missing final camera mode")
        return self


class Centre(CameraData):
    # The rotation matrix of the head at rest, as the page of the PC took it.
    neutral: list[float] | None = Field(default=None, min_length=9, max_length=9)

    @model_validator(mode="after")
    def check_matrix(self):
        if self.neutral and any(abs(x) > 1.01 for x in self.neutral):
            raise ValueError("Not a rotation matrix")
        return self


def angles(base, frame):
    """Yaw, pitch and roll of the head in degrees, against its pose at rest.

    The same count as ``angles`` in tools/tracking/math.mjs, which the page of
    the PC shows: R_neutral^T R takes away the fixed turn of a camera that
    stands aside or below. Left is a negative yaw, chin up a positive pitch, a
    tilt to the left shoulder a negative roll.
    """

    def dot(i, j):
        return base[i] * frame[j] + base[i + 1] * frame[j + 1] + base[i + 2] * frame[j + 2]

    yaw = -math.degrees(math.atan2(dot(0, 6), dot(6, 6)))
    pitch = math.degrees(math.atan2(dot(3, 6), math.hypot(dot(0, 6), dot(6, 6))))
    roll = math.degrees(math.atan2(dot(3, 0), dot(3, 3)))
    return yaw, pitch, roll


# What the input "UDP over network" of opentrack listens on unless the user chose another.
OPENTRACK_PORT = 4242


def opentrack_address(text):
    """Where the head pose goes. "auto": to the opentrack on this PC, whose port
    is looked for. "off": nowhere. HOST:PORT: there, as (address, port); a name
    is looked up once, here, and a wrong one is said at the start, not swallowed
    with every packet."""
    if text in ("auto", "off"):
        return "auto" if text == "auto" else None
    host, _, port = text.rpartition(":")
    if not host or not port.isdigit() or not 0 < int(port) < 65536:
        raise argparse.ArgumentTypeError("Expected auto, off or HOST:PORT")
    try:
        found = socket.getaddrinfo(host, int(port), socket.AF_INET, socket.SOCK_DGRAM)
    except OSError as exc:
        raise argparse.ArgumentTypeError(f"No IPv4 address for {host!r}") from exc
    return found[0][4]


def valid_frame(frame):
    # 3x3 rotation, two iris coordinates, eye visibility, frame rate, optional rejection.
    return frame == [] or (
        isinstance(frame, list)
        and (len(frame) == 13 or (len(frame) == 14 and frame[13] in (0, 1, 2, 3)))
        and all(type(x) in (int, float) and -240 <= x <= 240 and math.isfinite(x) for x in frame)
    )


def make_lab(port, links, assets, fingerprint="", authority=None, opentrack=None):
    token = secrets.token_urlsafe(24)
    reconnect = None
    generation = 0
    arrived = False

    def qr_image(url, scale):
        out = io.BytesIO()
        segno.make(url, error="m", boost_error=False).save(
            out, kind="svg", scale=scale, light="#fff"
        )
        return Response(out.getvalue(), media_type="image/svg+xml")

    def update_network(origins):
        nonlocal generation, token, arrived

        links[:-1] = origins
        generation += 1
        token = secrets.token_urlsafe(24)
        arrived = False

    def phone_url(origin):
        return f"{origin}/phone#pair={token}"

    pc = {f"127.0.0.1:{port}", f"localhost:{port}"}
    viewers = set()
    source = None
    camera = None
    confirmation = None
    # The pose of the head at rest. The page of the PC takes it ("set the centre"),
    # and the PC counts the angles for opentrack from it: the page may be hidden
    # behind the game, where a browser slows its scripts down.
    neutral = None
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM) if opentrack else None
    if udp:
        udp.setblocking(False)
    # Where the packets go, and what is known of the opentrack there:
    # "off", "fixed" (an address was given), or what was seen on this PC:
    # "unknown", "absent", "silent" (runs, listens on nothing), "listening".
    auto = opentrack == "auto"
    target = ("127.0.0.1", OPENTRACK_PORT) if auto else opentrack
    seen = "unknown" if auto else "fixed" if opentrack else "off"
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def aim(found):
        """Takes what Windows says of the opentrack on this PC. Without a port to
        aim at the packets still go to the usual one: they harm nobody, and a
        lookup that is wrong must not be worse than no lookup."""
        nonlocal target, seen
        port = OPENTRACK_PORT
        if found is None:
            seen = "unknown"
        elif not found.running:
            seen = "absent"
        elif not found.ports:
            seen = "silent"
        else:
            seen = "listening"
            port = OPENTRACK_PORT if OPENTRACK_PORT in found.ports else found.ports[0]
        target = ("127.0.0.1", port)

    app.state.aim = aim if auto else None

    def steer(frame):
        """One packet as the input "UDP over network" of opentrack reads it: six
        doubles, x y z yaw pitch roll, 48 bytes (tracker-udp in its sources). The
        shifts are zero. opentrack counts the pitch down and the roll to the left
        (proto-ft turns the pitch over for freetrack, whose pitch is up); this
        lab counts both the other way."""
        if not (udp and neutral and frame):
            return
        yaw, pitch, roll = angles(neutral, frame)
        with contextlib.suppress(OSError):
            udp.sendto(struct.pack("<6d", 0, 0, 0, yaw, -pitch, -roll), target)

    def local(request):
        return request.url.scheme in ("ws", "http") and request.headers.get("host") in pc

    @app.middleware("http")
    async def private(request: Request, next_handler):
        if not is_local_client(request.client.host):
            return Response(status_code=403)
        response = await next_handler(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    app.state.stop = asyncio.Event()
    app.state.update_network = update_network

    @app.post("/stop")
    async def stop(request: Request):
        if (
            not local(request)
            or request.headers.get("origin") != f"http://{request.headers['host']}"
        ):
            raise HTTPException(403)
        app.state.stop.set()
        return {"stopped": True}

    @app.post("/camera/start")
    async def start_camera_test(request: Request):
        nonlocal confirmation
        if (
            not local(request)
            or request.headers.get("origin") != f"http://{request.headers['host']}"
        ):
            raise HTTPException(403)
        if (
            not source
            or not camera
            or camera["stage"] != "waiting"
            or not confirmation
            or request.headers.get("x-confirmation") != confirmation
        ):
            raise HTTPException(409)
        # Only the current camera session may consume this click, once.
        confirmation = None
        try:
            await source.send_json({"startTuning": True})
        except (WebSocketDisconnect, RuntimeError, OSError):
            raise HTTPException(409) from None
        return {"started": True}

    @app.post("/centre")
    async def centre(request: Request, body: Centre):
        nonlocal neutral
        if (
            not local(request)
            or request.headers.get("origin") != f"http://{request.headers['host']}"
        ):
            raise HTTPException(403)
        # Without a camera there is no pose to count from.
        neutral = body.neutral if source else None
        return {"centred": neutral is not None}

    @app.get("/opentrack")
    async def where_the_pose_goes(request: Request):
        if not local(request):
            raise HTTPException(403)
        return {
            "state": seen,
            "address": f"{target[0]}:{target[1]}" if target else None,
            "centred": neutral is not None,
        }

    @app.get("/setup")
    async def setup(request: Request):
        if not local(request):
            raise HTTPException(403)
        return {
            "urls": [phone_url(origin) for origin in links],
            "fingerprint": app.state.fingerprint,
            "generation": generation,
            "authority": authority
            and {
                "name": authority.name,
                "expires": authority.expires,
                "sha256": hashlib.sha256(authority.public).hexdigest().upper(),
            },
        }

    app.state.fingerprint = fingerprint

    @app.get("/tracking-ca.svg")
    async def certificate_qr(request: Request):
        if not local(request) or not authority:
            raise HTTPException(403)
        return qr_image(certificate_url(authority.public), 6)

    @app.get("/tracking-ca.crt")
    async def public_root(request: Request):
        if not local(request) or not authority:
            raise HTTPException(403)
        filename = "GameRemote-" + authority.name.split()[-1] + ".crt"
        return Response(
            authority.public,
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    def status():
        return {"generation": generation, "arrived": arrived}

    @app.post("/arrived")
    async def phone_opened(request: Request):
        nonlocal arrived
        if (
            request.url.scheme != "https"
            or request.headers.get("origin") not in links[:-1]
            or not secrets.compare_digest(
                request.headers.get("x-pair", "").encode(), token.encode()
            )
        ):
            raise HTTPException(403)
        arrived = True
        return Response(status_code=204)

    @app.get("/qr/{index}")
    async def qr(request: Request, index: int):
        if not local(request) or not 0 <= index < len(links):
            raise HTTPException(403)
        return qr_image(phone_url(links[index]), 6)

    @app.get("/model/{name:path}")
    async def model(name: str):
        if name not in assets:
            raise HTTPException(404)
        kind = {"js": "text/javascript", "mjs": "text/javascript", "wasm": "application/wasm"}
        return Response(
            assets[name], media_type=kind.get(name.split(".")[-1], "application/octet-stream")
        )

    @app.get("/")
    @app.get("/{page}")
    async def page_file(request: Request, page: str = ""):
        if page == "" and local(request):
            page = "monitor.html"
        elif page in ("", "phone"):
            page = "phone.html"
        elif page not in ("monitor.js", "phone.js", "math.mjs", "camera.mjs", "style.css"):
            raise HTTPException(404)
        mime = "text/javascript" if page.endswith((".js", ".mjs")) else None
        return FileResponse(WEB / page, media_type=mime)

    async def publish(frame):
        # One pending frame per tab. Never queue old measurements behind a slow monitor.
        for queue in viewers:
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(frame)

    async def forget():
        nonlocal source, confirmation, camera
        source = None
        confirmation = None
        camera = None
        await publish(status())

    @app.websocket("/watch")
    async def watch(ws: WebSocket):
        if not local(ws) or ws.headers.get("origin") != f"http://{ws.headers['host']}":
            await ws.close()
            return
        await ws.accept()
        queue = asyncio.Queue(maxsize=1)
        viewers.add(queue)
        last_camera = None
        queue.put_nowait(status())
        try:
            while True:
                try:
                    frame = await asyncio.wait_for(queue.get(), 1)
                except TimeoutError:
                    frame = status()
                # Camera settings must reach both new and existing monitors even
                # when the single-slot queue has already replaced a progress event.
                if camera is not last_camera:
                    last_camera = camera
                    if camera is not None:
                        data = {"camera": camera}
                        if camera["stage"] == "waiting" and confirmation:
                            data["confirmation"] = confirmation
                        await ws.send_json(data)
                if frame is not None and (camera is None or isinstance(frame, list)):
                    await ws.send_json(frame)
        except (WebSocketDisconnect, OSError):
            pass
        finally:
            viewers.discard(queue)

    @app.websocket("/stream")
    async def stream(ws: WebSocket):
        nonlocal source, token, reconnect, generation, arrived, camera, confirmation, neutral
        origin = ws.headers.get("origin")
        if not is_local_client(ws.client.host) or origin not in {
            *links,
            f"http://127.0.0.1:{port}",
        }:
            await ws.close()
            return
        await ws.accept()
        try:
            key = await asyncio.wait_for(ws.receive_text(), 6)
            resumed = bool(reconnect) and secrets.compare_digest(key.encode(), reconnect.encode())
            if source:
                if not resumed:
                    await ws.close(code=4009)
                    return
                # The same tab is back before the 12 seconds that tell a dead connection
                # have passed. The PC forgets the camera as after any stop. The old
                # connection is shown out with its next word, or by its own timeout.
                await forget()
            if secrets.compare_digest(key.encode(), token.encode()):
                # Redeem the QR once. Only this browser tab can resume after a stop.
                token = secrets.token_urlsafe(24)
                reconnect = secrets.token_urlsafe(32)
                generation += 1
                arrived = False
                # Another phone, or the same one put elsewhere: another pose at rest.
                # The same tab that comes back keeps the centre: the phone has not
                # moved, and the player is in the game, not at this page.
                neutral = None
            elif not resumed:
                await ws.close(code=4003)
                return

            source = ws
            confirmation = secrets.token_urlsafe(16)
            await ws.send_json({"resume": reconnect})
            while True:
                frame = await asyncio.wait_for(ws.receive_json(), 12)
                if source is not ws:
                    await ws.close(code=4009)
                    return
                if isinstance(frame, dict) and set(frame) == {"camera"}:
                    camera = CameraReport.model_validate(frame["camera"]).model_dump(
                        exclude_none=True
                    )
                    await publish(None)
                    continue
                if not valid_frame(frame):
                    await ws.close(code=4002)
                    return
                steer(frame)
                await publish(frame)
        except (WebSocketDisconnect, TimeoutError, ValueError, KeyError):
            pass
        finally:
            if source is ws:
                await forget()

    return app


def certificate(folder, addresses):
    openssl = shutil.which("openssl") or r"C:\Program Files\Git\usr\bin\openssl.exe"
    key, cert = folder / "key.pem", folder / "cert.pem"
    subprocess.run(
        [
            openssl,
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=GameRemoteLab",
            "-addext",
            "basicConstraints=critical,CA:FALSE",
            "-addext",
            "subjectAltName=" + ",".join("IP:" + ip for ip in addresses),
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    return cert, key


def local_ips():
    return [ip for ip in lan_addresses() if at_home(ip)]


def fingerprint_of(cert):
    der = ssl.PEM_cert_to_DER_cert(
        cert.read_text().split("-----END CERTIFICATE-----")[0] + "-----END CERTIFICATE-----"
    )
    return hashlib.sha256(der).digest().hex(":").upper()


def issue_for_pc(folder, addresses):
    try:
        import win32crypt  # noqa: F401

        from tools.tracking_ca import issue
    except ImportError as exc:
        raise RuntimeError(
            'Install Tracking Lab dependencies: pip install -e ".[tracking]"'
        ) from exc
    return issue(default_data_dir() / "tracking-ca", folder, addresses)


async def refresh_network(app, server, folder, port, addresses, identity):
    """Rotate only the leaf and update the QR list without interrupting existing TLS sockets."""
    while True:
        await asyncio.sleep(30)
        try:
            current = await asyncio.to_thread(local_ips)
            if not current:
                continue  # the network is away for a moment: ask again in 30 seconds
            # The first address is the default route and stands in the QR code.
            # The rest come in any order.
            same = addresses[0] == current[0] and set(addresses) == set(current)
            if same and datetime.now(UTC) < identity.renew_at:
                continue
            renewed = await asyncio.to_thread(issue_for_pc, folder, current)
            if renewed.public != identity.public:
                raise RuntimeError("CA changed. Restart Tracking Lab.")
            server.config.ssl.load_cert_chain(renewed.certificate, renewed.key, renewed.password)
            app.state.fingerprint = fingerprint_of(renewed.certificate)
            app.state.update_network([f"https://{ip}:{port + 1}" for ip in current])
            addresses, identity = current, renewed
        except (OSError, RuntimeError, ValueError):
            logging.exception("Tracking TLS refresh failed")


async def look_for_opentrack(aim):
    """opentrack opens its port when the user presses "Start" there, and may be
    started or closed at any time: ask Windows again every two seconds."""
    while True:
        aim(await asyncio.to_thread(look))
        await asyncio.sleep(2)


async def run(args, folder):
    assets = prepare()
    port = args.port
    links = []
    tls = {}
    fingerprint = ""
    identity = None
    if args.wifi:
        addresses = local_ips()
        if not addresses:
            raise RuntimeError("No LAN address. Connect to your network or use --local-only.")
        if args.cert:
            cert, key = args.cert, args.key
        elif sys.platform == "win32":
            identity = issue_for_pc(folder, addresses)
            cert, key = identity.certificate, identity.key
            tls["ssl_keyfile_password"] = identity.password
        else:
            cert, key = certificate(folder, addresses)
        tls.update(ssl_certfile=str(cert), ssl_keyfile=str(key))
        fingerprint = fingerprint_of(cert)
        links.extend(f"https://{ip}:{port + 1}" for ip in addresses)
    links.append(f"http://localhost:{port}")
    app = make_lab(port, links, assets, fingerprint, identity, args.opentrack)

    def server(host, number, **options):
        return uvicorn.Server(
            uvicorn.Config(
                app,
                host=host,
                port=number,
                proxy_headers=False,
                ws_max_size=8192,
                access_log=False,
                log_level="warning",
                timeout_graceful_shutdown=1,
                **options,
            )
        )

    servers = [server("127.0.0.1", port)]
    if tls:
        servers.append(server("0.0.0.0", port + 1, **tls))
    tasks = [asyncio.create_task(s.serve()) for s in servers]
    stop = asyncio.create_task(app.state.stop.wait())
    refresh = None
    lookout = None
    try:
        while not all(s.started for s in servers):
            if any(t.done() for t in tasks):
                return
            await asyncio.sleep(0.05)
        if identity:
            refresh = asyncio.create_task(
                refresh_network(app, servers[-1], folder, port, addresses, identity)
            )
        if app.state.aim:
            lookout = asyncio.create_task(look_for_opentrack(app.state.aim))
        url = f"http://127.0.0.1:{port}/"
        print(f"Tracking Lab: {url}  |  Ctrl+C to stop", flush=True)
        if args.opentrack == "auto":
            print("The head pose goes to the opentrack on this PC", flush=True)
        elif args.opentrack:
            print("The head pose goes to opentrack at {}:{}".format(*args.opentrack), flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        await asyncio.wait([*tasks, stop], return_when=asyncio.FIRST_COMPLETED)
    finally:
        stop.cancel()

        for task in (refresh, lookout):
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        for s in servers:
            s.should_exit = True
        await asyncio.gather(*tasks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--wifi", dest="wifi", action="store_true", help="LAN HTTPS (default)")
    mode.add_argument("--local-only", dest="wifi", action="store_false", help="Loopback only")
    parser.set_defaults(wifi=True)
    parser.add_argument("--port", type=int, default=8740)
    parser.add_argument("--cert", type=Path)
    parser.add_argument("--key", type=Path)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--opentrack",
        type=opentrack_address,
        default="auto",
        metavar="HOST:PORT",
        help='Where opentrack listens with its input "UDP over network". "auto" (default): '
        'on this PC, the port is looked for. "off": send nothing',
    )
    args = parser.parse_args()
    if bool(args.cert) != bool(args.key) or (args.cert and not args.wifi):
        parser.error("Use --cert cert.pem --key key.pem together in Wi-Fi mode.")
    with tempfile.TemporaryDirectory() as directory, contextlib.suppress(KeyboardInterrupt):
        try:
            asyncio.run(run(args, Path(directory)))
        except RuntimeError as error:
            # What the lab refuses on purpose (a CA of the old kind, no network) is said
            # in one line. A traceback reads as a broken program.
            sys.exit(f"Tracking Lab cannot start. {error}")
