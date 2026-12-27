"""The page's server. It listens on this Mac only and trusts no request: see docs/design.md, "Who is trusted"."""
from __future__ import annotations

import gzip
import ipaddress
import json
import logging
import shutil
import socket
import socketserver
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from pushboat.settings import CHOICES, Settings

STATIC = Path(__file__).resolve().parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon",
         ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8"}
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; "
          "connect-src 'self'; base-uri 'none'; form-action https://github.com 'self'; frame-ancestors 'none'")
HOURS, DAYS = (3, 6, 12, 24, 168, 720), (7, 30)
LIMIT = 64 * 1024  # bytes of a POST
REQUEST_SECONDS = 15  # for a whole request to arrive
NOT_ELSEWHERE = "That change did not come from another device of yours, so nothing was changed."
FIRST_TAG = '<html lang="en" data-color="{color}" data-look="{look}" data-text="{text_size}">'


class Refused(Exception):
    def __init__(self, status, words):
        super().__init__(words)
        self.status, self.words = status, words


def tailscale_self():
    """What Tailscale says of this Mac. Raises when it does not say."""
    tool = shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
    out = subprocess.run([tool, "status", "--json"], capture_output=True, text=True, timeout=5)
    return json.loads(out.stdout)["Self"]


def tailscale_name():
    """This Mac's own name on the owner's Tailscale network, or "" when Tailscale does not say."""
    try:
        return tailscale_self()["DNSName"].rstrip(".").lower()
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError, AttributeError):
        return ""


def tailscale_addresses():
    """This Mac's own addresses on that network, or () when Tailscale does not say."""
    try:
        found = tailscale_self()["TailscaleIPs"]
        return tuple(found) if isinstance(found, list) and all(map(address, found)) else ()
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        return ()


def address(text):
    """The address this names, one way of writing it for each, or None."""
    try:
        found = ipaddress.ip_address(text.strip())
    except (ValueError, AttributeError):
        return None
    return getattr(found, "ipv4_mapped", None) or found


def from_elsewhere(forwarded, own):
    """Whether what Tailscale says a request came from is another device. A program on this Mac can go out through the
    Mac's own Tailscale address and come back looking like the owner."""
    came = [address(a) for header in forwarded for a in header.split(",")]
    mine = {address(a) for a in own}
    return bool(came and mine) and all(a and not a.is_loopback and a not in mine for a in came)


def static_files(folder):
    """{path on the page: (type, bytes)}, read once, so no request ever names a file on disk."""
    found = {}
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder)
        if path.is_file() and path.suffix in TYPES and not any(part.startswith(".") for part in name.parts):
            found["/" + name.as_posix()] = (TYPES[path.suffix], path.read_bytes())
    if "/index.html" in found:
        found["/"] = found["/index.html"]
    return found


def chosen(page, settings):
    """The page starts in the owner's choices, so it never starts in one and jumps to another."""
    def tag(source):
        values = {name: getattr(source, name) for name in ("color", "look", "text_size")}
        # A settings file edited by hand is not checked as it loads, and these words go into the page.
        return FIRST_TAG.format(**{k: v if v in CHOICES[k] else getattr(Settings, k) for k, v in values.items()}).encode()
    return page.replace(tag(Settings), tag(settings), 1)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)  # the class above looks its own name up, which can hang on a Mac
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address):
        logging.info("a request was cut off", exc_info=True)


def make(program, port, static=STATIC, tailnet=tailscale_name, addresses=tailscale_addresses):
    server = Server(("127.0.0.1", port), Handler)
    server.program, server.files = program, static_files(Path(static))
    server.peer = getattr(program, "peer", None)  # refuses an agent that presses the owner's buttons
    server.tailnet, server.addresses = remembered(tailnet), remembered(addresses)
    return server


def remembered(ask, seconds=60):
    kept = {"at": -seconds, "said": ""}

    def said():
        if time.monotonic() - kept["at"] >= seconds:
            kept.update(at=time.monotonic(), said=ask())
        return kept["said"]
    return said


class Handler(BaseHTTPRequestHandler):
    timeout = REQUEST_SECONDS

    def setup(self):
        super().setup()
        # The socket's own timeout starts again with every byte, so a slow sender also gets a deadline.
        self.deadline = threading.Timer(REQUEST_SECONDS, self.hang_up)
        self.deadline.daemon = True
        self.deadline.start()

    def hang_up(self):
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def finish(self):
        self.deadline.cancel()
        super().finish()

    def parse_request(self):
        if not super().parse_request():
            return False
        if self.request_version not in ("HTTP/1.0", "HTTP/1.1"):  # also what a request cut off early looks like
            self.request_version = "HTTP/1.0"
            self.send_error(400)
            return False
        return True

    # ---- answering
    def version_string(self):
        return "page"

    def log_message(self, form, *args):
        pass  # request lines can carry the identity code

    def end_headers(self):
        self.send_header("Content-Security-Policy", POLICY)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def reply(self, status, kind, body, store=False, **headers):
        packed = len(body) > 1024 and takes_gzip(getattr(self, "headers", None))
        if packed:
            body = gzip.compress(body, 5)
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache" if store else "no-store")
        self.send_header("Vary", "Accept-Encoding")
        if packed:
            self.send_header("Content-Encoding", "gzip")
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def data(self, value):
        self.reply(200, TYPES[".json"], json.dumps(value).encode())

    def sentence(self, status, words):
        self.reply(status, TYPES[".txt"], words.encode())

    def send_error(self, code, message=None, explain=None):
        """The base class calls this for a request it cannot read and for a method with no handler."""
        self.close_connection = True
        self.sentence(405 if code == 501 else code, "This request is not one the page makes.")

    def answer(self, route):
        try:
            route()
        except Refused as no:
            self.sentence(no.status, no.words)
        except ValueError as e:  # the program's own words for the page
            self.sentence(400, str(e))
        except Exception:
            logging.exception("a page request failed")
            self.sentence(500, "Something went wrong. The log has the details.")

    # ---- who asks
    def who(self):
        """(the Host, whether it came from another device). Refuses a name that is not ours and a stranger."""
        settings = self.server.program.settings
        port = self.server.server_port
        hosts = [h.strip().lower() for h in self.headers.get_all("Host", [])]
        host = hosts[0] if len(hosts) == 1 else ""
        here = host in (f"127.0.0.1:{port}", f"localhost:{port}")
        name = "" if here or not settings.phone else self.server.tailnet()
        if not here and not (name and host in (name, f"{name}:443", f"{name}:{port}")):
            raise Refused(403, "The page does not answer to that address.")
        # A device with no user behind it gets no Tailscale headers, only the ones any proxy adds.
        remote = not here or any(h.lower().startswith(("tailscale-", "x-forwarded-")) for h in self.headers.keys())
        if remote:
            logins = self.headers.get_all("Tailscale-User-Login", [])
            if not (settings.phone and settings.phone_login and logins == [settings.phone_login]):
                raise Refused(403, "This page opens only for its owner.")
        return host, remote

    def only_owner(self, remote):
        peer = self.server.peer
        if peer and (why := peer(self.client_address[1], self.server.server_port, remote)):
            raise Refused(403, why)

    def only_here(self, remote):
        if remote:
            raise Refused(403, "This works only on the Mac that runs it.")

    # ---- reading
    def do_GET(self):
        self.deadline.cancel()  # the whole request is in; the program may take its time
        self.answer(self.get)

    def get(self):
        _, remote = self.who()
        url = urlsplit(self.path)
        program = self.server.program
        if url.path == "/api/history":
            self.data(program.history(number(url.query, "days", DAYS, 7)))
        elif url.path == "/api/usage":
            self.data(program.usage(number(url.query, "hours", HOURS, 12)))
        elif url.path == "/setup/github":
            self.only_here(remote)
            self.only_owner(remote)
            program.identity_back(*identity_answer(url.query))
            self.reply(303, TYPES[".txt"], b"", Location="/#setup")
        elif url.query:
            raise Refused(400, "This address takes no extra words.")
        elif url.path == "/api/state":
            self.data(program.state())
        elif url.path == "/api/setup":
            self.only_here(remote)
            self.data(program.setup())
        elif url.path == "/api/history.csv":
            self.reply(200, "text/csv; charset=utf-8", program.spreadsheet().encode(),
                       Content_Disposition='attachment; filename="history.csv"')
        elif self.path in self.server.files:
            kind, body = self.server.files[self.path]
            if self.path in ("/", "/index.html"):
                body = chosen(body, program.settings)
            self.reply(200, kind, body, store=True)
        else:
            raise Refused(404, "There is nothing at that address.")

    # ---- changing
    def do_POST(self):
        self.answer(self.post)

    def post(self):
        sizes = self.headers.get_all("Content-Length", [])
        size = int(sizes[0]) if len(sizes) == 1 and sizes[0].isdecimal() else -1
        # Read before refusing: closing on unread bytes can lose the answer on its way out.
        body = self.rfile.read(min(size, 16 * LIMIT)) if size > 0 else b""
        self.deadline.cancel()
        host, remote = self.who()
        if remote and not from_elsewhere(self.headers.get_all("X-Forwarded-For", []), self.server.addresses()):
            raise Refused(403, NOT_ELSEWHERE)
        if self.headers.get_all("X-Pushboat", []) != ["1"]:
            raise Refused(403, "A change has to come from the page itself.")
        allowed = {f"http://{host}"}
        if remote:
            allowed |= {f"https://{host.removesuffix(':443')}", f"http://{host}"}
        if any(o.lower() not in allowed for o in self.headers.get_all("Origin", [])) or \
                any(s != "same-origin" for s in self.headers.get_all("Sec-Fetch-Site", [])):
            raise Refused(403, "A change has to come from the page itself.")
        if self.headers.get_content_type() != "application/json":
            raise Refused(415, "A change is sent as JSON.")
        if size < 0 or "Transfer-Encoding" in self.headers:
            raise Refused(411, "A change says how long it is.")
        if size >= LIMIT:
            raise Refused(413, "That is too much to send.")
        url = urlsplit(self.path)
        if url.path not in ("/api/do", "/api/ask") or url.query:
            raise Refused(404, "There is nothing at that address.")
        self.only_owner(remote)
        sent = read_object(body, size)
        program = self.server.program
        if url.path == "/api/ask":
            hours = sent.get("hours")
            if type(hours) is not int or hours not in HOURS:
                raise Refused(400, "That time range is not one the page offers.")
            return self.data(program.ask(hours))
        if "setup" in sent:
            self.only_here(remote)
        if isinstance(sent.get("set"), dict) and "token_command" in sent["set"]:  # it is a command the program runs
            raise Refused(403, "That setting is changed in the settings file on the Mac.")
        program.do(sent, "phone" if remote else "you")
        self.data(program.state())


def takes_gzip(headers):
    accepted = (headers.get("Accept-Encoding", "") if headers else "").replace(" ", "").split(",")
    return any(a == "gzip" or a.startswith("gzip;q=") and a != "gzip;q=0" for a in accepted)


def number(query, name, known, default):
    if not query:
        return default
    for value in known:
        if query == f"{name}={value}":
            return value
    raise Refused(400, "That time range is not one the page offers.")


def identity_answer(query):
    """GitHub's `code` and `state`, and nothing else."""
    pairs = parse_qsl(query, keep_blank_values=True)
    values = dict(pairs)
    if len(pairs) != 2 or set(values) != {"code", "state"} or \
            not all(v and len(v) <= 200 and v.isascii() and v.replace("-", "").replace("_", "").isalnum()
                    for v in values.values()):
        raise Refused(400, "GitHub's answer could not be read.")
    return values["code"], values["state"]


def read_object(body, size):
    try:
        value = json.loads(body) if len(body) == size else None
    except (ValueError, RecursionError):
        value = None
    if not isinstance(value, dict):
        raise Refused(400, "That could not be read.")
    return value
