import time

from app.storage.files import LocalFileStore


def test_local_store_roundtrip_and_signature(tmp_path):
    fs = LocalFileStore(str(tmp_path), "s")
    p = fs.put("c1", "a.png", b"img", "image/png")
    assert fs.get(p) == b"img"
    url = fs.signed_url(p, 60)
    q = dict(x.split("=") for x in url.split("?")[1].split("&"))
    assert fs.verify(q["path"], int(q["exp"]), q["sig"])
    assert not fs.verify(q["path"], int(time.time()) - 1, q["sig"])
    assert not fs.verify("c2/a.png", int(q["exp"]), q["sig"])


def test_local_store_blocks_traversal(tmp_path):
    import pytest
    fs = LocalFileStore(str(tmp_path / "s"), "s")
    with pytest.raises(PermissionError):
        fs.get("../../etc/passwd")
