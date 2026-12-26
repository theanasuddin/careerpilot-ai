"""CVs and other files of people's in Supabase Storage.

The API has no key of its own for the bucket. It passes on the person's access token, and
the bucket's policies let each person into one folder only: the one named after their ID.
"""

from urllib.parse import quote

import httpx

from landswell.core.config import Settings

BUCKET = "cvs"
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
DOWNLOAD_SECONDS = 60
LISTED_AT_ONCE = 100


class StorageError(Exception):
    """Storage refused or didn't answer. The message goes to our log."""


class CvStorage:
    def __init__(self, settings: Settings, access_token: str) -> None:
        self._url = settings.storage_url
        self._headers = {"Authorization": f"Bearer {access_token}"}

    async def upload(self, path: str, data: bytes, mime_type: str) -> None:
        """Store a file. Paths come from the file's hash, so one that's there is the same."""
        response = await self._call(
            "POST",
            f"/object/{BUCKET}/{quote(path)}",
            content=data,
            headers={"Content-Type": mime_type, "x-upsert": "false"},
        )
        if response.status_code != 200 and "already exists" not in response.text.lower():
            raise _error("upload", response)

    async def download(self, path: str) -> bytes:
        response = await self._call("GET", f"/object/authenticated/{BUCKET}/{quote(path)}")
        if response.status_code != 200:
            raise _error("download", response)
        return response.content

    async def download_url(self, path: str, file_name: str) -> str:
        """An address that works for a minute, for the browser to download from."""
        response = await self._call(
            "POST", f"/object/sign/{BUCKET}/{quote(path)}", json={"expiresIn": DOWNLOAD_SECONDS}
        )
        if response.status_code != 200:
            raise _error("sign", response)
        return f"{self._url}{response.json()['signedURL']}&download={quote(file_name)}"

    async def delete(self, *paths: str) -> None:
        """Delete files. One that's already gone is fine."""
        response = await self._call("DELETE", f"/object/{BUCKET}", json={"prefixes": list(paths)})
        if response.status_code != 200:
            raise _error("delete", response)

    async def delete_folder(self, folder: str) -> None:
        """Delete all of someone's files, also one that a broken upload left behind."""
        while True:
            response = await self._call(
                "POST", f"/object/list/{BUCKET}", json={"prefix": folder, "limit": LISTED_AT_ONCE}
            )
            if response.status_code != 200:
                raise _error("list", response)
            names = [str(file["name"]) for file in response.json()]
            if names:
                await self.delete(*(f"{folder}/{name}" for name in names))
            if len(names) < LISTED_AT_ONCE:
                return

    async def _call(self, method: str, path: str, **options: object) -> httpx.Response:
        headers = {**self._headers, **options.pop("headers", {})}  # type: ignore[dict-item]
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                return await client.request(
                    method,
                    f"{self._url}{path}",
                    headers=headers,
                    **options,  # type: ignore[arg-type]
                )
        except httpx.HTTPError as exc:
            raise StorageError(f"{method} {path}: {type(exc).__name__}") from exc


def _error(action: str, response: httpx.Response) -> StorageError:
    return StorageError(f"{action}: {response.status_code} {response.text[:300]}")
