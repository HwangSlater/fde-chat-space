"""채팅방 도구의 본체: 방 · 폴더 만들기, 초대, 올릴 곳 준비, 글 보내기, 요청 · 공고 고치기, 닫기.

읽기(read_thread · 버튼 반영)는 reading.py, 매일 알림은 daily.py.
"""

from __future__ import annotations

import hashlib
import re
import time
from datetime import datetime

from . import cards, guard, naming, texts
from .config import DRIVE_FOLDER_URL, RETRY_COUNT, SPACE_WRITE_INTERVAL_SEC
from .ports import ChatBot, ChatUser, Clicks, Drive, GoogleError, LoginRequired
from .settings import Settings
from .store import Store, new_bid

GRADE_FOLDER = {"T1": "취합_T1", "T2": "취합_T2", "T3": "취합_T3", "T4": "취합_T3"}
LIMITED_GRADES = {"T1", "T2"}
BID_SUBFOLDERS = [("공고원문", False), ("취합_T1", False), ("취합_T2", False), ("취합_T3", False), ("초안·최종본", True)]


def safe_reasons(reasons: list[str]) -> list[str]:
    """대표 확인 이유 중 회사 신용등급(T1)에서 나온 정량 감점 숫자는 채팅방에 쓰지 않는다(통합본 5.3)."""
    return ["정량 감점 확인 필요(자세한 값은 추천 테이블)" if r.startswith("정량") else r for r in reasons]


class ToolError(Exception):
    """스킬에게 그대로 보여 줄 실패(이유가 한국어 문장)."""


class Service:
    def __init__(self, settings: Settings, store: Store, user: ChatUser, bot: ChatBot, drive: Drive,
                 clicks: Clicks | None = None, now=datetime.now, sleep=time.sleep):
        self.s, self.store, self.user, self.bot, self.drive, self.clicks = settings, store, user, bot, drive, clicks
        self.now, self.sleep = now, sleep
        self._last_write: dict[str, float] = {}

    # ── 공통 ──
    def _pace(self, space: str) -> None:
        """방 하나에 쓰기는 초당 1번."""
        last = self._last_write.get(space)
        if last is not None:
            gap = SPACE_WRITE_INTERVAL_SEC - (time.monotonic() - last)
            if gap > 0:
                self.sleep(gap)
        self._last_write[space] = time.monotonic()

    def _retry(self, fn, *args, **kwargs):
        for attempt in range(RETRY_COUNT + 1):
            try:
                return fn(*args, **kwargs)
            except LoginRequired:
                raise
            except GoogleError as e:
                if not e.retry or attempt == RETRY_COUNT:
                    raise
                self.sleep(2 ** attempt)

    def _bid(self, space_or_bid: str) -> dict:
        bid = self.store.load(space_or_bid) or self.store.find_by_space(space_or_bid)
        if not bid:
            raise ToolError(f"채팅방을 찾지 못했습니다: {space_or_bid}. 채팅방 링크나 공고번호를 확인해 주세요.")
        return bid

    @staticmethod
    def logical_thread(bid: dict, thread: str) -> str:
        """스레드 ID(`spaces/…/threads/…`)를 받으면 스레드 이름(`승인`, `자료:CUR-003`)으로 바꾼다."""
        if not thread.startswith("spaces/"):
            return thread
        key = next((k for k, v in bid["threads"].items() if v == thread), None)
        if not key:
            raise ToolError(f"모르는 스레드입니다: {thread}")
        return key.split(":", 1)[1]

    def _member_id(self, bid: dict, email: str) -> str | None:
        email = email.lower()
        if email in bid["members"]:
            return bid["members"][email]
        uid = self._retry(self.user.get_member, bid["space"], email)
        if uid:
            bid["members"][email] = uid
        return uid

    # ── 찾기 · 만들기 ──
    def find_bid_space(self, key: str) -> dict:
        people = {"operator_email": self.s.operator_email, "ceo_email": self.s.ceo_email}
        bid = self.store.load(key) or self.store.find_by_space(key)
        if not bid:
            return {"found": False, **people}
        return {"found": True, "space": bid["space"], "name": bid["name"], "closed": bid["closed"],
                "buttons": self.clicks is not None, **people}

    def create_bid_space(self, info: dict) -> dict:
        bid_no = info["bid_no"]
        try:
            deadline = datetime.fromisoformat(str(info.get("deadline", "")).strip())
        except ValueError:
            raise ToolError("입찰마감을 모릅니다(미확인). 공고문에서 마감 일시를 확인해 알려 주세요.") from None
        info = dict(info, ceo_reasons=safe_reasons(info.get("ceo_reasons") or []))
        with self.store.locked():
            bid = self.store.load(bid_no) or new_bid(bid_no)
            bid["info"], bid["deadline"] = info, deadline.isoformat()
            bid.setdefault("owner_email", self.s.operator_email.lower())  # 이 공고를 맡은 사람(채팅방을 만든 사람)
            steps = bid["done_steps"]
            if not bid["space"]:
                name = naming.space_name(bid_no, info["title"], deadline)
                if guard.check_space_name(name):
                    raise ToolError("공고명에 개인정보로 보이는 숫자가 있어 채팅방을 만들지 않았습니다.")
                existing = next((s for s in self._retry(self.user.list_spaces)
                                 if naming.bid_no_of(s.get("displayName", "")) == bid_no), None)
                try:
                    space = existing or self._retry(self.user.setup_space, name, [self.s.ceo_email])
                except GoogleError as e:
                    if e.status == 409:
                        raise ToolError(f"같은 이름의 채팅방이 이미 있습니다: {name}. 다른 PC에서 만든 방이면 이름을 바꾸거나 지운 뒤 다시 해 주세요.") from e
                    raise
                if space.get("spaceThreadingState") not in (None, "THREADED_MESSAGES"):
                    raise ToolError("스레드형이 아닌 채팅방이 만들어졌습니다. 관리 콘솔 설정을 확인해 주세요.")
                bid["space"], bid["name"] = space["name"], space.get("displayName", name)
                self.store.save(bid)
            if "app" not in steps and self.clicks is not None:  # 챗봇은 버튼 방식에서만
                self._retry(self.user.add_app, bid["space"])
                steps.append("app")
            for email in (bid["owner_email"], self.s.ceo_email):
                self._member_id(bid, email)
            self._make_folders(bid)
            self.store.save(bid)
            if "overview" not in steps:
                text = self._overview_text(info, deadline)
                msg = self._send(bid, "개요", {"text": text}, f"{bid_no}:개요:1")
                bid["threads"][naming.thread_key(bid_no, "개요")] = msg["thread"]
                bid["overview"] = msg["name"]
                steps.append("overview")
                self.store.save(bid)
            pin_note = None
            if "pin" not in steps:
                try:
                    self._retry(self.user.pin, bid["overview"])
                    steps.append("pin")
                except GoogleError as e:  # 고정은 없어도 흐름이 돌아감. 다음에 부를 때 다시 해 봄
                    pin_note = f"공고 개요를 고정하지 못했습니다: {e}"
            self.store.save(bid)
        result = {"space": bid["space"], "name": bid["name"], "folder": DRIVE_FOLDER_URL + bid["folders"]["root"],
                  "ceo_reasons_safe": info["ceo_reasons"]}
        if pin_note:
            result["note"] = pin_note
        return result

    def _overview_text(self, info: dict, deadline: datetime) -> str:
        reasons = info.get("ceo_reasons") or []
        return texts.OVERVIEW.format(
            bid_no=info["bid_no"], title=info["title"], agency=info.get("agency", "미확인"),
            budget_band=info.get("budget_band", "미확인"), deadline=deadline,
            dday=(deadline.date() - self.now().date()).days,
            score=info.get("score", "미확인"), grade=info.get("grade", ""),
            ceo_review=("필요 · " + ", ".join(reasons)) if reasons else "필요 없음",
            history=info.get("history", "같은 유형 이력 없음"), url=info.get("url", ""))

    def _make_folders(self, bid: dict) -> None:
        f = bid["folders"]
        if "root" not in f:
            f["root"] = (self._retry(self.drive.find_child, self.s.bids_root_folder, bid["bid_no"])
                         or self._retry(self.drive.create_folder, self.s.bids_root_folder, bid["bid_no"], False))
            self._retry(self.drive.grant, f["root"], self.s.ceo_email, "reader")
        for name, limited in BID_SUBFOLDERS:
            if name in f:
                continue
            f[name] = (self._retry(self.drive.find_child, f["root"], name)
                       or self._retry(self.drive.create_folder, f["root"], name, limited))
            if limited:
                self._retry(self.drive.grant, f[name], self.s.ceo_email, "reader")

    # ── 멤버 ──
    def list_members(self, space: str) -> list[dict]:
        return self._retry(self.user.list_members, self._bid(space)["space"])

    def invite_member(self, space: str, email: str) -> dict:
        if not guard.is_company_email(email, self.s.company_domain):
            raise ToolError(f"회사 밖 이메일은 초대하지 않습니다: {email}")
        with self.store.locked():
            bid = self._bid(space)
            uid = self._member_id(bid, email) or self._retry(self.user.add_member, bid["space"], email)
            bid["members"][email.lower()] = uid
            self._retry(self.drive.grant, bid["folders"]["root"], email, "reader")
            self.store.save(bid)
        return {"invited": email, "user": uid}

    # ── 올릴 곳 ──
    def prepare_upload_folder(self, space: str, asset_id: str, grade: str, owner_email: str) -> dict:
        if grade not in GRADE_FOLDER:
            raise ToolError("등급은 T1 · T2 · T3 · T4 중 하나여야 합니다.")
        if not guard.is_company_email(owner_email, self.s.company_domain):
            raise ToolError(f"회사 밖 이메일에는 폴더 권한을 주지 않습니다: {owner_email}")
        with self.store.locked():
            bid = self._bid(space)
            parent = bid["folders"][GRADE_FOLDER[grade]]
            mat = bid["materials"].get(asset_id)
            if not mat:
                folder = (self._retry(self.drive.find_child, parent, asset_id)
                          or self._retry(self.drive.create_folder, parent, asset_id, grade in LIMITED_GRADES))
                if grade in LIMITED_GRADES:
                    self._retry(self.drive.grant, folder, self.s.ceo_email, "reader")
                mat = {"folder": folder, "grade": grade, "owner": owner_email.lower()}
                bid["materials"][asset_id] = mat
            # 버튼 없는 방식(서하늘 이름)은 「담당자에게만 보이는 글」이 없어서, T1 · T2 링크는 드라이브 공유 메일로 간다
            notify = self.clicks is None and grade in LIMITED_GRADES
            self._retry(self.drive.grant, mat["folder"], owner_email, "writer", notify)
            mat["owner"] = owner_email.lower()
            self.store.save(bid)
        name = f"03_공고별 / {bid['bid_no']} / {GRADE_FOLDER[grade]} / {asset_id}"
        return {"folder_name": name, "link": DRIVE_FOLDER_URL + mat["folder"]}

    # ── 보내기 ──
    def _send(self, bid: dict, thread: str, body: dict, request_key: str) -> dict:
        key = naming.thread_key(bid["bid_no"], thread)
        mid = naming.message_id(request_key)
        self._pace(bid["space"])
        msg = self._retry(self.bot.create_message, bid["space"], body, key, mid, bid["threads"].get(key))
        # 도구가 보낸 글(다시 알림 · 기한 지남 등)은 나중에 스레드를 읽을 때 사람 답장으로 보지 않게 적어 둔다(12/2 E2E)
        name = (msg or {}).get("name") if isinstance(msg, dict) else None
        if name and name not in bid.setdefault("sent", []):
            bid["sent"].append(name)
        return msg

    def post_message(self, space: str, thread: str, text: str, grade: str, mention: list[str] | None = None,
                     buttons: list[str] | None = None, inputs: list[dict] | None = None,
                     answerers: list[str] | None = None, request: dict | None = None,
                     private_note: str | None = None, private_to: str | None = None,
                     request_key: str | None = None) -> dict:
        mention, buttons, inputs = mention or [], buttons or [], inputs or []
        names = {e.lower(): e.split("@")[0] for e in mention}
        try:
            with self.store.locked():
                return self._post(space, thread, text, grade, mention, buttons, inputs, answerers or [],
                                  request, private_note, private_to, request_key, names)
        except LoginRequired as e:
            return {"failed": f"Google 로그인이 필요합니다. 「chat-space 로그인」을 다시 해 주세요. ({e})",
                    "paste": cards.paste_text(text, names)}
        except GoogleError as e:
            return {"failed": f"Google이 거절했습니다: {e}", "paste": cards.paste_text(text, names)}

    def _post(self, space, thread, text, grade, mention, buttons, inputs, answerers, request,
              private_note, private_to, request_key, names) -> dict:
        bid = self._bid(space)
        if bid["closed"]:
            raise ToolError("닫힌 채팅방에는 글을 보내지 않습니다.")
        # 본문의 {@이메일} 자리는 mention에 없어도 멘션으로 본다(자리 글자가 그대로 나가지 않게)
        mention = list(mention) + [e for e in re.findall(r"\{@([^}]+)\}", text)
                                   if e.strip().lower() not in {x.lower() for x in mention}]
        mention = [e.strip() for e in mention]
        thread = self.logical_thread(bid, thread)
        key = naming.thread_key(bid["bid_no"], thread)
        if key not in bid["threads"] and not text.lstrip().startswith(naming.expected_header(thread)):
            raise ToolError(f"새 스레드의 첫 줄은 「{naming.expected_header(thread)}」로 시작해야 합니다.")
        texts_to_check = [text, *buttons] + [i.get("label", "") for i in inputs] + \
            [o for i in inputs for o in i.get("options", [])]
        blocked = guard.check_message(grade, texts_to_check)
        if private_note:
            blocked += guard.check_personal(private_note)
        if blocked:
            return {"blocked": blocked}
        bad = [e for e in mention + answerers + ([private_to] if private_to else [])
               if not guard.is_company_email(e, self.s.company_domain)]
        if bad:
            raise ToolError(f"회사 밖 이메일이 있습니다: {', '.join(bad)}")
        ids = {e.lower(): self._member_id(bid, e) for e in set(mention + answerers + ([private_to] if private_to else []))}
        not_members = [e for e, uid in ids.items() if not uid]
        if not_members:
            return {"not_members": not_members}
        if request:
            missing = [a for a in request["asset_ids"] if a not in bid["materials"]]
            if missing:
                return {"no_folder": missing}
        # 키를 안 주면 스레드 + 본문으로 만든다: 같은 글을 두 번 부르면 한 번만 나감.
        request_key = request_key or f"{key}:{hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]}"
        if request_key in {m.get("request_key") for m in bid["messages"].values()}:
            first = next(n for n, m in bid["messages"].items() if m.get("request_key") == request_key)
            return {"duplicate": first}
        found = self._retry(self.bot.get_message, f"{bid['space']}/messages/{naming.message_id(request_key)}")
        if found:
            return {"duplicate": found["name"]}
        rendered = cards.render_mentions(text, {e.lower(): ids[e.lower()] for e in mention})
        if self.clicks is None:  # 버튼 없는 방식: 답장으로 받는다(D8)
            rendered += cards.reply_hint(buttons, inputs)
            body = {"text": rendered}
        else:
            body = cards.build_body(rendered, request_key, buttons, inputs)
        msg = self._send(bid, thread, body, request_key)
        bid["threads"][key] = msg["thread"]
        bid["messages"][msg["name"]] = {
            "request_key": request_key, "thread": key, "text": rendered, "cards": body.get("cardsV2"),
            "answerers": [ids[e.lower()] for e in answerers], "mentions": [ids[e.lower()] for e in mention],
            "buttons": buttons, "final": None, "time": self.now().isoformat()}
        if request:
            self._record_request(bid, request, request_key, msg["name"], key)
        result = {"sent": {"space": bid["space"], "thread": msg["thread"], "message": msg["name"]}}
        if private_note and self.clicks is None:
            result["private_note"] = "보내지 않음: 담당자에게만 보이는 글은 챗봇만 보낼 수 있습니다. T1 · T2 폴더 링크는 드라이브 공유 메일로 담당자에게 갔습니다."
        elif private_note and private_to:
            self._send(bid, thread, {"text": private_note, "privateMessageViewer": {"name": ids[private_to.lower()]}},
                       request_key + ":private")
            result["private_sent"] = private_to
        self.store.save(bid)
        return result

    def _record_request(self, bid, request, request_key, message, thread_key) -> None:
        for other in bid["requests"].values():
            if other["state"] == "open" and set(other["asset_ids"]) & set(request["asset_ids"]):
                other["state"] = "replaced"
        snapshot = {a: self._retry(self.drive.list_files, bid["materials"][a]["folder"]) for a in request["asset_ids"]}
        bid["requests"][request_key] = {
            "asset_ids": request["asset_ids"], "name": request["name"], "owner": request["owner"].lower(),
            "due": request["due"], "log_link": request.get("log_link"), "message": message, "thread": thread_key,
            "snapshot": snapshot, "state": "open", "final_button": None, "reminded": False,
            "escalated": False, "negative_noticed": False}

    # ── 고치기 · 닫기 ──
    def update_request(self, request_key: str, due: str | None = None, state: str | None = None) -> dict:
        if state not in (None, "received", "closed"):
            raise ToolError("상태는 received(받음) 또는 closed(끝)만 됩니다.")
        with self.store.locked():
            bid = next((b for b in self.store.all_bids() if request_key in b["requests"]), None)
            if not bid:
                raise ToolError(f"요청을 찾지 못했습니다: {request_key}")
            req = bid["requests"][request_key]
            if due:
                req["due"], req["reminded"], req["escalated"] = due, False, False
            if state:
                req["state"] = state
            if state == "received":
                for a in req["asset_ids"]:
                    self._retry(self.drive.grant, bid["materials"][a]["folder"], req["owner"], "reader")
            self.store.save(bid)
        return {"request": request_key, "state": req["state"], "due": req["due"]}

    def update_bid(self, space: str, deadline: str | None = None, title: str | None = None) -> dict:
        with self.store.locked():
            bid = self._bid(space)
            if deadline:
                try:
                    bid["deadline"] = datetime.fromisoformat(str(deadline).strip()).isoformat()
                except ValueError:
                    raise ToolError("입찰마감 날짜를 읽지 못했습니다. 2026-12-10T18:00 꼴로 알려 주세요.") from None
                bid["notices"] = [n for n in bid["notices"] if not n.startswith("dday:")]
            if title:
                bid["info"]["title"] = title
            name = naming.space_name(bid["bid_no"], bid["info"].get("title", ""), datetime.fromisoformat(bid["deadline"]))
            if guard.check_space_name(name):   # 만들 때와 같이: 공고명에 개인정보로 보이는 숫자가 있으면 바꾸지 않음
                raise ToolError("새 공고명에 개인정보로 보이는 숫자가 있어 채팅방 이름을 바꾸지 않았습니다.")
            if bid["closed"] in naming.CLOSED_SUFFIX:   # 닫힌 방이면 「 · 종료」 표시를 지키며 바꿈
                name = naming.closed_name(name, bid["closed"])
            if name != bid["name"]:
                self._pace(bid["space"])
                self._retry(self.user.rename_space, bid["space"], name)
                bid["name"] = name
            self.store.save(bid)
        return {"name": bid["name"], "deadline": bid["deadline"]}
