"""서하늘 PC의 기록 파일(공고마다 JSON 하나)과 잠금.

도구(MCP)와 알림 작업이 같은 파일을 쓰므로, 쓰기 전체를 잠금 하나로 감싼다.
"""

from __future__ import annotations

import json
import os
import re
import time
from contextlib import contextmanager
from pathlib import Path

from .config import APP_DIR_NAME, LOCK_STALE_SEC


def default_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / APP_DIR_NAME


def new_bid(bid_no: str) -> dict:
    return {
        "bid_no": bid_no, "space": None, "name": None, "deadline": None, "closed": None,
        "info": {}, "folders": {}, "threads": {}, "members": {}, "materials": {},
        "requests": {}, "messages": {}, "events": [], "done_steps": [], "notices": [],
    }


class Store:
    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else default_dir()
        self.bids_dir = self.root / "bids"
        self.bids_dir.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.root / "lock"
        self.meta_path = self.root / "meta.json"

    # ── 잠금 ──
    @contextmanager
    def locked(self, wait_sec: float = 30.0):
        deadline = time.monotonic() + wait_sec
        while True:
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                break
            except FileExistsError:
                if self._stale():
                    self.lock_path.unlink(missing_ok=True)
                    continue
                if time.monotonic() > deadline:
                    raise TimeoutError("다른 작업(알림 작업 또는 도구)이 기록을 쓰는 중입니다. 잠시 뒤 다시 해 주세요.")
                time.sleep(0.2)
        try:
            yield
        finally:
            self.lock_path.unlink(missing_ok=True)

    def _stale(self) -> bool:
        try:
            return time.time() - self.lock_path.stat().st_mtime > LOCK_STALE_SEC
        except FileNotFoundError:
            return False

    # ── 공고 기록 ──
    def _path(self, bid_no: str) -> Path:
        safe = re.sub(r"[^0-9A-Za-z가-힣_-]", "_", bid_no)
        return self.bids_dir / f"{safe}.json"

    def load(self, bid_no: str) -> dict | None:
        p = self._path(bid_no)
        if not p.exists():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    def save(self, bid: dict) -> None:
        p = self._path(bid["bid_no"])
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(bid, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, p)

    def all_bids(self) -> list[dict]:
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(self.bids_dir.glob("*.json"))]

    def find_by_space(self, space: str) -> dict | None:
        return next((b for b in self.all_bids() if b.get("space") == space), None)

    # ── 처리한 버튼 누름 ID(같은 누름이 두 번 와도 한 번만) ──
    def meta(self) -> dict:
        if not self.meta_path.exists():
            return {"seen_events": [], "last_daily": None}
        return json.loads(self.meta_path.read_text(encoding="utf-8"))

    def save_meta(self, meta: dict) -> None:
        meta["seen_events"] = meta["seen_events"][-5000:]
        self.meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
