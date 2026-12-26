"""Supabase Storage, as far as we use it, in a dictionary."""

import json
from urllib.parse import unquote

import httpx
import respx

from tests.conftest import TEST_SUPABASE_URL

STORAGE = f"{TEST_SUPABASE_URL}/storage/v1"
_FILES = "/storage/v1/object/cvs/"
_READ = "/storage/v1/object/authenticated/cvs/"


class Bucket:
    def __init__(self, router: respx.MockRouter) -> None:
        self.files: dict[str, bytes] = {}
        # Whose token came with each request
        self.tokens: set[str] = set()
        self.down = False
        router.route(url__startswith=STORAGE).mock(side_effect=self._answer)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("down")
        self.tokens.add(request.headers["Authorization"].removeprefix("Bearer "))
        path = unquote(request.url.path)
        match request.method:
            case "POST" if path.startswith(_FILES):
                self.files[path.removeprefix(_FILES)] = request.content
                return httpx.Response(200, json={"Key": path})
            case "GET" if path.startswith(_READ):
                data = self.files.get(path.removeprefix(_READ))
                missing = httpx.Response(400, json={"error": "not_found"})
                return missing if data is None else httpx.Response(200, content=data)
            case "DELETE":
                for name in json.loads(request.content)["prefixes"]:
                    self.files.pop(name, None)
                return httpx.Response(200, json=[])
            case _:
                return httpx.Response(404)
