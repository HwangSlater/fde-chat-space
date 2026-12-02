"""챗봇 글 모양: 본문 + 버튼 · 입력 칸(cardsV2), 누른 뒤 붙이는 결과 줄, 사람이 붙여 넣을 문안."""

from __future__ import annotations

import re
import unicodedata

CLICK_FUNCTION = "chat_space_click"

# 끝 버튼: 누르면 버튼을 떼고 그 요청은 끝난 것으로 본다(계획 문서 3장).
FINAL_BUTTONS = {"Go", "No-go", "업로드 완료", "보유 없음", "발급 불가", "승인", "반려"}
NEGATIVE_BUTTONS = {"보유 없음", "발급 불가"}


def render_mentions(text: str, mentions: dict[str, str]) -> str:
    """`{@이메일}` 자리에 `<users/번호>`. 본문에 자리가 없는 사람은 맨 앞에 붙인다."""
    used = set()

    def swap(m: re.Match) -> str:
        email = m.group(1).strip().lower()
        if email in mentions:
            used.add(email)
            return f"<{mentions[email]}>"
        return m.group(0)

    body = re.sub(r"\{@([^}]+)\}", swap, text)
    rest = [f"<{uid}>" for email, uid in mentions.items() if email not in used]
    if not rest:
        return body
    lines = body.split("\n", 1)
    if len(lines) == 2 and lines[0].startswith(("📌", "🗓", "📂", "🧭", "✅", "📊")):
        return lines[0] + "\n" + " ".join(rest) + " " + lines[1]
    return " ".join(rest) + " " + body


def paste_text(text: str, names: dict[str, str]) -> str:
    """도구가 못 보냈을 때 사람이 붙여 넣을 문안: `{@이메일}` → `@이름`."""
    return re.sub(r"\{@([^}]+)\}", lambda m: "@" + names.get(m.group(1).strip().lower(), m.group(1)), text)


def build_body(text: str, request_key: str, buttons: list[str], inputs: list[dict]) -> dict:
    body: dict = {"text": text}
    if not buttons:
        return body
    widgets: list[dict] = []
    for item in inputs or []:
        if item.get("type") == "select":
            widgets.append({"selectionInput": {
                "name": item["name"], "label": item["label"], "type": "DROPDOWN",
                "items": [{"text": o, "value": o} for o in item.get("options", [])],
            }})
        else:
            widgets.append({"textInput": {"name": item["name"], "label": item["label"], "type": "MULTIPLE_LINE"}})
    widgets.append({"buttonList": {"buttons": [{
        "text": label,
        "onClick": {"action": {"function": CLICK_FUNCTION, "parameters": [
            {"key": "req", "value": request_key}, {"key": "btn", "value": label},
        ]}},
    } for label in buttons]}})
    body["cardsV2"] = [{"cardId": "actions", "card": {"sections": [{"widgets": widgets}]}}]
    return body


def reply_hint(buttons: list[str], inputs: list[dict]) -> str:
    """버튼 대신 답장 안내. 「1」처럼 번호만 적어도 된다."""
    if not buttons:
        return ""
    choices = " / ".join(f"{i} {b}" for i, b in enumerate(buttons, 1))
    extra = "".join(f", {i['label']}" for i in inputs or [])
    tail = f" (필요하면 뒤에{extra}도)" if extra else ""
    return f"\n\n이 글에 답장으로 번호를 적어 주세요: {choices}{tail}"


# 번호 뒤에 붙으면 번호가 아니라 수량인 말(「1시간 뒤에」 「2주 걸려요」 「1차본」)
UNIT_WORDS = ("시간", "분", "초", "일", "주", "달", "개월", "년", "차", "부", "건", "명", "개", "번째", "시", "월", "원",
              "만", "억", "천", "장", "페이지", "쪽", "회", "가지", "등")


def parse_choice(text: str, buttons: list[str]) -> str | None:
    """답장 첫머리의 번호나 버튼 이름을 버튼으로 바꾼다. 못 알아보면 None.

    번호는 따로 떨어져 있을 때만 고른 것으로 본다: 「1」 「1번」 「1. 업로드 완료」 「1 올렸어요」.
    「1시간 뒤에」 「2주 걸려요」 「1,2」처럼 수량이거나 둘 이상이면 고르지 않은 것으로 본다(사람이 확인).
    """
    head = unicodedata.normalize("NFKC", text or "").strip()
    m = re.match(r"^(\d)(?!\d)(.*)$", head, re.S)
    if m and 1 <= int(m.group(1)) <= len(buttons):
        rest = m.group(2)
        pick = buttons[int(m.group(1)) - 1]
        if not rest.strip():
            return pick
        if rest.startswith("번") and not rest.startswith("번째"):
            return pick
        if rest[0] in " .):-":
            after = rest.lstrip(" .):-")
            word = re.match(r"[가-힣A-Za-z]+", after)
            if not (word and word.group(0).startswith(UNIT_WORDS)):
                return pick
        return None
    flat = re.sub(r"\s+", "", head).lower()
    for b in sorted(buttons, key=len, reverse=True):
        if flat.startswith(re.sub(r"\s+", "", b).lower()):   # 「보유없음」도 「보유 없음」으로
            return b
    return None


def status_line(name: str, button: str, when: str) -> str:
    return f"\n— {name} · {button} · {when}"


def closed_body(text: str, keep_cards: dict | None = None) -> dict:
    body = {"text": text}
    if keep_cards:
        body["cardsV2"] = keep_cards
    return body
