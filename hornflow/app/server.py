"""The local host (M4): a standard-library HTTP server for the UI and its API.

Deliberately small and dependency-free.  It does three things:

* serves the run's `viewer/` folder as static files (the same offline page the
  snapshot mode uses);
* exposes the action surface in `hornflow.app.actions` as JSON;
* never lets a request name a filesystem path - only a *definition name*, a *run
  id* or an *export sub-directory*, each resolved through `safe_under()`.

Run it with::

    python3 -m hornflow.app --run-dir runs/<run_id>

It binds ``127.0.0.1`` by default: this is a local design tool, not a service.
"""

from __future__ import annotations

import ipaddress
import json
import mimetypes
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlparse

from .actions import ApiError, AppActions, safe_under

MAX_BODY = 256 * 1024

# The API exists for the page it serves, on this machine.  Anything else is
# either a mistake or an attack: a foreign Host header is what a DNS-rebinding
# page cannot forge, and a foreign Origin is what a cross-site POST carries.
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
WILDCARD_HOSTS = frozenset({"", "0.0.0.0", "::", "[::]"})


def _split_host(value: str) -> tuple[str, str]:
    """Split a ``Host`` header into ``(name, port)``, IPv6 literals included.

    ``"127.0.0.1:8765"`` -> ``("127.0.0.1", "8765")``; ``"[::1]:8765"`` ->
    ``("::1", "8765")``; a header with no port comes back with ``""``.
    """
    value = (value or "").strip().lower()
    if value.startswith("["):
        name, _, rest = value[1:].partition("]")
        return name, (rest[1:] if rest.startswith(":") else "")
    name, sep, port = value.partition(":")
    return name, (port if sep else "")


def parse_trusted_peers(values) -> tuple:
    """Peer networks allowed to act as this machine, as ``ip_network`` objects.

    Empty by default: without the option the host trusts loopback only.  A
    container needs its bridge gateway, because Docker's published port makes
    the host's request arrive from the bridge, not from 127.0.0.1.
    """
    nets = []
    for item in values or ():
        for part in str(item or "").replace(" ", ",").split(","):
            text = part.strip()
            if not text:
                continue
            try:
                nets.append(ipaddress.ip_network(text, strict=False))
            except ValueError:
                raise ValueError(f"{text!r} is not an IP address or a network "
                                 "(for example 172.16.0.0/12)") from None
    return tuple(nets)


def _first(query: dict, key: str) -> str | None:
    """The first value of a query parameter, or ``None``."""
    values = (query or {}).get(key) or []
    return values[0] if values else None


class _Handler(BaseHTTPRequestHandler):
    server_version = "HornFlow/1.0"
    actions: AppActions = None          # set on the subclass by create_server

    # ------------------------------------------------------------- the guard
    def _bound_port(self) -> str:
        return str(self.server.server_address[1])

    def _host_names(self) -> set:
        """Every host name this server answers to: loopback plus what was bound."""
        names = set(LOOPBACK_HOSTS)
        for name in (getattr(self.server, "bind_host", None),
                     self.server.server_address[0]):
            name = (name or "").lower()
            if name not in WILDCARD_HOSTS:
                names.add(name)
        return names

    def _origin_is_local(self, origin: str) -> bool:
        try:
            parsed = urlparse(origin)
            scheme = parsed.scheme
            port = parsed.port
            host = (parsed.hostname or "").lower()
        except ValueError:                  # "http://[::1" or ":not-a-port"
            return False
        if scheme != "http":
            return False
        # A browser omits the default port, and the default is the scheme's:
        # 80 for http.  It only matches when the server really is on 80.  (https
        # is refused above, so its 443 default can never apply here.)
        if (port if port is not None else 80) != int(self._bound_port()):
            return False
        return host in self._host_names()

    def _guard(self, *, json_body: bool) -> None:
        """Refuse foreign hosts, cross-site origins and non-JSON bodies (S3).

        Runs before any route, static files included, so a refused request reads
        no folder, writes no state and reveals no path.
        """
        name, port = _split_host(self.headers.get("Host"))
        port = port or "80"                    # a browser omits :80
        if name not in self._host_names() or port != self._bound_port():
            raise ApiError("bad_host",
                           "this API answers its own host only; got Host "
                           f"{self.headers.get('Host')!r}, expected one of "
                           f"{sorted(self._host_names())} on port {self._bound_port()}",
                           status=403)
        origin = self.headers.get("Origin")
        if origin is not None and not self._origin_is_local(origin):
            raise ApiError("bad_origin",
                           f"cross-origin request refused: Origin {origin!r} is not "
                           "this application", status=403)
        length = self.headers.get("Content-Length")
        if length not in (None, ""):
            try:
                int(length)
            except ValueError:
                raise ApiError("bad_length",
                               f"Content-Length must be an integer, got {length!r}") from None
        if json_body:
            ctype = self.headers.get("Content-Type") or ""
            media = ctype.split(";")[0].strip().lower()
            if media != "application/json":
                raise ApiError("bad_content_type",
                               "the request body must be application/json, got "
                               f"{ctype or 'no Content-Type'}", status=415)

    # ------------------------------------------------------------- plumbing
    def log_message(self, fmt, *args):                 # quieter, still useful
        sys.stderr.write("[hornflow-app] %s: %s\n" % (self.address_string(),
                                                       fmt % args))

    def _json(self, obj, status: int = 200) -> None:
        body = (json.dumps(obj, sort_keys=True, default=str) + "\n").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > MAX_BODY:
            raise ApiError("body_too_large",
                           f"request body over {MAX_BODY} bytes", status=413)
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise ApiError("bad_json",
                           f"the request body is not JSON: {exc}") from None
        if not isinstance(data, dict):
            raise ApiError("bad_json", "the request body must be a JSON object")
        return data

    # --------------------------------------------------------------- routes
    def do_GET(self):                                  # noqa: N802 - stdlib name
        parsed = urlparse(self.path)
        path, query = parsed.path, parse_qs(parsed.query)
        try:
            self._guard(json_body=False)
            return self._handle_get(path, query)
        except ApiError as exc:
            return self._json(exc.to_dict(), exc.status)
        except Exception as exc:                        # noqa: BLE001
            self.log_message("error %s: %s", path, exc)
            return self._fault()

    def do_POST(self):                                 # noqa: N802 - stdlib name
        path = urlparse(self.path).path
        try:
            self._guard(json_body=True)
            return self._handle_post(path)
        except ApiError as exc:
            return self._json(exc.to_dict(), exc.status)
        except Exception as exc:                        # noqa: BLE001
            self.log_message("error %s: %s", path, exc)
            return self._fault()

    def _fault(self):
        # never leak a traceback to the UI; the server log keeps the detail
        return self._json({"error": {
            "code": "internal",
            "message": ("Something went wrong in the app. Try again; if it keeps "
                        "failing, restart the app and open this design once more.")}}, 500)

    def _is_loopback(self) -> bool:
        """True when this request came from this machine or a trusted peer.

        A container's app sees the Docker bridge gateway as the peer instead of
        127.0.0.1; ``--trusted-peer`` names that network explicitly, and the
        list is empty unless the owner asked for it.
        """
        peer = getattr(self, "client_address", None) or ("", 0)
        raw = str(peer[0] or "").split("%")[0]
        try:
            address = ipaddress.ip_address(raw)
        except ValueError:
            return False
        if address.is_loopback:
            return True
        server = getattr(self, "server", None)
        return any(address in network
                   for network in getattr(server, "trusted_peers", ()))

    def _handle_get(self, path: str, query: dict | None = None):
        query = query or {}
        if path == "/api/health":
            return self._json({"ok": True})
        if path == "/api/view":
            return self._json(self.actions.view())
        if path == "/api/diary":
            return self._json(self.actions.diary())
        if path == "/api/diary/diff":
            return self._json(self.actions.diary_diff(_first(query, "a"),
                                                      _first(query, "b")))
        if path == "/api/diary/compare":
            return self._json(self.actions.diary_compare(_first(query, "a"),
                                                         _first(query, "b")))
        if path == "/api/diary/overlay":
            ids = [part for part in str(_first(query, "ids") or "").split(",")
                   if part.strip()]
            return self._json(self.actions.diary_overlay(ids))
        if path == "/api/progress":
            return self._json(self.actions.progress())
        if path == "/api/definitions":
            return self._json({"definitions": self.actions.brief.definitions()})
        if path == "/api/check3d":
            return self._json(self.actions.check3d_state())
        if path == "/api/runs":
            return self._json({"runs": self.actions.runs(),
                               "current": (self.actions.run_dir.name
                                           if self.actions.run_dir else None)})
        if path in ("", "/", "/index.html"):
            # The shell's asset links are relative, so it has to be served from its
            # own folder: at "/" they resolved against the root and 404'd
            # (whole-phase review, item 8).  A browser follows the redirect.
            suffix = "?" + urlencode(query, doseq=True) if query else ""
            return self._redirect("/viewer/viewer.html" + suffix)
        if path == "/viewer/viewer.html":
            return self._app_page()
        return self._static(path)

    def _app_page(self) -> None:
        """The current shell, from the package, over the current run's data.

        A run's ``deliverables/viewer/viewer.html`` is frozen on the day it was
        written, so serving it showed an old app beside today's data.  The page is
        rendered here every time: the run contributes its model (rebuilt when it
        is older than the view model's source) and its scene, and the shell and
        ``ui/`` come from the package (T1b, HORN-190).
        """
        from ..viz import export

        if getattr(self.actions, "run_dir", None) is None:
            return self._packaged("/viewer/viewer.html")
        view = self.actions.view_snapshot()
        title = ((view.get("viewer") or {}).get("title") or self.actions.root.name)
        html = export.render_shell(title=title, app_view=view)
        self._send(html.encode("utf-8"), "text/html; charset=utf-8")

    def _redirect(self, location: str) -> None:
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _handle_post(self, path: str):
        body = self._read_body()
        if path == "/api/brief":
            out = self.actions.save_draft(body.get("values") or body)
        elif path == "/api/brief/freeze":
            out = self.actions.freeze(body.get("values") or body, base=body.get("base"))
        elif path == "/api/run":
            # `run_3d` is the Viewer's Run 3-D check button (and the brief's
            # run_3d field is the persistent form of the same choice): one run,
            # through the same lock, with limits.run_3d set.
            out = self.actions.start_run(body.get("definition"),
                                         run_3d=bool(body.get("run_3d")))
        elif path == "/api/preview":
            out = self.actions.preview(run_id=body.get("run_id"),
                                       overrides=body.get("overrides") or {})
        elif path == "/api/bend/preview":
            out = self.actions.bend_preview(run_id=body.get("run_id"),
                                            path_spec=body.get("path_spec"))
        elif path == "/api/bend/save":
            out = self.actions.save_bend(run_id=body.get("run_id"),
                                         path_spec=body.get("path_spec"))
        elif path == "/api/variant":
            out = self.actions.save_variant(
                run_id=body.get("run_id"), overrides=body.get("overrides") or {},
                mouth_area_m2=body.get("mouth_area_m2"), name=body.get("name"))
        elif path == "/api/measure":
            out = self.actions.measurement_import(
                run_id=body.get("run_id"), text=body.get("text"),
                source_name=body.get("source_name"),
                distance_m=body.get("distance_m"),
                drive_vrms=body.get("drive_vrms"),
                on_ground=body.get("on_ground"))
        elif path == "/api/diary/note":
            out = self.actions.diary_note(run_id=body.get("run_id"),
                                          text=body.get("text"))
        elif path == "/api/check3d":
            # The 3-D check runs on GitHub with the owner's own gh login.  It
            # starts only from this machine: a page reachable from anywhere must
            # not be able to spend the owner's CI minutes (owner decision, T16).
            if not self._is_loopback():
                raise ApiError("local_only",
                               "the 3-D check starts only on 127.0.0.1", status=403)
            out = self.actions.start_check3d(kind=body.get("kind") or body.get("case"))
        elif path == "/api/select":
            out = dict(self.actions.select_run(body.get("run_id")))
            out["view"] = self.actions.view()
        else:
            raise ApiError("unknown_endpoint", f"no such endpoint {path}",
                           status=404)
        return self._json(out)

    def _doc_root(self):
        """The folder static files come from - resolved per request.

        It must not be cached: starting a run changes which run is current, and a
        cached root would keep serving the previous run's page.
        """
        run_dir = getattr(self.actions, "run_dir", None)
        if run_dir is None:
            return None
        cand = Path(run_dir) / "deliverables"
        return cand if cand.is_dir() else Path(run_dir)

    # --------------------------------------------------------------- static
    def _static(self, path: str) -> None:
        rel = unquote(path).lstrip("/")
        # The shell's own assets are the package's, always: a run's frozen copy
        # is data, not the app (T1b, HORN-190).
        if rel.startswith("viewer/ui/") or rel.startswith("viewer/vendor/"):
            return self._packaged(rel)
        root = self._doc_root()
        if root is None:
            return self._packaged(path)
        if rel in ("", "index.html"):
            rel = "viewer/viewer.html"
        try:
            target = safe_under(root, *[p for p in rel.split("/") if p])
        except ApiError:
            return self._json({"error": {"code": "path_rejected",
                                         "message": "not an allowed path"}}, 400)
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            return self._not_found(rel)
        self._send_file(target)

    def _packaged(self, path: str) -> None:
        """Serve the packaged shell when there is no run yet (audit U2).

        The page is the same one a run gets: built from the packaged template by
        the embedding function ``viz/export.py`` uses, with ``first_run_view()``
        in ``window.HORNFLOW_VIEW``.  A fresh project answers the page, not a JSON
        404, so it reaches the questions it has to answer.
        """
        from ..viz import export
        from .view import first_run_view

        rel = unquote(path).lstrip("/")
        if rel in ("", "index.html", "viewer/viewer.html"):
            html = export.render_shell(
                title=self.actions.root.name,
                app_view=first_run_view(project=self.actions.root.name))
            return self._send(html.encode("utf-8"), "text/html; charset=utf-8")
        # Assets live under the viewer folder; the raw template (index.html) is
        # only an input to render_shell and is never served, and neither is the
        # app's own "ui/" layout at the route root (review of #21).
        if not rel.startswith("viewer/") or rel == "viewer/index.html":
            return self._not_found(rel)
        inner = rel[len("viewer/"):]
        try:
            target = safe_under(export.viewer_dir(),
                                *[p for p in inner.split("/") if p])
        except ApiError:
            return self._json({"error": {"code": "path_rejected",
                                         "message": "not an allowed path"}}, 400)
        if not target.is_file():
            return self._not_found(rel)
        self._send_file(target)

    def _not_found(self, rel: str):
        return self._json({"error": {"code": "not_found",
                                     "message": f"no such file: {rel}"}}, 404)

    def _send_file(self, target: Path) -> None:
        data = target.read_bytes()
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self._send(data, ctype)

    def _send(self, data: bytes, ctype: str) -> None:
        if ("charset=" not in ctype
                and (ctype.startswith("text/") or ctype in (
                    "application/json", "application/javascript"))):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def create_server(actions: AppActions, *, host: str = "127.0.0.1", port: int = 0,
                  trusted_peers=()):
    """Build (but do not start) the server.  ``port=0`` picks a free port."""
    handler = type("HornFlowHandler", (_Handler,), {"actions": actions})
    httpd = ThreadingHTTPServer((host, int(port)), handler)
    httpd.daemon_threads = True
    httpd.bind_host = host          # the guard trusts loopback plus this name
    httpd.trusted_peers = tuple(trusted_peers)
    return httpd


def serve(actions: AppActions, *, host: str = "127.0.0.1", port: int = 8765,
          open_browser: bool = False, printer=print, trusted_peers=()) -> int:
    httpd = create_server(actions, host=host, port=port,
                          trusted_peers=trusted_peers)
    bound_host, bound_port = httpd.server_address[:2]
    url = f"http://{bound_host}:{bound_port}/viewer/viewer.html"
    printer(f"serving {bound_host}:{bound_port}")
    if trusted_peers:
        printer("trusted: " + ", ".join(str(net) for net in trusted_peers)
                + " (the 3-D check may start from there)")
    if actions.run_dir:
        printer(f"run:     {actions.run_dir}")
    printer(f"open:    {url}")
    if actions.run_dir is None:
        printer("(no run yet: answer the brief in the page and start one, or open "
                "an existing run with --run-dir)")
    printer("stop with Ctrl-C")
    if open_browser:
        import webbrowser

        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        printer("\nstopping")
    finally:
        httpd.server_close()
    return 0


