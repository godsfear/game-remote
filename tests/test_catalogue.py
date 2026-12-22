"""The PC takes the list of the catalogue of sets and a set from it."""

import hashlib
import http.client
import importlib.util
import io
import json
import urllib.error
from pathlib import Path

import pytest
import truststore
from conftest import panel_headers
from fastapi.testclient import TestClient

from game_remote import catalogue
from game_remote.catalogue import LIST_FORMAT, Changed, NewerList, fetch_list, fetch_set, read_list
from game_remote.panels import FORMAT
from game_remote.server.editor import create_editor_app

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_sets", ROOT / "tools" / "build_sets.py")
build_sets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_sets)

EDITOR = "http://127.0.0.1:8730"
ORIGIN = {"origin": EDITOR}


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> dict[str, bytes]:
    """The files of the catalogue as the workflow puts them out: the real sets."""
    out = tmp_path_factory.mktemp("catalogue")
    assert build_sets.main([str(out)]) == 0
    return {path.name: path.read_bytes() for path in out.iterdir()}


@pytest.fixture
def shelf(built, state):
    """GitHub with the catalogue on it: the files, to change in a test, and
    what was asked of it."""
    files, asked = dict(built), []

    def download(name: str, limit: int) -> bytes:
        asked.append(name)
        if name not in files:
            raise FileNotFoundError(name)
        return files[name][: limit + 1]

    state.download = download
    return files, asked


@pytest.fixture
def client(state):
    return TestClient(create_editor_app(state), base_url=EDITOR)


def x4(files: dict, **more: str) -> str:
    """The address that installs the X4 set the shelf has now, as the page asks for it."""
    query = {"sha256": hashlib.sha256(files["x4-foundations.zip"]).hexdigest(), **more}
    return "/api/catalogue/x4-foundations?" + "&".join(f"{k}={v}" for k, v in query.items())


def changed_list(files: dict, change) -> None:
    """Rewrites the list on the shelf: ``change`` gets it as it was parsed."""
    listed = json.loads(files["sets.json"])
    change(listed)
    files["sets.json"] = json.dumps(listed).encode("utf-8")


def test_a_file_of_the_catalogue_is_asked_from_its_own_address(monkeypatch):
    asked = []

    def urlopen(request, timeout, context):
        # Windows itself checks the certificate: it has every root, Python may not.
        assert isinstance(context, truststore.SSLContext)
        asked.append(request)
        return io.BytesIO(b"0123456789")

    monkeypatch.setattr(catalogue.urllib.request, "urlopen", urlopen)
    # Of a file that is larger than it may be, a byte more than the limit: enough to see it.
    assert catalogue.download("elite.zip", 4) == b"01234"
    assert asked[0].full_url == catalogue.ADDRESS + "elite.zip"
    assert asked[0].full_url.startswith("https://github.com/godsfear/game-remote/releases/")
    # The request names the program and nothing of the user.
    assert asked[0].header_items() == [("User-agent", f"GameRemote/{catalogue.__version__}")]

    def refused(request, timeout, context):
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", None, None)

    monkeypatch.setattr(catalogue.urllib.request, "urlopen", refused)
    with pytest.raises(OSError):
        catalogue.download("sets.json", 100)

    class Broken:
        """A reply that ends in the middle of the file."""

        def __enter__(self):
            return self

        def __exit__(self, *error):
            return False

        def read(self, size):
            raise http.client.IncompleteRead(b"01234", 5)

    monkeypatch.setattr(catalogue.urllib.request, "urlopen", lambda *a, **k: Broken())
    with pytest.raises(OSError):  # no answer, like no network: not a fault of the program
        catalogue.download("elite.zip", 100)


def test_the_list_is_read_strictly_and_a_newer_one_asks_for_an_update(built):
    listed = read_list(built["sets.json"])
    assert [one.name for one in listed.sets] == ["star-citizen", "x4-foundations"]
    newer = json.loads(built["sets.json"]) | {"format": LIST_FORMAT + 1, "news": "whatever"}
    with pytest.raises(NewerList):
        read_list(json.dumps(newer).encode())
    for wrong in (b"<html>not found</html>", b"[]", b'{"sets": []}', b'{"format": "1"}', b"\xff"):
        with pytest.raises(ValueError) as failure:
            read_list(wrong)
        assert not isinstance(failure.value, NewerList)


def test_a_set_is_taken_only_when_it_is_the_one_the_list_names(built):
    one = read_list(built["sets.json"]).sets[1]
    data = built["x4-foundations.zip"]
    assert fetch_set(lambda name, limit: data[: limit + 1], one) == data
    assert fetch_list(lambda name, limit: built[name]).sets[1] == one
    for other in (data + b"\x00", data[:-1], data[:-1] + bytes([data[-1] ^ 1]), b""):
        with pytest.raises(Changed):
            fetch_set(lambda name, limit, other=other: other[: limit + 1], one)


def test_the_editor_shows_the_catalogue(client, shelf):
    files, asked = shelf
    # A page of another site cannot make the PC ask GitHub.
    assert client.post("/api/catalogue").status_code == 403
    # Nor is there anything to GET, which such a page could have done.
    assert client.get("/api/catalogue").status_code == 404 and asked == []

    reply = client.post("/api/catalogue", headers=ORIGIN)
    assert reply.status_code == 200 and asked == ["sets.json"]
    star, x4 = reply.json()["sets"]
    assert (x4["name"], x4["language"], x4["window"]) == ("x4-foundations", "en", "X4.exe")
    assert (x4["buttons"], x4["macros"], x4["readable"]) == (18, 0, True)
    assert x4["size"] == len(files["x4-foundations.zip"]) and x4["needs"] == "0.16.0"
    assert x4["sha256"] == hashlib.sha256(files["x4-foundations.zip"]).hexdigest()
    assert x4["texts"]["ru"]["about"].startswith("Полёт, меню и камера")
    assert x4["cover"].startswith("data:image/jpeg;base64,")
    assert star["texts"]["en"]["name"] == "Star Citizen"
    # A set of a format this program does not read is shown, and marked.
    changed_list(files, lambda listed: listed["sets"][1].update(format=FORMAT + 1, needs="9.0.0"))
    newer = client.post("/api/catalogue", headers=ORIGIN).json()["sets"][1]
    assert (newer["readable"], newer["needs"]) == (False, "9.0.0")


def test_catalogue_replacement_cannot_follow_a_switch_in_another_tab(client, shelf, state):
    files, _ = shelf
    original = client.post(x4(files), headers=ORIGIN).json()["id"]
    copy = client.post(x4(files, same_name="add"), headers=ORIGIN).json()["id"]
    shown = client.post(x4(files), headers=ORIGIN).json()
    assert shown["id"] == original
    client.post(f"/api/panels/{copy}/activate", headers=panel_headers(client, copy))
    stale = client.post(x4(files, same_name="replace", target=shown["target"]), headers=ORIGIN)
    assert stale.status_code == 409 and stale.json()["error"] == "target_changed"
    assert state.store.active(copy) and not list(state.store.trash.glob("*"))
    current = client.post(x4(files), headers=ORIGIN).json()
    assert current["id"] == copy
    result = client.post(x4(files, same_name="replace", target=current["target"]), headers=ORIGIN)
    assert result.status_code == 201 and result.json()["id"] == copy


def test_a_set_of_the_catalogue_becomes_a_game(client, shelf, state):
    files, asked = shelf
    assert "x4-foundations" not in state.store.panels
    reply = client.post(x4(files, languages="ru,en"), headers=ORIGIN)
    assert reply.status_code == 201 and reply.json()["id"] == "x4-foundations"
    assert asked == ["sets.json", "x4-foundations.zip"]
    game = state.store.panels["x4-foundations"].panel
    assert game.name == "X4: Foundations" and game.buttons[0].label == "Карта"
    assert game.about.startswith("Полёт, меню и камера")
    # The same questions as for a file: a game of that name is here already.
    again = client.post(x4(files), headers=ORIGIN)
    assert again.status_code == 409 and again.json()["error"] == "same_name"
    added = client.post(x4(files, same_name="add"), headers=ORIGIN)
    assert added.status_code == 201 and added.json()["id"] != "x4-foundations"

    shown = "?sha256=" + "0" * 64
    assert client.post("/api/catalogue/elite" + shown, headers=ORIGIN).status_code == 404
    # Without the sum of what was shown nothing is installed.
    assert client.post("/api/catalogue/x4-foundations", headers=ORIGIN).status_code == 422
    # A name that is no name of a set never reaches GitHub.
    asked.clear()
    assert client.post("/api/catalogue/x4_foundations" + shown, headers=ORIGIN).status_code == 422
    long = "/api/catalogue/" + "a" * 41 + shown
    assert client.post(long, headers=ORIGIN).status_code == 422
    assert client.post(x4(files)).status_code == 403 and asked == []


def test_a_set_that_is_not_what_the_list_says_is_not_installed(client, shelf, state, caplog):
    files, asked = shelf
    shown = x4(files)
    files["x4-foundations.zip"] += b"\x00"
    reply = client.post(shown, headers=ORIGIN)
    # The catalogue is being updated: the page says to try again.
    assert (reply.status_code, reply.json()) == (502, {"error": "changed"})
    assert "x4-foundations" not in state.store.panels
    # The log says which set: a catalogue that stays so is broken, and this is how it is seen.
    assert "x4-foundations.zip is not the set the list names" in caplog.text
    # A set of a newer format is not even downloaded.
    asked.clear()
    changed_list(files, lambda listed: listed["sets"][1].update(format=FORMAT + 1, needs="9.0.0"))
    reply = client.post(shown, headers=ORIGIN)
    assert (reply.status_code, reply.json()) == (422, {"error": "newer_version", "needs": "9.0.0"})
    assert asked == ["sets.json"]


def test_what_is_installed_is_the_set_that_was_shown(client, shelf, state, built, caplog):
    """A question, about a game of the same name or about macros, is answered
    with one more request. The catalogue may have changed meanwhile: the set
    the answer was given for is the only one it installs."""
    files, asked = shelf
    shown = x4(files, same_name="add")
    # The catalogue is updated: another set has the name now, list and zip agree.
    newer = files["x4-foundations.zip"] + b"\x00"
    files["x4-foundations.zip"] = newer
    changed_list(
        files,
        lambda listed: listed["sets"][1].update(
            size=len(newer), sha256=hashlib.sha256(newer).hexdigest()
        ),
    )
    reply = client.post(shown, headers=ORIGIN)
    assert (reply.status_code, reply.json()) == (502, {"error": "changed"})
    assert "x4-foundations of the catalogue is not the one the page showed" in caplog.text
    # It is not even downloaded, and nothing is installed.
    assert asked == ["sets.json"] and "x4-foundations" not in state.store.panels


@pytest.mark.parametrize(
    ("listed", "error"),
    [
        (None, "offline"),
        (b"<html>rate limit</html>", "bad_list"),
        (b'{"format": 1, "sets": [{"name": "elite"}]}', "bad_list"),
        (b'{"format": 2, "sets": "something new"}', "newer_list"),
    ],
)
def test_a_catalogue_that_cannot_be_read_says_why(client, shelf, state, built, listed, error):
    files, _ = shelf
    if listed is None:
        del files["sets.json"]
    else:
        files["sets.json"] = listed
    before = set(state.store.panels)
    for address in ("/api/catalogue", x4(built)):
        reply = client.post(address, headers=ORIGIN)
        assert (reply.status_code, reply.json()) == (502, {"error": error})
    assert set(state.store.panels) == before


def test_in_test_mode_the_catalogue_is_a_folder_of_the_data(state, client, built, tmp_path):
    """Test mode stays on the PC: nothing is asked outside it."""
    with pytest.raises(OSError):
        state.download("sets.json", 100)
    # The page is told so, and does not blame GitHub, which was not asked.
    reply = client.post("/api/catalogue", headers=ORIGIN)
    assert (reply.status_code, reply.json()) == (502, {"error": "test_mode"})
    (tmp_path / "catalogue").mkdir()
    (tmp_path / "catalogue" / "sets.json").write_bytes(built["sets.json"])
    assert state.download("sets.json", 9) == built["sets.json"][:10]
    assert fetch_list(state.download).sets[0].name == "star-citizen"
    # A folder without a file in it is a catalogue that does not answer.
    (tmp_path / "catalogue" / "sets.json").unlink()
    reply = client.post("/api/catalogue", headers=ORIGIN)
    assert (reply.status_code, reply.json()) == (502, {"error": "offline"})
