"""실제 Google 드라이브 권한 동작(12/2 E2E에서 찾은 것): 물려받은 권한은 고칠 수 없고 새로 줘야 한다."""
from chat_space.google_impl import GoogleDrive


class _Req:
    def __init__(self, fn):
        self.fn = fn

    def execute(self, **_):
        return self.fn()


class _Perms:
    def __init__(self, perms):
        self.perms, self.calls = perms, []

    def list(self, **kw):
        return _Req(lambda: {"permissions": self.perms})

    def update(self, fileId, permissionId, body, **kw):
        self.calls.append(("update", permissionId, body["role"]))
        p = next(p for p in self.perms if p["id"] == permissionId)
        if all(d.get("inherited") for d in p.get("permissionDetails", [])):
            raise AssertionError("404 Permission not found")   # 실제 Google이 하는 것
        return _Req(lambda: {})

    def create(self, fileId, body, **kw):
        self.calls.append(("create", body["emailAddress"], body["role"]))
        return _Req(lambda: {})


def _drive(perms):
    d = GoogleDrive.__new__(GoogleDrive)
    p = _Perms(perms)
    d.drive = type("D", (), {"permissions": lambda self: p})()
    return d, p


def test_물려받은_보기_권한만_있으면_새로_준다():
    d, p = _drive([{"id": "x1", "emailAddress": "eunjae@example.com", "role": "reader",
                    "permissionDetails": [{"role": "reader", "inherited": True}]}])
    d.grant("f", "eunjae@example.com", "writer")
    assert p.calls == [("create", "eunjae@example.com", "writer")]


def test_직접_준_권한은_고친다():
    d, p = _drive([{"id": "x2", "emailAddress": "eunjae@example.com", "role": "writer",
                    "permissionDetails": [{"role": "reader", "inherited": True}, {"role": "writer", "inherited": False}]}])
    d.grant("f", "eunjae@example.com", "reader")
    assert p.calls == [("update", "x2", "reader")]


def test_같은_권한이면_아무것도_안_한다():
    d, p = _drive([{"id": "x3", "emailAddress": "doyun@example.com", "role": "reader"}])
    d.grant("f", "doyun@example.com", "reader")
    assert p.calls == []
