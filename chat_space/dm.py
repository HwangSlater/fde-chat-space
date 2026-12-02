"""1:1 채팅(DM). 공고와 상관없이 한 사람에게 묻고 답장을 읽는다. 로그인한 사람 이름으로 나간다.

기록을 따로 두지 않는다: 상대와의 DM은 Google이 찾아 주고, 고를 것은 내가 보낸 글 끝의 안내 줄에서 다시 읽는다.
"""

from __future__ import annotations

import hashlib
import re

from . import cards, guard, naming, texts
from .ports import GoogleError, LoginRequired
from .service import Service, ToolError

_HINT = re.compile(r"이 글에 답장으로 번호를 적어 주세요: (.+?)(?: \(필요하면|$)", re.M)


def _buttons_in(text: str) -> list[str]:
    m = _HINT.search(text or "")
    if not m:
        return []
    return [re.sub(r"^\d+\s+", "", part).strip() for part in m.group(1).split(" / ")]


class DirectMessages:
    def __init__(self, service: Service):
        self.sv = service

    def _check_email(self, email: str) -> str:
        if not guard.is_company_email(email, self.sv.s.company_domain):
            raise ToolError(f"회사 밖 이메일에는 1:1 채팅을 보내지 않습니다: {email}")
        return email.strip().lower()

    def send(self, email: str, text: str, grade: str, buttons: list[str] | None = None,
             request_key: str | None = None) -> dict:
        sv, buttons = self.sv, buttons or []
        email = self._check_email(email)
        blocked = guard.check_message(grade, [text, *buttons])
        if blocked:
            return {"blocked": blocked}
        body_text = text + cards.reply_hint(buttons, [])
        key = request_key or f"dm:{email}:{hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]}"
        try:
            space = sv._retry(sv.user.find_dm, email) or sv._retry(sv.user.setup_dm, email)
            mid = naming.message_id(key)
            if sv._retry(sv.bot.get_message, f"{space}/messages/{mid}"):
                return {"duplicate": f"{space}/messages/{mid}"}
            sv._pace(space)
            msg = sv._retry(sv.bot.create_message, space, {"text": body_text}, key, mid, None)
        except LoginRequired as e:
            return {"failed": f"로그인이 필요합니다: {e}", "paste": body_text}
        except GoogleError as e:
            return {"failed": f"Google이 거절했습니다: {e}", "paste": body_text}
        return {"sent": {"space": space, "message": msg["name"]}}

    def read(self, email: str, since: str | None = None) -> list[dict]:
        """상대가 보낸 글을 시간순으로. 바로 앞 내 글에 「답장으로 번호」 안내가 있으면 choice를 읽는다."""
        sv = self.sv
        email = self._check_email(email)
        space = sv._retry(sv.user.find_dm, email)
        if not space:
            return []
        their_id = sv._retry(sv.user.get_member, space, email)
        rows, asked = [], []
        for m in sorted(sv._retry(sv.user.list_messages, space, None, since), key=lambda x: x.create_time):
            if m.sender_id != their_id:  # 내가 보낸 글
                asked = _buttons_in(m.text)
                continue
            row = {"time": m.create_time, "who": email, "has_attachment": m.has_attachment,
                   "text": texts.QUOTE.format(text=m.text), "message": m.name}
            row["choice"] = cards.parse_choice(m.text, asked) if asked else None
            rows.append(row)
        return rows
