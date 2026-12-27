"""The running dashboard against foreign names and websites, odd addresses, uploads and messages.

The real server is started with the project's own settings and the address that README.md gives,
and gets real requests. Everything that a page shows goes through one data connection (a
WebSocket), and that is what the tests on host names and origins are about. Plain requests are
another matter: they also answer under a foreign host name (finding C2-06). The tests show that
these answers hold no result, repeat no foreign name and do not give away the address of the
download. Who knows that address gets the file, with the grouped answers. No test asks for more.

The tests run against three servers: the dashboard by itself, with the start file for hosting, and
with that file and the settings that Streamlit Community Cloud forces on every app. Only the start
file keeps other websites from showing the dashboard in a frame. All of this is on this computer:
the real host and its proxy are not tested here.

Known advisories and secrets in the files are not checked here. That is done before a release.
"""

import contextlib
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
import pyarrow as pa
import pytest
import streamlit
from streamlit.proto.BackMsg_pb2 import BackMsg
from streamlit.proto.ForwardMsg_pb2 import ForwardMsg
from streamlit.web.server.starlette.starlette_app_utils import generate_xsrf_token_string
from websockets.sync.client import connect

from nightowl import dashboard_views as views
from nightowl.config import OUTPUT_DIR, PROJECT_ROOT
from nightowl.dashboard import DAY, METRICS, Choice

LOCAL = "127.0.0.1"
HOSTED_NAME = "zippto-night-owl-deekshith.streamlit.app"
SECONDS = 60  # far longer than any step takes; only a hang reaches it
# The server keeps a connection to the test run, and ends with it, even if that is killed. To judge
# a foreign website, Streamlit would ask Amazon for the public address of this computer.
START = """
import os, socket, sys, threading
from streamlit import net_util
from streamlit.web.cli import main

tests = socket.create_connection(("127.0.0.1", int(sys.argv[1])))
def end_with_the_tests():
    try:
        tests.recv(1)
    finally:
        os._exit(0)

threading.Thread(target=end_with_the_tests, daemon=True).start()
net_util.get_external_ip = lambda: None
sys.argv = ["streamlit", *sys.argv[2:]]
main()
"""
# What Streamlit Community Cloud sets for every app, whatever .streamlit/config.toml says:
# https://docs.streamlit.io/deploy/streamlit-community-cloud/status
FORCED = {
    "client.showErrorDetails": "false",
    "runner.fastReruns": "true",
    "server.runOnSave": "true",
    "server.enableXsrfProtection": "false",
    "browser.gatherUsageStats": "true",
}
# The file to start, and settings that come before those of the project.
SERVERS = {
    "app": ("streamlit_app.py", {}),
    "start-file": ("hosted_app.py", {}),
    "start-file-as-hosted": ("hosted_app.py", FORCED),
}


# --- The server, and a visitor without a browser ---------------------------------------------


@contextlib.contextmanager
def running(log: Path, name: str = "app"):
    """The dashboard on a free port. It is always stopped, also after a failed test."""
    file, forced = SERVERS[name]
    with socket.create_server((LOCAL, 0)) as free:
        port = free.getsockname()[1]
    options = {"server.port": port, "server.headless": "true", "server.fileWatcherType": "none"}
    options |= {"server.address": "localhost", **forced}  # the address as in README.md
    flags = [part for name, value in options.items() for part in (f"--{name}", str(value))]
    # Variables of this computer would come before the settings of the project.
    env = {name: value for name, value in os.environ.items() if not name.startswith("STREAMLIT_")}
    with log.open("wb") as output, socket.create_server((LOCAL, 0)) as tests:
        python = [sys.executable, "-B", "-c", START, str(tests.getsockname()[1])]
        process = subprocess.Popen(
            [*python, "run", file, *flags],
            cwd=PROJECT_ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
        )
        try:
            wait_until_ready(process, port, log)
            yield port
        finally:
            tests.close()  # so the server ends by itself, and with it the process that we started
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(SECONDS)
            process.kill()  # does nothing to a process that has finished
            process.wait()


def wait_until_ready(process: subprocess.Popen, port: int, log: Path) -> None:
    deadline = time.monotonic() + SECONDS
    while True:
        assert process.poll() is None, log.read_text("utf-8", errors="replace")
        with contextlib.suppress(OSError):
            if ask(port, "/_stcore/health") == (200, b"ok"):
                return
        assert time.monotonic() < deadline, "the server did not start"
        time.sleep(0.1)


@pytest.fixture(scope="module", params=SERVERS)
def server(request, tmp_path_factory):
    """The name of the server and its port."""
    with running(tmp_path_factory.mktemp("server") / "log.txt", request.param) as number:
        yield request.param, number


@pytest.fixture(scope="module")
def port(server):
    return server[1]


def ask(port: int, path: str, method="GET", body=None, headers=None) -> tuple[int, bytes]:
    """Status and content. The path is sent as it is: many tools would tidy up `../` first."""
    connection = http.client.HTTPConnection(LOCAL, port, timeout=SECONDS)
    with contextlib.closing(connection):
        connection.request(method, path, body, headers or {})
        answer = connection.getresponse()
        return answer.status, answer.read()


def knock(port: int, host: str | None, origin: str) -> int:
    """Ask for the data connection, as a browser does. 101 means that it is open."""
    lines = [
        "GET /_stcore/stream HTTP/1.1",
        *([] if host is None else [f"Host: {host}"]),
        f"Origin: {origin}",
        "Upgrade: websocket",
        "Connection: Upgrade",
        "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==",
        "Sec-WebSocket-Version: 13",
        "Sec-WebSocket-Protocol: streamlit",
    ]
    with socket.create_connection((LOCAL, port), SECONDS) as connection:
        connection.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        return int(connection.makefile("rb").readline().split()[1])


@dataclass
class Shown:
    """What one run of a page sent to the browser."""

    session: str = ""
    page: str = ""
    widgets: dict[str, str] = field(default_factory=dict)  # their IDs by label
    texts: list[str] = field(default_factory=list)
    errors: list = field(default_factory=list)
    tables: list[pd.DataFrame] = field(default_factory=list)
    raw: bytes = b""


def visitor(port: int):
    address = f"{LOCAL}:{port}"
    return connect(
        f"ws://{address}/_stcore/stream",
        origin=f"http://{address}",
        subprotocols=["streamlit"],
        max_size=None,
    )


def explore(connection, before: Shown | None = None, label="", kind="", value=None) -> Shown:
    """Open the page Explore, or change one filter on it by a message like that of a browser."""
    message = BackMsg()
    if before is None:
        message.rerun_script.page_name = "explore"
    else:
        message.rerun_script.page_script_hash = before.page
        state = message.rerun_script.widget_states.widgets.add(id=before.widgets[label])
        if kind == LIST:
            state.string_array_value.SetInParent()  # an empty list is a value too
            state.string_array_value.data.extend(value)
        else:
            setattr(state, kind, value)
    return send(connection, message)


def send(connection, message: BackMsg) -> Shown:
    """Send one message, and collect everything until the page is complete."""
    connection.send(message.SerializeToString())
    shown = Shown()
    while True:
        part = connection.recv(timeout=SECONDS)
        shown.raw += part
        answer = ForwardMsg.FromString(part)
        about = answer.WhichOneof("type")
        if about == "script_finished":
            return shown
        if about == "new_session":
            shown.session = answer.new_session.initialize.session_id
        elif about == "navigation":
            shown.page = answer.navigation.page_script_hash
        elif about == "delta" and answer.delta.WhichOneof("type") == "new_element":
            note(shown, answer.delta.new_element)


def note(shown: Shown, element) -> None:
    kind = element.WhichOneof("type")
    content = getattr(element, kind)
    if kind in ("heading", "markdown"):
        shown.texts.append(content.body)
    elif kind == "exception":
        shown.errors.append(content)
    elif kind == "table":
        shown.tables.append(pa.ipc.open_stream(content.arrow_data.data).read_pandas())
    elif kind in ("selectbox", "slider", "button_group"):
        shown.widgets[content.label] = content.id


# --- Who gets the data connection ------------------------------------------------------------


@pytest.mark.parametrize(
    "host", ["localhost:{port}", "127.0.0.1:{port}", "LOCALHOST", "localhost."]
)
def test_the_names_of_this_computer_get_the_data_connection(port, host):
    host = host.format(port=port)
    assert knock(port, host, f"http://{host}") == 101


@pytest.mark.parametrize(
    "host",
    [
        "evil.example:{port}",
        "localhost.evil.example",
        "evil-localhost",
        "localhost@evil.example",
        "evil.example@localhost",
        "localhost:not-a-port",
        "0.0.0.0",
        "",
    ],
)
def test_a_foreign_or_odd_host_name_gets_no_data_connection(port, host):
    """The origin names the same host, so nothing but the check of the host name can refuse it."""
    host = host.format(port=port)
    assert knock(port, host, f"http://{host}") == 403


def test_a_request_without_a_host_name_gets_no_data_connection(port):
    assert knock(port, None, "http://localhost") == 400


def test_the_hosted_name_gets_the_data_connection_for_its_own_website_only(port):
    assert knock(port, HOSTED_NAME, f"https://{HOSTED_NAME}") == 101
    for foreign in ("evil.example", "another-app.streamlit.app", f"{HOSTED_NAME}.evil.example"):
        assert knock(port, HOSTED_NAME, f"https://{foreign}") == 403
        assert knock(port, foreign, f"https://{foreign}") == 403


@pytest.mark.parametrize("origin", ["http://evil.example", "http://localhost.evil.example", "null"])
def test_a_foreign_website_gets_no_data_connection(port, origin):
    """The host name is right, so nothing but the check of the origin can refuse it."""
    host = f"localhost:{port}"
    assert knock(port, host, f"http://{host}") == 101
    assert knock(port, host, origin) == 403


def test_the_server_listens_on_one_address_of_this_computer_only(port):
    """127.0.0.2 is this computer too. A server that is open to the network answers there."""
    socket.create_connection((LOCAL, port), SECONDS).close()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.2", port), 5).close()


# --- Addresses -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "/outputs/answers.json",
        "/.streamlit/config.toml",
        # One folder above the files of the web page lies config.py of Streamlit. With the checks
        # of Streamlit switched off, five of these gave that file.
        "/../config.py",
        "/static/../../config.py",
        "/%2e%2e/config.py",
        "/..%2fconfig.py",
        "/..%5cconfig.py",
        "/%252e%252e%252fconfig.py",
        "/media/..%2f..%2fconfig.py",
        "/{absolute}",
        "/static/{absolute}",
        "//evil.example/share/config.py",
    ],
)
def test_no_address_gives_a_file_of_this_computer(port, path):
    """A page that does not exist also answers with 200, so the content has to be compared."""
    package = Path(streamlit.__file__).parent
    above = package / "config.py"
    _, start_page = ask(port, "/")
    script = re.search(rb'src="\.(/static/js/[^"]+)"', start_page)[1].decode()
    assert ask(port, script) == (200, (package / f"static{script}").read_bytes())  # files do come
    answer = ask(port, path.format(absolute=above.as_posix()))
    assert answer in [(200, start_page), (400, b"Bad Request"), (404, b"Not Found")]
    assert start_page not in (above.read_bytes(), b"")


# --- Plain requests under a foreign host name ------------------------------------------------

FOREIGN = "evil.example"
START_PAGE = Path(streamlit.__file__).parent / "static/index.html"
# With the status under the right name, which proves that the request arrives where it should.
PLAIN = [
    ("GET", "/", 200),
    ("GET", "/answers", 200),
    ("GET", "/no/such/page", 200),  # also the start page
    ("GET", "/_stcore/stream", 200),  # the address of the data connection, without asking for one
    ("GET", "/_stcore/health", 200),
    ("GET", "/_stcore/metrics", 200),
    ("GET", "/_stcore/host-config", 200),
    ("GET", "/_stcore/agent/openapi.json", 200),
    ("GET", "/media/", 404),
    ("GET", "/media/unknown.csv", 404),
    ("OPTIONS", "/_stcore/upload_file/a/b", 204),
    ("PUT", "/_stcore/upload_file/a/b", 403),
    ("DELETE", "/_stcore/upload_file/a/b", 403),
    ("GET", "/component/unknown/index.html", 404),
    ("GET", "/_stcore/bidi-components/unknown/index.js", 404),
]
# Without the token against foreign requests, which Community Cloud switches off, these two get
# further. There is still no file that they could change.
AS_HOSTED = {("PUT", "/_stcore/upload_file/a/b"): 400, ("DELETE", "/_stcore/upload_file/a/b"): 204}
REDIRECTS = [
    ("GET", "/answers/?week=1", 301),
    ("GET", "/_stcore/health/", 301),
    ("POST", "/_stcore/agent/mcp/", 308),
    ("GET", "/auth/login", 302),
    ("GET", "/auth/logout", 302),
    ("GET", "/oauth2callback", 302),
]


@dataclass
class Answer:
    status: int
    headers: list[tuple[str, str]]
    content: bytes

    def header(self, name: str) -> str | None:
        return dict((key.lower(), value) for key, value in self.headers).get(name)

    def holds(self, text: str) -> bool:
        return text.encode() in self.content or text in str(self.headers)


def request(port: int, method: str, path: str, host: str, **headers: str) -> Answer:
    """Like `ask`, but under any host name and with the headers of the answer."""
    connection = http.client.HTTPConnection(LOCAL, port, timeout=SECONDS)
    with contextlib.closing(connection):
        named = {name.replace("_", "-"): value for name, value in headers.items()}
        connection.request(method, path, headers={"Host": f"{host}:{port}", **named})
        answer = connection.getresponse()
        return Answer(answer.status, answer.getheaders(), answer.read())


def under_foreign_name(port: int, method: str, path: str) -> Answer:
    """What a website gets that points its own name at this computer, or a proxy that passes it."""
    forwarded = {"X_Forwarded_Host": FOREIGN, "Forwarded": f"host={FOREIGN}"}
    return request(port, method, path, FOREIGN, **forwarded)


@pytest.fixture(scope="module")
def results() -> list[str]:
    """The 12 answers, word for word."""
    entries = json.loads((OUTPUT_DIR / "answers.json").read_text(encoding="utf-8"))["answers"]
    return [entry["answer"] for entry in entries]


@pytest.fixture(scope="module")
def download(port, results):
    """The address of the CSV file. A visitor has the page with the answers open all the time."""
    message = BackMsg()
    message.rerun_script.page_name = "answers"
    with visitor(port) as connection:
        raw = send(connection, message).raw
        # So the tests below know what they look for: the data connection does give all of it.
        assert len(results) == 12 and all(result.encode() in raw for result in results)
        [address] = set(re.findall(rb"/media/[0-9a-f]{32}\.csv", raw))
        yield address.decode()


@pytest.mark.parametrize(("method", "path", "status"), PLAIN + REDIRECTS)
def test_a_plain_request_under_a_foreign_name_shows_no_result(
    server, download, results, method, path, status
):
    """It may also be refused: that would be better, so the status is not compared."""
    name, port = server
    if name == "start-file-as-hosted":
        status = AS_HOSTED.get((method, path), status)
    assert request(port, method, path, "localhost").status == status
    answer = under_foreign_name(port, method, path)
    assert not [result for result in results if answer.holds(result)]
    assert not answer.holds(FOREIGN)


@pytest.mark.parametrize("path", ["/", "/answers", "/explore"])
def test_a_page_address_under_a_foreign_name_gives_the_empty_start_page_only(port, path):
    """Byte for byte the file that every Streamlit app has, so nothing of ours can be in it."""
    assert under_foreign_name(port, "GET", path).content == START_PAGE.read_bytes()


@pytest.mark.parametrize(("method", "path", "status"), REDIRECTS)
def test_a_redirect_stays_on_the_same_server(port, method, path, status):
    answer = under_foreign_name(port, method, path)
    assert answer.status == status
    target = urlsplit(answer.header("location"))
    assert (target.scheme, target.netloc) == ("", "") and target.path


# --- Frames on other websites ----------------------------------------------------------------


def test_only_the_start_file_forbids_frames_on_other_websites(server, download):
    """A browser obeys these headers. The host shows the app in a frame of its own address."""
    name, port = server
    expected = (None, None) if name == "app" else ("frame-ancestors 'self'", "SAMEORIGIN")
    for method, path, _ in [*PLAIN, *REDIRECTS, ("GET", download, 200)]:
        for host in ("localhost", HOSTED_NAME, FOREIGN):
            answer = request(port, method, path, host)
            found = (answer.header("content-security-policy"), answer.header("x-frame-options"))
            assert found == expected, (method, path, host)


# --- All pages -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("page", "title"),
    [
        ("", "Overview"),
        ("decision", "Decision"),
        ("economics", "Unit economics"),
        ("cities", "Cities and fee"),
        ("experiment", "Experiment"),
        ("explore", "Explore"),
        ("answers", "Official answers"),
        ("quality", "Data quality"),
        ("ai_judgment", "AI judgment"),
    ],
)
def test_every_page_opens_with_its_approved_heading(port, page, title):
    """tests/expected/ holds the full text, which tests/test_app_pages.py compares."""
    expected = PROJECT_ROOT / f"tests/expected/{page or 'overview'}.txt"
    message = BackMsg()
    message.rerun_script.page_name = page
    with visitor(port) as connection:
        shown = send(connection, message)
    assert not shown.errors
    assert shown.texts[0] == expected.read_text(encoding="utf-8").splitlines()[0]
    assert f"{title} · Zippto Night Owl".encode() in shown.raw


@pytest.mark.parametrize("origin", [f"http://{FOREIGN}", "null"])
def test_no_answer_may_be_read_by_a_foreign_website(server, download, results, origin):
    """The request comes from the browser of the user, so the host name is right.

    Without permission in the answer, the browser keeps it from the script of the other website.
    """
    name, port = server
    answers = {
        (method, path): request(port, method, path, "localhost", Origin=origin)
        for method, path, _ in [*PLAIN, ("GET", download, 200), ("OPTIONS", download, 204)]
    }
    file = answers["GET", download]
    assert file.status == 200 and file.content.count(b"\n") > 12  # there is something to protect
    assert all(result.encode() in file.content for result in results)
    allowed = {answer.header("access-control-allow-origin") for answer in answers.values()}
    itself = set() if name == "start-file-as-hosted" else {f"http://localhost:{port}"}
    assert allowed == {None} | itself  # nobody, or the dashboard itself


@pytest.mark.parametrize("host", ["localhost", FOREIGN])
def test_programs_cannot_use_the_dashboard_through_the_agent_api(port, host):
    """Streamlit has a way for programs to run an app and read it. It is off unless switched on."""
    interact = request(port, "POST", "/_stcore/agent/interact", host)
    mcp = request(port, "POST", "/_stcore/agent/mcp", host)
    about = request(port, "GET", "/_stcore/agent/openapi.json", "localhost")
    assert interact.status == 403
    assert json.loads(interact.content)["error"]["code"] == "not_available"
    assert mcp.status == 400
    assert json.loads(mcp.content)["error"]["message"].startswith("not_available: ")
    assert json.loads(about.content)["info"]["x-streamlit-agent-api"] == "disabled"


@pytest.mark.parametrize("host", ["localhost", FOREIGN])
def test_an_unknown_download_address_gives_no_file(port, download, host):
    """One wrong character is enough."""
    code = download.removeprefix("/media/").removesuffix(".csv")
    wrong = code[:-1] + ("0" if code[-1] != "0" else "1")
    assert request(port, "GET", download, "localhost").status == 200
    for path in (f"/media/{wrong}.csv", "/media/zippto_night_owl_answers.csv"):
        answer = request(port, "GET", path, host)
        assert (answer.status, answer.content) == (404, b"File not found")


def test_no_plain_answer_gives_away_the_address_of_the_download(port, download):
    """Only the data connection does, as the fixture shows."""
    code = download.removeprefix("/media/").removesuffix(".csv")
    for method, path, _ in PLAIN + REDIRECTS:
        for host in ("localhost", FOREIGN):
            assert not request(port, method, path, host).holds(code), (method, path, host)


# --- Uploads ---------------------------------------------------------------------------------


def upload(port: int, session: str, headers: dict[str, str]) -> tuple[int, bytes]:
    """Send a file of one byte, in the way of Streamlit's own upload field."""
    body = b'--x\r\nContent-Disposition: form-data; name="f"; filename="a"\r\n\r\n1\r\n--x--\r\n'
    headers = {"Content-Type": "multipart/form-data; boundary=x", **headers}
    path = f"/_stcore/upload_file/{session}/{uuid.uuid4()}"
    return ask(port, path, method="PUT", body=body, headers=headers)


def test_an_upload_without_a_token_is_refused(server):
    """Community Cloud switches the token off. The limit on the size still refuses every file."""
    name, port = server
    no_token, too_large = (403, b"XSRF token missing or invalid"), (413, b"File too large")
    with visitor(port) as connection:
        session = explore(connection).session
        expected = too_large if name == "start-file-as-hosted" else no_token
        assert upload(port, session, {}) == expected


def test_an_upload_with_a_token_is_refused_for_its_size(port):
    """Without the token, the limit on the size would never be reached, and never be tested."""
    token = generate_xsrf_token_string()
    headers = {"Cookie": f"_streamlit_xsrf={token}", "X-Xsrftoken": token}
    with visitor(port) as connection:
        session = explore(connection).session
        assert upload(port, session, headers) == (413, b"File too large")


# --- Filters and broken messages -------------------------------------------------------------

TEXT, LIST = "string_value", "string_array_value"
AT_START = views.describe(Choice())
METRIC = METRICS["direct_contribution_per_order"].name


def compared(by: str) -> str:
    return f"{METRIC}. The other filters stay as they are: {views.describe(Choice(), by)}."


# A valid value of each filter, the line that proves it, and that line for the starting value.
CONTROL = views.GROUP_NAMES["control"]
VALID = {
    "City": (TEXT, "Mumbai", views.describe(Choice(city="Mumbai")), AT_START),
    "Hours": (TEXT, views.HOUR_NAMES[DAY], views.describe(Choice(hours=DAY)), AT_START),
    "Experiment group": (TEXT, CONTROL, views.describe(Choice(group="control")), AT_START),
    "Weeks": (LIST, ["10", "12"], views.describe(Choice(first_week=10, last_week=12)), AT_START),
    "Metric": (TEXT, "GMV", "GMV, week by week.", f"{METRIC}, week by week."),
    "Drill down by": (LIST, [views.BY_HOURS], compared(views.BY_HOURS), compared(views.BY_CITY)),
}


@pytest.mark.parametrize(
    ("label", "kind", "value"),
    [
        ("City", TEXT, "../../data/raw/orders.csv"),
        ("City", TEXT, "<script>alert(1)</script>"),
        ("City", TEXT, "' OR 1=1 --"),
        ("City", TEXT, ""),
        ("City", "int_value", 99),
        ("Hours", TEXT, "customer_id"),
        ("Experiment group", TEXT, "nobody_group"),
        ("Weeks", LIST, ["-5", "999"]),
        ("Weeks", LIST, ["x", "y"]),
        ("Weeks", LIST, ["1", "2", "3"]),
        ("Weeks", LIST, []),
        ("Metric", TEXT, "__class__"),
        ("Drill down by", LIST, ["customer_id"]),
    ],
)
def test_a_value_that_no_filter_offers_is_not_used(port, label, kind, value):
    """First a valid value, which proves that the messages arrive. Then the invalid one.

    A filter goes back to its starting value. The drill-down keeps the last valid choice.
    """
    valid_kind, valid, proof, at_start = VALID[label]
    with visitor(port) as connection:
        page = explore(connection)
        assert at_start in page.texts and proof not in page.texts
        changed = explore(connection, page, label, valid_kind, valid)
        assert proof in changed.texts and at_start not in changed.texts
        back = explore(connection, page, label, kind, value)
    expected, other = (proof, at_start) if label == "Drill down by" else (at_start, proof)
    assert expected in back.texts and other not in back.texts
    assert not page.errors and not changed.errors and not back.errors
    for word in value if isinstance(value, list) else [value]:
        if isinstance(word, str) and len(word) > 3:  # shorter ones can also stand there by chance
            assert word.encode() not in back.raw


def test_no_choice_at_all_shows_no_single_store_for_one_hour(port):
    """The page always sends one way to drill down. A message without one asks for the stores."""
    with visitor(port) as connection:
        page = explore(connection)
        explore(connection, page, "Hours", TEXT, views.HOUR_NAMES["02"])
        shown = explore(connection, page, "Drill down by", LIST, [])
    assert views.describe(Choice(hours="02")) in shown.texts and not shown.errors
    [stores] = [table for table in shown.tables if "Mumbai SMUM00" in table.iloc[:, 0].to_list()]
    assert set(stores.iloc[:, 1:].to_numpy().ravel()) <= set(views.MEANINGS)  # words, no numbers


def test_an_error_shows_no_details_in_the_browser(port):
    """A list instead of a text makes Streamlit itself fail."""
    with visitor(port) as connection:
        page = explore(connection)
        broken = explore(connection, page, "City", LIST, ["Mumbai"])
    [error] = broken.errors
    assert error.message.startswith("This app has encountered an error.")
    assert not error.type and not error.stack_trace
    assert not re.search(r"TypeError|unhashable|Traceback|\.py|site-packages", str(error))


def test_a_broken_message_harms_no_other_visitor(port):
    kind, value, proof, _ = VALID["City"]
    with visitor(port) as one, visitor(port) as other:
        page, page_of_other = explore(one), explore(other)
        assert explore(one, page, "City", LIST, ["Mumbai"]).errors
        changed = explore(other, page_of_other, "City", kind, value)
        assert proof in changed.texts and not changed.errors
        with visitor(port) as later:
            opened = explore(later)
            assert AT_START in opened.texts and not opened.errors


# --- The server of these tests ---------------------------------------------------------------


def test_the_server_is_stopped_also_after_a_failure(tmp_path):
    with pytest.raises(ZeroDivisionError), running(tmp_path / "log.txt") as port:
        socket.create_connection((LOCAL, port), SECONDS).close()
        raise ZeroDivisionError("a test failed")
    with pytest.raises(OSError):
        socket.create_connection((LOCAL, port), 5).close()
