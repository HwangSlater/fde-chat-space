"""기존 스페이스(이미 있는 아무 채팅방)에 바로 쓰고 읽기. 로그인한 사람이 멤버인 방이면 된다.

기록을 따로 두지 않는다. 방은 링크나 `spaces/…`로 받고, 고를 것은 내가 보낸 글 끝의 안내 줄에서 다시 읽는다.
"""

from __future__ import annotations

import hashlib
import re

from . import cards, guard, naming, texts
from .dm import _buttons_in
from .ports import GoogleError, LoginRequired
from .service import Service, ToolError

# https://mail.google.com/chat/u/0/#chat/space/AAAA · https://chat.google.com/room/AAAA · spaces/AAAA
_LINK = re.compile(r"(?:spaces/|#chat/space/|/room/|/space/)([A-Za-z0-9_-]+)")


def space_name(ref: str) -> str:
    m = _LINK.search((ref or "").strip())
    if not m:
        raise ToolError("스페이스 링크나 이름(spaces/…)을 알아보지 못했습니다. 채팅방 주소를 그대로 붙여 넣어 주세요.")
    return "spaces/" + m.group(1)


class OpenSpaces:
    def __init__(self, service: Service):
        self.sv = service

    def send(self, space: str, text: str, grade: str, mention: list[str] | None = None,
             buttons: list[str] | None = None, thread: str | None = None, request_key: str | None = None) -> dict:
        sv, mention, buttons = self.sv, mention or [], buttons or []
        space = space_name(space)
        bad = [e for e in mention if not guard.is_company_email(e, sv.s.company_domain)]
        if bad:
            raise ToolError(f"회사 밖 이메일이 있습니다: {', '.join(bad)}")
        blocked = guard.check_message(grade, [text, *buttons])
        if blocked:
            return {"blocked": blocked}
        names = {e.lower(): e.split("@")[0] for e in mention}
        try:
            ids = {e.lower(): sv._retry(sv.user.get_member, space, e) for e in mention}
            missing = [e for e, uid in ids.items() if not uid]
            if missing:
                return {"not_members": missing}
            body = cards.render_mentions(text, ids) + cards.reply_hint(buttons, [])
            key = request_key or f"{space}:{hashlib.sha256((text + (thread or '')).encode('utf-8')).hexdigest()[:16]}"
            mid = naming.message_id(key)
            if sv._retry(sv.bot.get_message, f"{space}/messages/{mid}"):
                return {"duplicate": f"{space}/messages/{mid}"}
            sv._pace(space)
            msg = sv._retry(sv.bot.create_message, space, {"text": body}, key, mid, thread)
        except LoginRequired as e:
            return {"failed": f"로그인이 필요합니다: {e}", "paste": cards.paste_text(text, names)}
        except GoogleError as e:
            if e.status in (403, 404):
                return {"failed": "이 스페이스에 글을 쓸 수 없습니다. 로그인한 계정이 그 방의 멤버인지 확인해 주세요.",
                        "paste": cards.paste_text(text, names)}
            return {"failed": f"Google이 거절했습니다: {e}", "paste": cards.paste_text(text, names)}
        return {"sent": {"space": space, "thread": msg["thread"], "message": msg["name"]}}

    def read(self, space: str, thread: str | None = None, since: str | None = None) -> list[dict]:
        """사람이 쓴 글을 시간순으로. 내 글(로그인한 사람)은 빼고, 내 글의 번호 안내에 대한 답이면 choice를 읽는다."""
        sv = self.sv
        space = space_name(space)
        me = sv._retry(sv.user.get_member, space, sv.s.operator_email) if sv.s.operator_email else None
        people = {p.get("user"): p.get("display") or p.get("email") for p in sv._retry(sv.user.list_members, space)}
        rows, asked = [], {}
        for m in sorted(sv._retry(sv.user.list_messages, space, thread, since), key=lambda x: x.create_time):
            if m.sender_id == me:
                asked[m.thread] = _buttons_in(m.text)
                continue
            if m.sender_is_bot:
                continue
            opts = asked.get(m.thread) or []
            rows.append({"time": m.create_time, "who": people.get(m.sender_id, m.sender_id), "thread": m.thread,
                         "choice": cards.parse_choice(m.text, opts) if opts else None,
                         "has_attachment": m.has_attachment, "text": texts.QUOTE.format(text=m.text),
                         "message": m.name})
        return rows
