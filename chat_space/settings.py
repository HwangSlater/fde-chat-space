"""설정 파일(%LOCALAPPDATA%\\proposal-chat\\settings.json). 회사마다 다른 값만 둔다."""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from pathlib import Path

from .store import default_dir


@dataclass
class Settings:
    company_domain: str
    operator_email: str          # 이 PC에서 도구를 쓰는 사람(자기 계정). 글은 이 사람 이름으로 나감
    operator_name: str
    ceo_email: str               # 권도윤 대표
    ceo_name: str
    bids_root_folder: str        # 드라이브 `03_공고별` 폴더 ID
    oauth_client_file: str = ""  # 데스크톱 OAuth 클라이언트 JSON 위치
    bot_key_file: str = ""       # 챗봇 서비스 계정 키 위치
    pubsub_subscription: str = ""  # projects/…/subscriptions/…

    path: str = ""

    def save_operator(self, email: str) -> None:
        """로그인한 계정을 이 PC 사용자(operator_email)로 적는다."""
        p = Path(self.path) if self.path else default_dir() / "settings.json"
        raw = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        raw["operator_email"] = email.lower()
        p.write_text(json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
        self.operator_email = email.lower()

    @classmethod
    def load(cls, path: Path | None = None, for_login: bool = False) -> "Settings":
        path = Path(path) if path else default_dir() / "settings.json"
        if not path.exists():
            raise FileNotFoundError(f"설정 파일이 없습니다: {path}. README의 「설정」을 보고 만들어 주세요.")
        raw = json.loads(path.read_text(encoding="utf-8"))
        names = {f.name for f in fields(cls)}
        needed = ("oauth_client_file",) if for_login else             ("company_domain", "operator_email", "ceo_email", "bids_root_folder")
        missing = [n for n in needed if not raw.get(n)]
        if missing:
            raise ValueError(f"설정 파일에 빈 칸이 있습니다: {', '.join(missing)}")
        base = {f.name: "" for f in fields(cls)}
        return cls(**{**base, **{k: v for k, v in raw.items() if k in names and k != "path"}, "path": str(path)})
