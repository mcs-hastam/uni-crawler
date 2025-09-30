from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Tuple

import pytest
from pytest_localserver.http import WSGIServer

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture
def local_server():
    routes: Dict[str, Tuple[bytes, str, list[Tuple[str, str]]]] = {}

    def app(environ, start_response):
        path = environ.get("PATH_INFO", "/")
        data, status, headers = routes.get(
            path,
            (b"Not Found", "404 NOT FOUND", [("Content-Type", "text/plain")]),
        )
        start_response(status, headers)
        return [data]

    server = WSGIServer(application=app)
    server.start()

    def serve(
        path: str, content: str, content_type: str = "text/html", status: str = "200 OK"
    ) -> None:
        routes[path] = (
            content.encode("utf-8"),
            status,
            [("Content-Type", content_type)],
        )

    server.serve = serve  # type: ignore[attr-defined]

    try:
        yield server
    finally:
        server.stop()
