"""매일 알림(계획 문서 6장). 판단은 여기 코드가 하고, 예약은 Claude 예약 작업이나 작업 스케줄러가 부른다.

같은 날 두 번 불려도 알림은 한 번만 나간다(요청 · 공고마다 보냈다는 표시를 남김).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from . import cards, texts
from .config import DDAY_NOTICE_DAYS
from .reading import Reader
from .service import Service


def _is_finished(sv: Service, bid: dict, req: dict) -> bool:
    if req["state"] in ("received", "closed", "replaced", "done"):
        return True
    if req["final_button"] in cards.FINAL_BUTTONS:
        return True
    for asset in req["asset_ids"]:
        before = set(req["snapshot"].get(asset, []))
        now_files = set(sv._retry(sv.drive.list_files, bid["materials"][asset]["folder"]))
        if not (now_files - before):
            return False
    return True


def run_daily_check(sv: Service, now: datetime | None = None) -> dict:
    now = now or sv.now()
    today = now.date()
    report = {"reminded": 0, "escalated": 0, "negative": 0, "dday": 0, "attachments": 0, "finished": 0}
    reader = Reader(sv)
    with sv.store.locked():
        reader.sync_clicks()
        meta = sv.store.meta()
        since = meta.get("last_daily")
        for bid in sv.store.all_bids():
            if bid["closed"] or not bid["space"]:
                continue
            owner = bid.get("owner_email") or sv.s.operator_email
            operator_id = sv._member_id(bid, owner)
            _requests(sv, reader, bid, now, today, operator_id, report)
            _dday(sv, bid, today, report)
            _attachments(sv, reader, bid, since, operator_id, report)
            sv.store.save(bid)
        meta["last_daily"] = now.isoformat()
        sv.store.save_meta(meta)
    return report


def _apply_replies(reader, bid) -> None:
    """버튼 없는 방식: 담당자가 답장으로 고른 것(「1」 「보유 없음」)을 버튼처럼 반영한다."""
    for thread in {r["thread"] for r in bid["requests"].values() if r["state"] == "open"}:
        for row in reader.replies(bid, thread):
            req = bid["requests"].get(row.get("request_key"))
            if req and req["state"] == "open" and row.get("choice") in cards.FINAL_BUTTONS:
                req["final_button"] = row["choice"]


def _requests(sv, reader, bid, now, today, operator_id, report) -> None:
    if sv.clicks is None:
        _apply_replies(reader, bid)
    open_reqs = []
    for key, req in bid["requests"].items():
        if req["final_button"] in cards.NEGATIVE_BUTTONS and not req["negative_noticed"]:
            text = texts.NEGATIVE.format(mention=f"<{operator_id}>", name=req["name"], button=req["final_button"])
            sv._send(bid, req["thread"].split(":", 1)[1], {"text": text}, key + ":negative")
            req["negative_noticed"] = True
            report["negative"] += 1
        if req["state"] == "open" and _is_finished(sv, bid, req):
            req["state"] = "done"
            report["finished"] += 1
        if req["state"] == "open":
            open_reqs.append((key, req))
    for key, req in open_reqs:
        due = datetime.fromisoformat(req["due"])
        thread = req["thread"].split(":", 1)[1]
        if due.date() == today + timedelta(days=1) and not req["reminded"]:
            owner_id = sv._member_id(bid, req["owner"])
            text = texts.REMIND_TOMORROW.format(mention=f"<{owner_id}>", name=req["name"], due=due)
            sv._send(bid, thread, {"text": text}, f"{key}:remind:{req['due']}")
            req["reminded"] = True
            _log(bid, now, "다시 알림", req["owner"], key, req["thread"])
            report["reminded"] += 1
        elif due.date() < today and not req["escalated"]:
            count = len(open_reqs)
            text = texts.OVERDUE.format(mention=f"<{operator_id}>", name=req["name"], due=due, count=count)
            sv._send(bid, thread, {"text": text}, f"{key}:overdue:{req['due']}")
            if req.get("log_link") and sv.clicks is not None:   # 비공개 글은 챗봇만. 사람 계정 방식에서는 보내지 않음
                sv._send(bid, thread, {"text": texts.OVERDUE_PRIVATE.format(log_link=req["log_link"]),
                                       "privateMessageViewer": {"name": operator_id}}, f"{key}:overdue:private:{req['due']}")
            req["escalated"] = True
            _log(bid, now, "기한 지남 알림", bid.get("owner_email") or sv.s.operator_email, key, req["thread"])
            report["escalated"] += 1


def _dday(sv, bid, today, report) -> None:
    deadline = datetime.fromisoformat(bid["deadline"])
    n = (deadline.date() - today).days
    tag = f"dday:{n}"
    if n in DDAY_NOTICE_DAYS and tag not in bid["notices"]:
        sv._send(bid, "일정", {"text": texts.DDAY.format(n=n, deadline=deadline)}, f"{bid['bid_no']}:{tag}")
        bid["notices"].append(tag)
        report["dday"] += 1


def _attachments(sv, reader, bid, since, operator_id, report) -> None:
    for att in reader.find_attachments(bid["space"], since):
        tag = f"att:{att['message']}"
        if tag in bid["notices"]:
            continue
        uploader = bid["members"].get(att["who"], att["who"])
        text = texts.ATTACHMENT.format(uploader=f"<{uploader}>", operator=f"<{operator_id}>")
        key = next((k for k, v in bid["threads"].items() if v == att["thread"]), None)
        thread = key.split(":", 1)[1] if key else "개요"
        sv._send(bid, thread, {"text": text}, f"{bid['bid_no']}:{tag}")
        bid["notices"].append(tag)
        report["attachments"] += 1


def _log(bid, now, kind, who, key, thread) -> None:
    bid["events"].append({"time": now.isoformat(), "kind": kind, "who": who, "request_key": key, "thread": thread})
