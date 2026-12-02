"""시험용 가짜 Google. 실제 API의 규칙 중 도구가 기대는 것만 흉내 낸다."""

from __future__ import annotations

import itertools

from chat_space.ports import ChatMessage, ClickEvent, GoogleError


class FakeGoogle:
    def __init__(self, domain="example.com", operator="haneul@example.com", as_user=False):
        self.as_user = as_user  # 참이면 서하늘 계정으로 글을 씀(버튼 없는 방식)
        self.domain, self.operator = domain, operator
        self.spaces: dict[str, dict] = {}
        self.members: dict[str, dict[str, str]] = {}   # space → email → users/번호
        self.messages: dict[str, dict] = {}
        self.threads: dict[tuple, str] = {}             # (space, key) → thread
        self.pins: list[str] = []
        self.folders: dict[str, dict] = {"root03": {"name": "03_공고별", "parent": None, "limited": False}}
        self.perms: dict[str, dict[str, str]] = {}
        self.files: dict[str, list[str]] = {}
        self.queue: list[ClickEvent] = []
        self.acked: list[str] = []
        self.fail_next: list[GoogleError] = []
        self.writes: list[str] = []
        self._n = itertools.count(1)
        self.app_added: set[str] = set()
        self.notified: list[tuple] = []
        self.texts: dict[tuple, str] = {}
        self.dms: dict[str, str] = {}

    def _uid(self, email):
        return "users/" + str(abs(hash(email)) % 10**9)

    def _maybe_fail(self):
        if self.fail_next:
            raise self.fail_next.pop(0)

    # ── 서하늘 계정 ──
    def setup_space(self, display_name, member_emails):
        self._maybe_fail()
        if any(s["displayName"] == display_name for s in self.spaces.values()):
            raise GoogleError("ALREADY_EXISTS", status=409)
        name = f"spaces/S{next(self._n)}"
        self.spaces[name] = {"name": name, "displayName": display_name, "spaceThreadingState": "THREADED_MESSAGES"}
        self.members[name] = {e: self._uid(e) for e in [self.operator, *member_emails]}
        return dict(self.spaces[name])

    def list_spaces(self):
        return [dict(s) for s in self.spaces.values()]

    def get_space(self, space):
        return dict(self.spaces[space])

    def rename_space(self, space, display_name):
        self.writes.append(space)
        self.spaces[space]["displayName"] = display_name

    def add_app(self, space):
        self.app_added.add(space)

    def get_member(self, space, email):
        return self.members[space].get(email.lower())

    def add_member(self, space, email):
        uid = self._uid(email.lower())
        self.members[space][email.lower()] = uid
        return uid

    def list_members(self, space):
        return [{"email": e, "user": u} for e, u in self.members[space].items()]

    def find_dm(self, email):
        return self.dms.get(email.lower())

    def setup_dm(self, email):
        name = f"spaces/D{next(self._n)}"
        self.dms[email.lower()] = name
        self.spaces[name] = {"name": name, "displayName": "", "spaceType": "DIRECT_MESSAGE"}
        self.members[name] = {self.operator: self._uid(self.operator), email.lower(): self._uid(email.lower())}
        return name

    def pin(self, message):
        self.pins.append(message)

    def list_messages(self, space, thread=None, since=None):
        out = []
        for m in self.messages.values():
            if m["space"] != space or (thread and m["thread"] != thread) or (since and m["time"] < since):
                continue
            out.append(ChatMessage(m["name"], m["thread"], m["sender"], m["bot"], m["body"]["text"], m["time"],
                                   m.get("attachment", False)))
        return out

    # ── 챗봇 ──
    def create_message(self, space, body, thread_key, message_id, thread_name=None):
        self._maybe_fail()
        if self.as_user:
            assert "cardsV2" not in body and "privateMessageViewer" not in body, "사람 계정은 버튼 · 비공개 글 불가"
        else:
            assert space in self.app_added, "챗봇이 방에 없음"
        name = f"{space}/messages/{message_id}"
        if name in self.messages:
            raise GoogleError("ALREADY_EXISTS", status=409)
        if "privateMessageViewer" in body:
            viewer = body["privateMessageViewer"]["name"]
            assert viewer in self.members[space].values(), "특정 사람에게만 보이는 글은 멤버에게만"
        for part in body["text"].split("<")[1:]:
            uid = part.split(">")[0]
            assert uid.startswith("users/") and "@" not in uid, "챗봇은 사용자 번호로만 멘션"
        thread = thread_name or self.threads.setdefault((space, thread_key), f"{space}/threads/T{next(self._n)}")
        self.writes.append(space)
        sender = self.members[space][self.operator] if self.as_user else "users/app"
        self.messages[name] = {"name": name, "space": space, "thread": thread, "body": body, "sender": sender,
                               "bot": not self.as_user, "time": f"2026-12-02T10:{len(self.messages):02d}:00"}
        return {"name": name, "thread": thread}

    def get_message(self, name):
        m = self.messages.get(name)
        return {"name": name} if m else None

    def update_message(self, name, body):
        self.writes.append(self.messages[name]["space"])
        self.messages[name]["body"] = body

    # 사람이 쓰는 것(시험에서 직접 부름)
    def human_reply(self, space, thread, email, text, time, attachment=False):
        name = f"{space}/messages/h{next(self._n)}"
        self.messages[name] = {"name": name, "space": space, "thread": thread, "body": {"text": text},
                               "sender": self.members[space][email], "bot": False, "time": time,
                               "attachment": attachment}
        return name

    def click(self, space, message, email, button, time, inputs=None, event_id=None):
        req = next(p["value"] for p in self._params(message) if p["key"] == "req")
        self.queue.append(ClickEvent(event_id or f"e{next(self._n)}", time, space, message,
                                     self.members[space][email], email, {"req": req, "btn": button}, inputs or {}))

    def _params(self, message):
        card = self.messages[message]["body"]["cardsV2"][0]["card"]
        for w in card["sections"][0]["widgets"]:
            if "buttonList" in w:
                return w["buttonList"]["buttons"][0]["onClick"]["action"]["parameters"]

    # ── 버튼 보관함 ──
    def pull(self):
        return list(self.queue)

    def ack(self, ids):
        self.acked += ids
        self.queue = [e for e in self.queue if e.event_id not in ids]

    # ── 드라이브 ──
    def find_child(self, parent, name):
        return next((k for k, f in self.folders.items() if f["parent"] == parent and f["name"] == name), None)

    def create_folder(self, parent, name, limited):
        fid = f"F{next(self._n)}"
        self.folders[fid] = {"name": name, "parent": parent, "limited": limited}
        self.files[fid] = []
        return fid

    def grant(self, folder, email, role, notify=False):
        self.perms.setdefault(folder, {})[email.lower()] = role
        if notify:
            self.notified.append((folder, email.lower()))

    def list_files(self, folder):
        return list(self.files.get(folder, []))

    def list_child_folders(self, parent):
        return [(k, f["name"]) for k, f in self.folders.items() if f["parent"] == parent]

    def read_text(self, folder, name):
        return self.texts.get((folder, name))

    def write_text(self, folder, name, text):
        self.texts[(folder, name)] = text

    def can_open(self, folder, email):
        """권한을 끊은 폴더면 그 폴더의 직접 권한만, 아니면 위 폴더를 따라 올라가며 본다."""
        email = email.lower()
        if email == self.operator:
            return True
        f = folder
        while f:
            if email in self.perms.get(f, {}):
                return True
            if self.folders[f]["limited"]:
                return False
            f = self.folders[f]["parent"]
        return False
