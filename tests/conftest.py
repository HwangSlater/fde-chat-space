import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_google import FakeGoogle  # noqa: E402

from chat_space.reading import Reader  # noqa: E402
from chat_space.service import Service  # noqa: E402
from chat_space.settings import Settings  # noqa: E402
from chat_space.store import Store  # noqa: E402

HANEUL, DOYUN, GARAM, EUNJAE = "haneul@example.com", "doyun@example.com", "garam@example.com", "eunjae@example.com"

BID = {"bid_no": "R26BK01850754", "title": "시민체감형 지역문제 탐사·AI 활용기획 리빙랩 프로젝트 운영",
       "agency": "단천시", "deadline": "2026-12-10T11:00", "budget_band": "1억 미만", "score": 65.0,
       "grade": "보통", "ceo_reasons": [], "history": "같은 유형 제출 1건, 선정 0건", "url": "https://www.g2b.go.kr/x"}


class Clock:
    def __init__(self, t=datetime(2026, 12, 2, 9, 0)):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def env(tmp_path):
    g = FakeGoogle()
    settings = Settings(company_domain="example.com", operator_email=HANEUL, operator_name="서하늘",
                        ceo_email=DOYUN, ceo_name="권도윤", bids_root_folder="root03")
    clock = Clock()
    sv = Service(settings, Store(tmp_path), g, g, g, clicks=g, now=clock, sleep=lambda s: None)
    return sv, Reader(sv), g, clock


@pytest.fixture
def space(env):
    sv, _, g, _ = env
    return sv.create_bid_space(dict(BID))["space"]
