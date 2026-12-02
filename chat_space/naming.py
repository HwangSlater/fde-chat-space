"""채팅방 이름, 스레드 키, 글 ID를 만든다. 같은 입력이면 늘 같은 값이 나온다."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime

from .config import MESSAGE_ID_MAX, SPACE_NAME_MAX

# 스레드 이름 → (키, 첫 글 머리말). 머리말은 홍비 님 shared/google-chat.md와 같다.
THREADS = {
    "개요": "📌 공고 개요",
    "일정": "🗓 일정",
    "전략": "🧭 전략 옵션",
    "승인": "✅",
    "결과": "📊 결과",
}
MATERIAL_PREFIX = "자료:"
MATERIAL_HEADER = "📂 자료 요청"

CLOSED_SUFFIX = {"nogo": " · No-go", "done": " · 종료"}


def space_name(bid_no: str, title: str, deadline: datetime) -> str:
    """`[공고번호] 공고명 (마감 MM/DD)`. 128자를 넘으면 공고명을 줄인다."""
    head = f"[{bid_no}] "
    tail = f" (마감 {deadline:%m/%d})"
    room = SPACE_NAME_MAX - len(head) - len(tail) - max(len(s) for s in CLOSED_SUFFIX.values())
    clean = " ".join(title.split())
    if len(clean) > room:
        clean = clean[: max(room - 1, 1)].rstrip() + "…"
    return head + clean + tail


def closed_name(name: str, kind: str) -> str:
    suffix = CLOSED_SUFFIX[kind]
    return name if name.endswith(suffix) else name + suffix


def bid_no_of(name: str) -> str | None:
    m = re.match(r"\[([^\]]+)\]", name or "")
    return m.group(1) if m else None


def thread_key(bid_no: str, thread: str) -> str:
    """`{공고번호}:{스레드}`. 자료 스레드는 `자료:CUR-003` 꼴을 그대로 받는다."""
    if thread in THREADS or thread.startswith(MATERIAL_PREFIX):
        return f"{bid_no}:{thread}"
    raise ValueError(f"알 수 없는 스레드입니다: {thread}")


def expected_header(thread: str) -> str:
    if thread.startswith(MATERIAL_PREFIX):
        return MATERIAL_HEADER
    return THREADS[thread]


def message_id(request_key: str) -> str:
    """Google이 받는 글 ID 꼴(`client-` + 소문자·숫자, 63자 안)."""
    digest = hashlib.sha256(request_key.encode("utf-8")).hexdigest()
    return ("client-" + digest)[:MESSAGE_ID_MAX]
