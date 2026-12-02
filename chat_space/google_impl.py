"""실제 Google 연결(ports.py 모양을 따름). 1단계에서 실제 계정으로 확인한다."""

from __future__ import annotations

import io
import json
from datetime import datetime

from google.auth.exceptions import RefreshError
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseUpload

from .ports import ChatMessage, ClickEvent, GoogleError, LoginRequired

FOLDER_MIME = "application/vnd.google-apps.folder"
RETRY_STATUS = {429, 500, 502, 503, 504}


def _call(request):
    try:
        return request.execute(num_retries=0)
    except RefreshError as e:
        raise LoginRequired(f"로그인이 만료됐습니다: {e}") from e
    except HttpError as e:
        status = e.resp.status if e.resp else None
        raise GoogleError(f"{status} {e.reason}", retry=status in RETRY_STATUS, status=status) from e
    except (ConnectionError, TimeoutError, OSError) as e:
        raise GoogleError(f"연결 실패: {e}", retry=True) from e


def _direct(perm: dict) -> bool:
    """이 파일에 직접 준 권한인가. 내용이 없으면(옛 응답) 직접 준 것으로 본다."""
    details = perm.get("permissionDetails") or []
    return not details or any(not d.get("inherited") for d in details)


def _pages(make, key):
    token = None
    while True:
        resp = _call(make(token))
        yield from resp.get(key, [])
        token = resp.get("nextPageToken")
        if not token:
            return


def _rfc3339(when: str | None) -> str | None:
    if not when:
        return None
    t = datetime.fromisoformat(when)
    return (t if t.tzinfo else t.astimezone()).isoformat()


class GoogleChatUser:
    def __init__(self, creds):
        self.chat = build("chat", "v1", credentials=creds, cache_discovery=False)

    def setup_space(self, display_name, member_emails):
        body = {"space": {"spaceType": "SPACE", "displayName": display_name, "externalUserAllowed": False},
                "memberships": [{"member": {"name": f"users/{e}", "type": "HUMAN"}} for e in member_emails]}
        return _call(self.chat.spaces().setup(body=body))

    def list_spaces(self):
        # 데모 조직에서 spaces.list가 403을 돌려줌(12/2 실측). 없으면 이 PC의 기록으로만 찾는다
        try:
            return list(_pages(lambda t: self.chat.spaces().list(filter='spaceType = "SPACE"', pageToken=t), "spaces"))
        except GoogleError as e:
            if e.status == 403:
                return []
            raise

    def get_space(self, space):
        return _call(self.chat.spaces().get(name=space))

    def rename_space(self, space, display_name):
        _call(self.chat.spaces().patch(name=space, updateMask="displayName", body={"displayName": display_name}))

    def add_app(self, space):
        try:
            _call(self.chat.spaces().members().create(parent=space, body={"member": {"name": "users/app", "type": "BOT"}}))
        except GoogleError as e:
            if e.status != 409:  # 이미 들어가 있음
                raise

    def get_member(self, space, email):
        try:
            m = _call(self.chat.spaces().members().get(name=f"{space}/members/{email}"))
            if m.get("state") == "NOT_A_MEMBER":  # 방에 없는 사람도 404가 아니라 이 상태로 옴(12/2 실측)
                return None
            return m.get("member", {}).get("name")
        except GoogleError as e:
            if e.status == 404:
                return None
            raise

    def add_member(self, space, email):
        body = {"member": {"name": f"users/{email}", "type": "HUMAN"}}
        m = _call(self.chat.spaces().members().create(parent=space, body=body))
        if not m.get("member", {}).get("name"):
            raise GoogleError(f"초대했지만 사용자 번호를 받지 못했습니다: {email}")
        return m["member"]["name"]

    def list_members(self, space):
        return [{"user": m.get("member", {}).get("name"), "display": m.get("member", {}).get("displayName"),
                 "role": m.get("role")}
                for m in _pages(lambda t: self.chat.spaces().members().list(parent=space, pageToken=t), "memberships")]

    def pin(self, message):
        space = message.split("/messages/")[0]
        pins = getattr(self.chat.spaces(), "messagePins", None)
        if pins is None:
            raise GoogleError("이 Chat API 버전에는 글 고정이 없습니다.")
        _call(pins().create(parent=space, body={"message": message}))

    def find_dm(self, email):
        try:
            return _call(self.chat.spaces().findDirectMessage(name=f"users/{email}")).get("name")
        except GoogleError as e:
            if e.status in (403, 404):
                return None
            raise

    def setup_dm(self, email):
        body = {"space": {"spaceType": "DIRECT_MESSAGE"},
                "memberships": [{"member": {"name": f"users/{email}", "type": "HUMAN"}}]}
        return _call(self.chat.spaces().setup(body=body))["name"]

    def list_messages(self, space, thread=None, since=None):
        parts = []
        if thread:
            parts.append(f"thread.name = {thread}")
        if since:
            parts.append(f'createTime > "{_rfc3339(since)}"')
        flt = " AND ".join(parts) or None
        out = []
        for m in _pages(lambda t: self.chat.spaces().messages().list(parent=space, filter=flt, pageSize=1000,
                                                                     pageToken=t), "messages"):
            sender = m.get("sender", {})
            out.append(ChatMessage(m["name"], m.get("thread", {}).get("name", ""), sender.get("name", ""),
                                   sender.get("type") == "BOT", m.get("text", ""), m.get("createTime", ""),
                                   bool(m.get("attachment"))))
        return out


class GoogleChatBot:
    def __init__(self, creds):
        self.chat = build("chat", "v1", credentials=creds, cache_discovery=False)

    def create_message(self, space, body, thread_key, message_id, thread_name=None):
        # 이미 아는 스레드면 이름으로 이어 쓴다(사람 계정은 threadKey를 쓸 수 있는지 문서에 없음)
        thread = {"name": thread_name} if thread_name else {"threadKey": thread_key}
        req = self.chat.spaces().messages().create(
            parent=space, body={**body, "thread": thread}, messageId=message_id,
            messageReplyOption="REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD")
        resp = _call(req)
        return {"name": resp["name"], "thread": resp.get("thread", {}).get("name", "")}

    def get_message(self, name):
        try:
            return _call(self.chat.spaces().messages().get(name=name))
        except GoogleError as e:
            if e.status in (403, 404):  # 없는 글은 사람 계정에 403으로 옴(12/2 실측)
                return None
            raise

    def update_message(self, name, body):
        full = {"text": body.get("text", ""), "cardsV2": body.get("cardsV2", [])}
        _call(self.chat.spaces().messages().patch(name=name, updateMask="text,cardsV2", body=full))


class GoogleChatUserPoster(GoogleChatBot):
    """버튼 없는 방식: 서하늘 계정으로 글을 쓴다(12/2 결정). 버튼 · 비공개 글은 서비스가 미리 뺀다."""


class GoogleDrive:
    def __init__(self, creds):
        self.drive = build("drive", "v3", credentials=creds, cache_discovery=False)

    def _list(self, q):
        return list(_pages(lambda t: self.drive.files().list(
            q=q, fields="nextPageToken, files(id)", supportsAllDrives=True, includeItemsFromAllDrives=True,
            pageToken=t), "files"))

    def find_child(self, parent, name):
        safe = name.replace("\\", "\\\\").replace("'", "\\'")
        hits = self._list(f"'{parent}' in parents and name = '{safe}' and mimeType = '{FOLDER_MIME}' and trashed = false")
        return hits[0]["id"] if hits else None

    def create_folder(self, parent, name, limited):
        folder = _call(self.drive.files().create(
            body={"name": name, "mimeType": FOLDER_MIME, "parents": [parent]}, fields="id", supportsAllDrives=True))
        fid = folder["id"]
        # 편집자가 다시 공유하지 못하게(내 드라이브에서만 적용, 공유 드라이브는 Google이 무시)
        _call(self.drive.files().update(fileId=fid, body={"writersCanShare": False}, supportsAllDrives=True))
        if limited:
            _call(self.drive.files().update(fileId=fid, body={"inheritedPermissionsDisabled": True},
                                            supportsAllDrives=True))
        return fid

    def grant(self, folder, email, role, notify=False):
        perms = _call(self.drive.permissions().list(
            fileId=folder, fields="permissions(id,emailAddress,role,permissionDetails)",
            supportsAllDrives=True)).get("permissions", [])
        # 부모에서 물려받은 권한은 이 폴더에서 고칠 수 없다(고치면 404 Permission not found, 12/2 E2E).
        # 이 폴더에 직접 준 권한만 「내 권한」으로 보고, 없으면 새로 준다
        mine = next((p for p in perms if (p.get("emailAddress") or "").lower() == email.lower() and _direct(p)), None)
        if mine and mine["role"] == role:
            return
        if mine:
            _call(self.drive.permissions().update(fileId=folder, permissionId=mine["id"], body={"role": role},
                                                  supportsAllDrives=True))
            return
        _call(self.drive.permissions().create(
            fileId=folder, body={"type": "user", "role": role, "emailAddress": email},
            sendNotificationEmail=notify, supportsAllDrives=True))

    def list_files(self, folder):
        # 기록 파일(_채팅방기록.json)은 담당자가 올린 파일이 아니므로 뺀다
        return [f["id"] for f in self._list(f"'{folder}' in parents and trashed = false and not name contains '_채팅방기록'")]

    def list_child_folders(self, parent):
        return [(f["id"], f["name"]) for f in _pages(lambda t: self.drive.files().list(
            q=f"'{parent}' in parents and mimeType = '{FOLDER_MIME}' and trashed = false",
            fields="nextPageToken, files(id,name)", supportsAllDrives=True, includeItemsFromAllDrives=True,
            pageToken=t), "files")]

    def _file_id(self, folder, name):
        safe = name.replace("\\", "\\\\").replace("'", "\\'")
        hits = self._list(f"'{folder}' in parents and name = '{safe}' and trashed = false")
        return hits[0]["id"] if hits else None

    def read_text(self, folder, name):
        fid = self._file_id(folder, name)
        if not fid:
            return None
        data = _call(self.drive.files().get_media(fileId=fid, supportsAllDrives=True))
        return data.decode("utf-8") if isinstance(data, bytes) else data

    def write_text(self, folder, name, text):
        media = MediaIoBaseUpload(io.BytesIO(text.encode("utf-8")), mimetype="application/json", resumable=False)
        fid = self._file_id(folder, name)
        if fid:
            _call(self.drive.files().update(fileId=fid, media_body=media, supportsAllDrives=True))
        else:
            _call(self.drive.files().create(body={"name": name, "parents": [folder]}, media_body=media,
                                            fields="id", supportsAllDrives=True))


class PubSubClicks:
    """챗봇의 Pub/Sub 구독에서 버튼 누름을 꺼낸다. 서하늘 계정 권한으로 읽는다."""

    def __init__(self, creds, subscription: str):
        from google.cloud import pubsub_v1
        self.client = pubsub_v1.SubscriberClient(credentials=creds)
        self.subscription = subscription
        self._ack_ids: dict[str, str] = {}

    def pull(self):
        resp = self.client.pull(request={"subscription": self.subscription, "max_messages": 100}, timeout=10)
        events = []
        for rm in resp.received_messages:
            self._ack_ids[rm.message.message_id] = rm.ack_id
            try:
                ev = json.loads(rm.message.data.decode("utf-8"))
            except ValueError:
                continue
            if ev.get("type") != "CARD_CLICKED":
                events.append(ClickEvent(rm.message.message_id, "", "", "", "", "", {}))  # 버튼이 아니면 지우기만
                continue
            common = ev.get("common", {})
            if isinstance(common.get("parameters"), dict):
                params = dict(common["parameters"])
            else:
                params = {p["key"]: p["value"] for p in ev.get("action", {}).get("parameters", [])}
            inputs = {k: (v.get("stringInputs", {}).get("value") or [""])[0]
                      for k, v in common.get("formInputs", {}).items()}
            events.append(ClickEvent(rm.message.message_id, ev.get("eventTime", ""), ev.get("space", {}).get("name", ""),
                                     ev.get("message", {}).get("name", ""), ev.get("user", {}).get("name", ""),
                                     ev.get("user", {}).get("email", ""), params, inputs))
        return events

    def ack(self, event_ids):
        ids = [self._ack_ids.pop(i) for i in event_ids if i in self._ack_ids]
        if ids:
            self.client.acknowledge(request={"subscription": self.subscription, "ack_ids": ids})
