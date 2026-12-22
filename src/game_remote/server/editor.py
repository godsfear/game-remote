"""The editor app. Listens on 127.0.0.1 only and is used from the PC's browser."""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import os
import re
import sys
from typing import Literal

import segno
from fastapi import Body, Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from game_remote import __version__, licences
from game_remote.catalogue import (
    MAX_SET_NAME,
    SET_NAME,
    Changed,
    ListedSet,
    NewerList,
    NoCatalogue,
    fetch_list,
    fetch_set,
)
from game_remote.input import InputError
from game_remote.input.keys import MODIFIERS, SCAN_CODES, is_modifier, key_label
from game_remote.listening import KEYS, as_wav, engine_ready, microphones
from game_remote.netinfo import lan_addresses, local_name
from game_remote.panels import (
    FORMAT,
    MAX_IMAGE_BYTES,
    MAX_SET_BYTES,
    HasMacros,
    ImageError,
    NewerFormat,
    Panel,
    SameName,
    TargetChanged,
    image_extension,
    pack_set,
    short_error,
)
from game_remote.saying import outputs
from game_remote.state import AppState
from game_remote.updates import in_daemon_thread
from game_remote.user_settings import Language, save_user_settings
from game_remote.voice import advice, spoken, wanted
from game_remote.web import web_dir

log = logging.getLogger(__name__)

BODY = Body(...)
# The language the texts of an exported game are in, e.g. "ru".
LANGUAGE = Query(default=None, pattern="^[a-z]{2}$")
# The languages the user reads, best first, e.g. "de,en". A browser may name none.
LANGUAGES = Query(default=None, pattern="^([a-z]{2}(,[a-z]{2}){0,9})?$")
# What an import does when a game of that name is on the PC already.
SAME_NAME = Query(default="ask", pattern="^(ask|replace|add)$")
# What an import does with a set that has macros.
MACROS = Query(default="ask", pattern="^(ask|allow)$")
# The name of a set of the catalogue: nothing else is added to its address.
SET = Path(pattern=SET_NAME, max_length=MAX_SET_NAME)
# The sum of the set the page showed, and asked its questions about.
SHOWN = Query(pattern="^[0-9a-f]{64}$")


class NewPanel(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class SettingsChoice(BaseModel):
    """What the page changes; a field it does not name stays as it is."""

    language: Language | None = None
    check_updates: bool | None = None
    # Not in the settings file: Windows itself keeps it (see autostart.py).
    autostart: bool | None = None
    voice: bool | None = None
    voice_key: str | None = Field(default=None, pattern="^(" + "|".join(KEYS) + ")$")
    # An empty name: the microphone Windows uses by default.
    voice_microphone: str | None = Field(default=None, max_length=200)
    voice_reply: Literal["off", "sound", "speech"] | None = None
    # An empty name: what Windows plays sound through by default.
    voice_speaker: str | None = Field(default=None, max_length=200)


class Checked(BaseModel):
    """The button whose voice command is checked."""

    panel: str = Field(max_length=100)
    button: str = Field(max_length=100)


class DeviceName(BaseModel):
    name: str = Field(min_length=1, max_length=200)


async def body_within(request: Request, limit: int) -> bytes | None:
    """The body of the request, or None once it is larger than ``limit``. It is
    counted while it arrives: the size a request declares can be absent or wrong."""
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


def allowed_hosts(port: int) -> set[str]:
    return {f"127.0.0.1:{port}", f"localhost:{port}"}


def phone_links(state: AppState) -> list[dict]:
    """Links for the QR code: one per network address, then the computer name.
    All of them carry the pairing code that is valid right now."""
    code = state.pairing.current()
    links = [
        {"kind": "ip", "host": addr, "url": state.settings.remote_url(addr, code)}
        for addr in lan_addresses()
    ]
    name = local_name()
    if name:
        links.append({"kind": "name", "host": name, "url": state.settings.remote_url(name, code)})
    return links


def device_list(state: AppState) -> list[dict]:
    online = state.hub.online_devices()
    return [{**d.as_dict(), "online": d.id in online} for d in state.devices.all()]


def _pairing_serial(state: AppState) -> int:
    state.pairing.current()
    return state.pairing.serial


def create_editor_app(state: AppState) -> FastAPI:
    app = FastAPI(title="Game Remote editor", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.game_remote = state
    settings = state.settings
    hosts = allowed_hosts(settings.editor_port)
    origins = {f"http://{h}" for h in hosts}

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        # Blocks DNS rebinding (foreign Host header) and cross-site writes
        # from other pages open in the same browser (foreign Origin).
        if request.headers.get("host", "") not in hosts:
            return JSONResponse({"error": "forbidden_host"}, status_code=403)
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD", "OPTIONS") and origin not in origins:
            return JSONResponse({"error": "forbidden_origin"}, status_code=403)
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-cache")
        return response

    @app.get("/api/health")
    async def health() -> dict:
        return {"status": "ok", "app": "editor", "version": __version__}

    @app.get(f"/{licences.NAME}")
    async def the_licences() -> PlainTextResponse:
        """What the program is made of, with the licence of every part."""
        return PlainTextResponse(licences.text())

    @app.get("/api/status")
    async def status() -> dict:
        store, hub = state.store, state.hub
        return {
            "version": __version__,
            "phones": len(hub.connections),
            "devices": device_list(state),
            # Changes when the code inside the QR link does: the page redraws the QR code.
            "pairing": _pairing_serial(state),
            "recent": list(hub.recent),
            "panels": [
                {"id": p.id, "name": p.panel.name, "buttons": len(p.panel.buttons)}
                for p in store.panels.values()
            ],
            "panel_errors": store.errors,
            "panels_dir": str(store.root),
            "revision": store.revision,
            "fake_input": state.fake_input,
            # A newer version of the program that is out, e.g. "0.5.0", or None.
            "update": state.update,
            # Here too, so that the box follows a change made in another window.
            "check_updates": state.user.check_updates,
            "autostart": autostart(),
            "held_keys": sorted(state.controller.held_keys),
            # What the voice does now, and what it heard last.
            "voice": state.voice.status(),
        }

    @app.get("/api/links")
    async def links() -> dict:
        # Only pages of this editor can read the reply (see local_only above),
        # so it may carry the links with the pairing code.
        return {"links": phone_links(state), "pairing": state.pairing.serial}

    @app.get("/api/qr/{index}.svg")
    async def qr(index: int) -> Response:
        available = phone_links(state)
        if not 0 <= index < len(available):
            raise HTTPException(status_code=404)
        code = segno.make(available[index]["url"], error="m")
        out = io.BytesIO()
        code.save(out, kind="svg", scale=8, border=3, dark="#000", light="#fff")
        return Response(
            out.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"}
        )

    # -- paired devices ----------------------------------------------------------

    @app.put("/api/devices/{device_id}")
    async def rename_device(device_id: str, body: DeviceName) -> dict:
        if state.devices.get(device_id) is None:
            raise HTTPException(status_code=404)
        device = state.devices.rename(device_id, body.name)
        if device is None:
            raise HTTPException(status_code=422)
        state.hub.rename_device(device)
        return {"devices": device_list(state)}

    @app.delete("/api/devices/{device_id}")
    async def remove_device(device_id: str) -> dict:
        """Forgets the device: its key stops working and its connection closes."""
        if not state.devices.remove(device_id):
            raise HTTPException(status_code=404)
        await state.hub.drop_device(device_id)
        return {"devices": device_list(state)}

    @app.get("/api/windows")
    async def windows() -> dict:
        """Programs with an open window, to bind a panel to a game."""
        found = state.windows()
        return {
            "supported": state.fake_input or sys.platform == "win32",
            "windows": [
                {"exe": w.exe_name, "title": w.title, "elevated": w.elevated is True} for w in found
            ],
        }

    # -- panels ------------------------------------------------------------------

    def choices_reply() -> dict:
        return {"alternatives": state.store.alternatives(), "revision": state.store.revision}

    def panels_reply() -> dict:
        store = state.store
        return {
            "panels": [p.full() for p in store.panels.values()],
            "panel_versions": {p.id: p.version for p in store.panels.values()},
            # Panel id -> file name -> the time of the picture, for its address.
            "versions": {p.id: p.versions() for p in store.panels.values()},
            # Panel id -> button id -> what is wrong with its voice command.
            "voice": {p.id: advice(p.panel, state.voice.knows()) for p in store.panels.values()},
            "errors": store.errors,
            **choices_reply(),
        }

    @app.get("/api/panels")
    async def list_panels() -> dict:
        return panels_reply()

    @app.get("/api/keys")
    async def keys() -> dict:
        """Every key a button can press, in keyboard order, with its short label."""
        return {
            "keys": [
                {"code": code, "label": key_label(code), "modifier": is_modifier(code)}
                for code in SCAN_CODES
            ],
            "modifiers": list(MODIFIERS),
        }

    # Import runs in a worker. Keep other editor writes out of the gap
    # between checking the version and moving the confirmed folder to trash.
    panel_writes = asyncio.Lock()

    async def editing():
        async with panel_writes:
            yield

    # A tab can close after a PUT was committed but before it received the
    # response. Only the exact result of that PUT gets this additional tag.
    last_save: dict[str, tuple[str, str]] = {}

    def check_version(request: Request, panel_id: str) -> None:
        condition = request.headers.get("if-match")
        if not condition:
            raise HTTPException(status_code=428, detail="panel_version_required")
        tags = {item.strip() for item in condition.split(",")}
        loaded = state.store.get(panel_id)
        if loaded:
            previous = last_save.get(panel_id)
            matches = f'"{loaded.version}"' in tags
            if request.method == "PUT" and previous and previous[1] == loaded.version:
                matches |= previous[0] in tags
            if matches and state.store.matches_version(panel_id, loaded.version):
                return
        raise HTTPException(status_code=412, detail="panel_changed")

    @app.post("/api/panels", status_code=201, dependencies=[Depends(editing)])
    async def create_panel(body: NewPanel) -> dict:
        panel_id = state.store.create(body.name.strip() or "Panel")
        await state.publish_panels()
        return {"id": panel_id, **panels_reply()}

    @app.post("/api/panels/{panel_id}/activate", dependencies=[Depends(editing)])
    async def activate_set(panel_id: str, request: Request) -> dict:
        store = state.store
        loaded = store.get(panel_id)
        if loaded is None:
            raise HTTPException(status_code=404)
        check_version(request, panel_id)
        previous = store.revision
        if not store.active(panel_id):
            choices = {**store.active_sets, loaded.game: panel_id}
            # A failed write must not change what any device controls.
            try:
                state.save_active_sets(choices)
            except OSError as exc:
                log.exception("Could not activate the set")
                raise HTTPException(status_code=500, detail="activation_failed") from exc
            store.active_sets = choices
            store.revision += 1
            await state.hub.broadcast_panels()
        return {"previous_revision": previous, **choices_reply()}

    @app.put("/api/panels/{panel_id}", dependencies=[Depends(editing)])
    async def save_panel(panel_id: str, request: Request, body: dict = BODY) -> Response:
        if not state.store.exists(panel_id):
            raise HTTPException(status_code=404)
        try:
            panel = Panel.model_validate(body)
        except ValidationError as exc:
            return JSONResponse({"error": short_error(exc)}, status_code=422)
        # A known broken file has no editable snapshot. Its explicit repair
        # must not accept a stale version from a previously open tab.
        if panel_id not in state.store.errors or "if-match" in request.headers:
            check_version(request, panel_id)
        previous = state.store.revision
        state.store.save(panel_id, panel)
        saved = state.store.get(panel_id)
        last_save.pop(panel_id, None)
        save_id = request.headers.get("x-save-id", "")
        if saved and re.fullmatch(r"[0-9a-f]{32}", save_id):
            last_save[panel_id] = (f'"save-{save_id}"', saved.version)
        await state.publish_panels()
        if saved is None:
            raise HTTPException(status_code=500, detail="panel_unavailable")
        said = advice(panel, state.voice.knows())
        return JSONResponse(
            {
                "ok": True,
                "voice": said,
                "version": saved.version,
                "previous_revision": previous,
                **choices_reply(),
            }
        )

    @app.delete("/api/panels/{panel_id}", dependencies=[Depends(editing)])
    async def delete_panel(panel_id: str, request: Request) -> dict:
        if state.store.get(panel_id) is None:
            raise HTTPException(status_code=404)
        check_version(request, panel_id)
        if not state.store.delete(panel_id):
            raise HTTPException(status_code=404)
        last_save.pop(panel_id, None)
        await state.publish_panels()
        return {"ok": True, "revision": state.store.revision}

    @app.post("/api/panels/{panel_id}/images", status_code=201)
    async def upload_image(panel_id: str, request: Request) -> Response:
        """The body is the picture itself. The page shrinks it before sending."""
        data = await body_within(request, MAX_IMAGE_BYTES)
        if data is None:
            return JSONResponse({"error": "too_large"}, status_code=413)
        try:
            async with panel_writes:
                name = state.store.add_image(panel_id, data)
        except KeyError:
            raise HTTPException(status_code=404) from None
        except ImageError as exc:
            status = 413 if str(exc) == "too_large" else 415
            return JSONResponse({"error": str(exc)}, status_code=status)
        return JSONResponse({"name": name}, status_code=201)

    # -- sets: a game as a file to share ------------------------------------------

    @app.get("/api/panels/{panel_id}/export")
    async def export_set(panel_id: str, language: str | None = LANGUAGE) -> Response:
        """The game as a zip. ``language`` is what its texts are written in."""
        loaded = state.store.get(panel_id)
        if loaded is None:
            raise HTTPException(status_code=404)
        # In a thread, like the import below: the phones are served by the same loop.
        return Response(
            await asyncio.to_thread(pack_set, loaded, language),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{panel_id}.zip"'},
        )

    @app.post("/api/sets", status_code=201)
    async def import_set(
        request: Request,
        languages: str | None = LANGUAGES,
        same_name: str = SAME_NAME,
        macros: str = MACROS,
        target: str | None = None,
    ) -> Response:
        """The body is the zip of a set. It becomes a game in the first of
        ``languages`` the set has. When a game of that name is here already,
        the reply is 409 with that game, and the page sends the file again
        with ``same_name`` set to "replace" and the returned target, or "add"."""
        data = await body_within(request, MAX_SET_BYTES)
        if data is None:
            return JSONResponse({"error": "the file is too large"}, status_code=413)
        return await install(data, languages, same_name, macros, target)

    async def install(
        data: bytes, languages: str | None, same_name: str, macros: str, target: str | None
    ) -> Response:
        """Makes a game of the zip of a set, whether a file or the catalogue gave it."""
        wanted = languages.split(",") if languages else []
        try:
            # Unpacking takes a while for a large set; a thread keeps the phones served.
            async with panel_writes:
                panel_id = await asyncio.to_thread(
                    state.store.import_set,
                    data,
                    *wanted,
                    same_name=same_name,
                    target=target,
                    macros=macros == "allow",
                )
        except HasMacros as found:
            # The PC changes nothing: the page asks whether the macros are welcome.
            asked = {"error": "macros", "count": found.count, "window": found.window}
            return JSONResponse(asked, status_code=409)
        except SameName as twin:
            found = {
                "error": "same_name",
                "id": twin.panel_id,
                "name": twin.name,
                "target": twin.target,
            }
            return JSONResponse(found, status_code=409)
        except TargetChanged:
            return JSONResponse({"error": "target_changed"}, status_code=409)
        except NewerFormat:
            # Not a reason in words, like the others: the page says it in its language.
            return JSONResponse({"error": "newer_version"}, status_code=422)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)
        except OSError as exc:
            log.exception("Could not write the imported set")
            reason = exc.strerror or str(exc)
            return JSONResponse({"error": f"the game was not written: {reason}"}, status_code=500)
        await state.publish_panels()
        return JSONResponse({"id": panel_id, **panels_reply()}, status_code=201)

    # -- the catalogue: sets the PC takes from GitHub -----------------------------
    # Both requests are POST. The PC asks GitHub only when the user asks for it
    # in the editor, and a page of another site cannot have a POST done here
    # (see local_only), as it could a GET.

    async def from_github(ask):
        """What ``ask`` brings from the catalogue, or the reply that says why
        there is nothing: not a reason in words, the page says it in its language."""
        try:
            # A thread the program does not wait for when it quits.
            return await in_daemon_thread(ask)
        except NewerList:
            return JSONResponse({"error": "newer_list"}, status_code=502)
        except Changed as exc:
            # For a minute while the catalogue is updated; for longer, it is broken.
            log.warning("The catalogue of sets does not agree with itself: %s", exc)
            return JSONResponse({"error": "changed"}, status_code=502)
        except ValueError as exc:
            log.warning("The list of sets could not be read: %s", exc)
            return JSONResponse({"error": "bad_list"}, status_code=502)
        except NoCatalogue:
            return JSONResponse({"error": "test_mode"}, status_code=502)
        except OSError as exc:
            log.info("The catalogue of sets did not answer: %s", exc)
            return JSONResponse({"error": "offline"}, status_code=502)

    def for_page(one: ListedSet) -> dict:
        cover = None
        if one.cover:
            kind = image_extension(base64.b64decode(one.cover))
            cover = f"data:image/{'jpeg' if kind == 'jpg' else kind};base64,{one.cover}"
        return {
            "name": one.name,
            "language": one.language,
            "texts": {language: texts.model_dump() for language, texts in one.texts.items()},
            "cover": cover,
            "window": one.window,
            "buttons": one.buttons,
            "macros": one.macros,
            "size": one.size,
            # The page gives it back when it asks for the set: see ``sha256`` there.
            "sha256": one.sha256,
            "needs": one.needs,
            # A set of a newer format is shown with the version it asks for.
            "readable": one.format <= FORMAT,
        }

    @app.post("/api/catalogue")
    async def show_catalogue() -> Response:
        """The sets of the catalogue, as GitHub has them now."""
        found = await from_github(lambda: fetch_list(state.download))
        if isinstance(found, Response):
            return found
        return JSONResponse({"sets": [for_page(one) for one in found.sets]})

    @app.post("/api/catalogue/{name}", status_code=201)
    async def install_from_catalogue(
        name: str = SET,
        sha256: str = SHOWN,
        languages: str | None = LANGUAGES,
        same_name: str = SAME_NAME,
        macros: str = MACROS,
        target: str | None = None,
    ) -> Response:
        """Takes a set of the catalogue and makes a game of it, with the same
        questions as a file: see ``import_set``. The list is asked for anew, so
        the zip is checked against what the catalogue says now.

        ``sha256`` is the sum of the set the page showed. The set is installed
        only while the catalogue still has that very one: what the user chose,
        and what a question about macros was answered for, is what is installed."""
        found = await from_github(lambda: fetch_list(state.download))
        if isinstance(found, Response):
            return found
        one = next((listed for listed in found.sets if listed.name == name), None)
        if one is None:
            return JSONResponse({"error": "unknown_set"}, status_code=404)
        if one.sha256 != sha256:  # the catalogue has another set of this name now
            log.warning("The set %s of the catalogue is not the one the page showed", name)
            return JSONResponse({"error": "changed"}, status_code=502)
        if one.format > FORMAT:  # not downloaded: this program could not read it
            return JSONResponse({"error": "newer_version", "needs": one.needs}, status_code=422)
        # ponytail: an answer to "replace or add?" or to the question about macros
        # downloads the zip once more. A set is small; keep it between the two
        # requests if sets grow.
        data = await from_github(lambda: fetch_set(state.download, one))
        if isinstance(data, Response):
            return data
        return await install(data, languages, same_name, macros, target)

    def autostart() -> bool | None:
        """Whether Windows starts the program at sign-in. None: this copy
        cannot be started so, and the page does not offer it."""
        return state.autostart.enabled() if state.autostart.supported else None

    def settings_reply() -> dict:
        return {
            "language": state.user.language,
            "check_updates": state.user.check_updates,
            "autostart": autostart(),
            "voice": state.user.voice,
            "voice_key": state.user.voice_key,
            "voice_microphone": state.user.voice_microphone or "",
            "voice_reply": state.user.voice_reply,
            "voice_speaker": state.user.voice_speaker or "",
        }

    @app.get("/api/voice")
    async def voice() -> dict:
        """What the settings of the voice offer, and what the voice does now."""
        found = await asyncio.to_thread(microphones)
        # "engine": whether this copy of the program can hear at all.
        ready = await asyncio.to_thread(engine_ready)
        return {
            "keys": list(KEYS),
            "microphones": found,
            # What the answer can sound through.
            "speakers": [name for name in outputs() if name],
            "engine": ready,
            **state.voice.status(),
        }

    @app.post("/api/voice/model")
    async def fetch_voice_model() -> dict:
        """Starts fetching the model of the engine; the status tells how it goes."""
        state.voice.fetch()
        return state.voice.status()

    # The check of a command: it is said several times, and the page shows
    # how it was heard. Nothing is pressed meanwhile (see ``Voice.check``).

    @app.get("/api/voice/check")
    async def voice_check() -> dict:
        status = state.voice.check_status()
        return status | {"tries": [_with_what_it_does(one) for one in status["tries"]]}

    def _with_what_it_does(tried: dict) -> dict:
        """A try that was heard as a toggle with a command for on or for off,
        with what the phrase that was heard does: so the page tells "turn on"
        heard for "turn off" from a try that went well. The commands may have
        been changed since the try: a phrase the toggle has no more is not
        taken for another, and the try is left as it is."""
        loaded = state.store.get(tried["button"][0]) if tried["button"] else None
        button = loaded.panel.button(tried["button"][1]) if loaded else None
        if button is None or not (button.voice_on or button.voice_off):
            return tried
        if tried["text"] not in spoken(button):
            return tried
        does = {True: "on", False: "off", None: "switch"}[wanted(button, tried["text"])]
        return tried | {"phrase": tried["text"], "does": does}

    @app.post("/api/voice/check")
    async def begin_voice_check(body: Checked) -> dict:
        loaded = state.store.get(body.panel)
        if loaded is None or loaded.panel.button(body.button) is None:
            raise HTTPException(status_code=404, detail="unknown_button")
        state.voice.check((body.panel, body.button))
        return state.voice.check_status()

    @app.delete("/api/voice/check")
    async def end_voice_check() -> dict:
        state.voice.check(None)
        return state.voice.check_status()

    @app.get("/api/voice/check/{number}.wav")
    async def voice_check_sound(number: int) -> Response:
        """What the microphone heard in a try. It is kept in memory only, and
        only while the check goes on."""
        sound = state.voice.sound(number)
        if sound is None:
            raise HTTPException(status_code=404, detail="unknown_try")
        return Response(
            as_wav(sound), media_type="audio/wav", headers={"Cache-Control": "no-store"}
        )

    @app.get("/api/settings")
    async def get_settings() -> dict:
        return settings_reply()

    @app.put("/api/settings")
    async def put_settings(body: SettingsChoice) -> Response:
        if body.autostart is not None:
            try:
                state.autostart.set(body.autostart)
            except OSError as exc:
                log.exception("Windows did not take the start of the program at sign-in")
                reason = exc.strerror or str(exc)
                return JSONResponse({"error": f"Windows refused: {reason}"}, status_code=500)
        # Only these two of the file are the page's to change; the rest stays.
        before = state.user
        ours = body.model_dump(exclude_none=True, exclude={"autostart"})
        if not ours:
            # Nothing of the file changes: it is not written, and a file that
            # cannot be written does not undo what Windows already took.
            return JSONResponse(settings_reply())
        for device in ("voice_microphone", "voice_speaker"):
            if device in ours:
                ours[device] = ours[device] or None
        chosen = before.model_copy(update=ours)
        # Written first: a choice that could not be saved is not acted upon.
        save_user_settings(settings.user_settings_path, chosen)
        state.user = chosen
        if body.language is not None:
            await state.hub.set_language(state.user.forced_language)
        if not state.user.check_updates:
            state.update = None  # the notice goes away with the check
        elif not before.check_updates:
            # Turned on: the program asks now. The page does not wait for GitHub.
            state.check_now.set()
        # The key, and how the program answers and through what, are asked
        # about every time: only these two start the listening anew.
        if ours.keys() & {"voice", "voice_microphone"}:
            # Not in the loop: it waits for the thread that listened before.
            await asyncio.to_thread(state.voice.apply)
        return JSONResponse(settings_reply())

    @app.get("/panel-files/{panel_id}/{name}")
    async def panel_file(panel_id: str, name: str) -> FileResponse:
        loaded = state.store.get(panel_id)
        path = loaded.image_path(name, used_only=False) if loaded else None
        if path is None:
            raise HTTPException(status_code=404)
        return FileResponse(path, headers={"Cache-Control": "no-cache"})

    @app.post("/api/open-panels-folder")
    async def open_panels_folder() -> dict:
        if sys.platform != "win32":
            return {"ok": False, "path": str(state.store.root)}
        os.startfile(state.store.root)  # noqa: S606 - opens Explorer on the user's own folder
        return {"ok": True, "path": str(state.store.root)}

    @app.post("/api/release-keys")
    async def release_keys() -> dict:
        # A macro that runs would press its next keys a moment later.
        state.hub.stop_macros()
        for conn in list(state.hub.connections.values()):
            conn.held.clear()
        try:
            state.controller.release_all()
        except InputError:
            log.exception("Could not release every key")
            return {"ok": False}
        return {"ok": True}

    @app.post("/api/quit")
    async def quit_program() -> dict:
        if state.stop is None:
            return {"ok": False}
        state.stop()
        return {"ok": True}

    app.mount("/shared", StaticFiles(directory=web_dir("shared")), name="shared")
    app.mount("/", StaticFiles(directory=web_dir("editor"), html=True), name="editor")
    return app
