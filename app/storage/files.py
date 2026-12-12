"""Private document/audio storage: local folder in dev, Supabase Storage (private bucket) in prod."""
from __future__ import annotations

import hashlib
import hmac
import time
from pathlib import Path

import httpx


class LocalFileStore:
    def __init__(self, root: str = "uploads", secret: str = "dev"):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._secret = secret.encode()

    def put(self, case_id: str, name: str, data: bytes, content_type: str) -> str:
        path = f"{case_id}/{name}"
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return path

    def get(self, path: str) -> bytes:
        target = (self.root / path).resolve()
        if self.root.resolve() not in target.parents:
            raise PermissionError("path outside store")
        return target.read_bytes()

    def signed_url(self, path: str, seconds: int = 300) -> str:
        exp = int(time.time()) + seconds
        sig = hmac.new(self._secret, f"{path}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]
        return f"/api/media?path={path}&exp={exp}&sig={sig}"

    def delete_case(self, case_id: str) -> int:
        """Remove every stored file of a case (DPDP erasure). Returns how many were deleted."""
        folder = (self.root / case_id).resolve()
        if self.root.resolve() not in folder.parents or not folder.exists():
            return 0
        files = [f for f in folder.rglob("*") if f.is_file()]
        for f in files:
            f.unlink()
        for d in sorted((d for d in folder.rglob("*") if d.is_dir()), reverse=True):
            d.rmdir()
        folder.rmdir()
        return len(files)

    def verify(self, path: str, exp: int, sig: str) -> bool:
        good = hmac.new(self._secret, f"{path}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]
        return exp >= time.time() and hmac.compare_digest(good, sig)


class SupabaseFileStore:
    def __init__(self, url: str, key: str, bucket: str):
        self._url, self._bucket = url.rstrip("/"), bucket
        self._h = {"Authorization": f"Bearer {key}", "apikey": key}

    def put(self, case_id: str, name: str, data: bytes, content_type: str) -> str:
        path = f"{case_id}/{name}"
        r = httpx.post(f"{self._url}/storage/v1/object/{self._bucket}/{path}", content=data,
                       headers={**self._h, "Content-Type": content_type, "x-upsert": "true"}, timeout=30)
        r.raise_for_status()
        return path

    def get(self, path: str) -> bytes:
        r = httpx.get(f"{self._url}/storage/v1/object/{self._bucket}/{path}", headers=self._h, timeout=30)
        r.raise_for_status()
        return r.content

    def delete_case(self, case_id: str) -> int:
        """Remove every object under the case's folder in the private bucket (DPDP erasure)."""
        r = httpx.post(f"{self._url}/storage/v1/object/list/{self._bucket}", json={"prefix": f"{case_id}/", "limit": 1000},
                       headers=self._h, timeout=30)
        r.raise_for_status()
        paths = [f"{case_id}/{o['name']}" for o in r.json() or [] if o.get("name")]
        if paths:
            d = httpx.request("DELETE", f"{self._url}/storage/v1/object/{self._bucket}", json={"prefixes": paths},
                              headers=self._h, timeout=30)
            d.raise_for_status()
        return len(paths)

    def signed_url(self, path: str, seconds: int = 300) -> str:
        r = httpx.post(f"{self._url}/storage/v1/object/sign/{self._bucket}/{path}", json={"expiresIn": seconds},
                       headers=self._h, timeout=15)
        r.raise_for_status()
        return f"{self._url}/storage/v1{r.json()['signedURL']}"


def make_file_store(settings):
    if settings.SUPABASE_URL and settings.SUPABASE_SERVICE_KEY:
        return SupabaseFileStore(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY, settings.SUPABASE_BUCKET)
    return LocalFileStore("uploads", settings.PHONE_SALT)
