import hashlib
import hmac

from app.channel.meta import MetaClient, verify_signature


def test_signature_check():
    body = b'{"x":1}'
    good = "sha256=" + hmac.new(b"sec", body, hashlib.sha256).hexdigest()
    assert verify_signature("sec", body, good)
    assert not verify_signature("sec", body, "sha256=00")
    assert not verify_signature("sec", body, None)
    assert not verify_signature("", body, good)


class FakeHttp:
    def __init__(self):
        self.calls = []

    def get(self, url, headers=None, timeout=None):
        self.calls.append(("GET", url))

        class R:
            status_code = 200
            content = b"IMG"

            def raise_for_status(self):
                pass

            def json(self):
                return {"url": "https://lookaside.example/m1", "mime_type": "image/jpeg"}
        return R()

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append(("POST", url, json))

        class R:
            status_code = 200

            def raise_for_status(self):
                pass

            def json(self):
                return {"messages": [{"id": "wamid.1"}]}
        return R()


def test_download_and_send():
    http = FakeHttp()
    m = MetaClient("tok", "PNID", http=http)
    data, mime = m.download_media("M1")
    assert data == b"IMG" and mime == "image/jpeg"
    assert http.calls[0][1].endswith("/M1") and http.calls[1][1] == "https://lookaside.example/m1"
    m.send("91999", {"type": "text", "text": "hi"})
    assert http.calls[-1][1].endswith("/PNID/messages") and http.calls[-1][2]["text"]["body"] == "hi"
