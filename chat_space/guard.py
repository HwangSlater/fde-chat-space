"""채팅방에 나가기 전에 글을 검사한다(계획 문서 5장).

- 모든 글: 주민번호 · 휴대전화 번호.
- T1 · T2 글: 숫자 붙은 금액, 신용등급 값, 파일 이름, 드라이브 링크.
막을 이유를 한국어 문장 목록으로 돌려준다. 빈 목록이면 보내도 된다.
"""

from __future__ import annotations

import re
import unicodedata

SENSITIVE_GRADES = {"T1", "T2"}
GRADES = {"T1", "T2", "T3", "T4"}

_URL = re.compile(r"https?://\S+")
_GOOGLE_LINK = re.compile(r"(?:docs|drive)\.google\.com/\S*", re.IGNORECASE)

# 숫자 사이에 띄어쓰기 · 하이픈 · 점이 섞여도 잡는다. 앞뒤가 영문 · 숫자면 공고번호 같은 다른 번호로 본다.
_SEP = r"[\s\-.]?"
_RRN = re.compile(rf"(?<![0-9A-Za-z])\d{{2}}{_SEP}\d{{2}}{_SEP}\d{{2}}\s*[-]?\s*[1-4]{_SEP}\d{{3}}{_SEP}\d{{3}}(?![0-9A-Za-z])")
# 국내 꼴(010-…)과 국제 꼴(+82 10-… · 82-10-… · +82 (0)10-…)
_MOBILE = re.compile(rf"(?<![0-9A-Za-z])(?:\+?82{_SEP}(?:\(0\){_SEP})?1[016789]|01[016789]){_SEP}\d{{3,4}}{_SEP}\d{{4}}(?![0-9A-Za-z])")

_AMOUNT = re.compile(
    r"\d[\d,.]*\s*(?:억|(?:천|백)?만)\s*원?|\d[\d,.]*\s*원(?![가-힣])"      # 3억 · 4,720만 원 · 47,200,000원
    r"|(?:₩|KRW)\s*\d[\d,.]*"                                              # ₩30,000,000 · KRW 30,000,000
    r"|(?<![\d,.])\d{1,3}(?:,\d{3}){2,}(?![\d,])"                          # 단위 없는 30,000,000(백만 이상)
    r"|[일이삼사오육칠팔구십백천]+\s*억|[일이삼사오육칠팔구십백천]+\s*만\s*원")  # 일억 오천만 원(「천만에요」는 안 잡음)
# 신용등급 꼴만(AAA ~ C-). 「D-3」 같은 D-day, 「A안」은 잡지 않는다.
_CREDIT = re.compile(r"(?<![A-Za-z0-9])(?:AAA|AA[+-]?|A[+-]|BBB[+-]?|BB[+-]?|B[+0-]|CCC[+-]?|CC[+-]?|C[+-])(?![A-Za-z0-9])")
_FILE = re.compile(r"\.(?:pdf|hwpx?|xlsx?|xlsm|csv|docx?|pptx?|zip|jpe?g|png)(?![A-Za-z0-9])", re.IGNORECASE)


def normalize(text: str) -> str:
    """전각 숫자 · 기호를 반각으로 바꾼다(「０１０」도 잡히게)."""
    return unicodedata.normalize("NFKC", text or "")


def check_personal(text: str) -> list[str]:
    body = _URL.sub(" ", normalize(text))
    reasons = []
    if _RRN.search(body):
        reasons.append("주민등록번호로 보이는 숫자가 있습니다.")
    if _MOBILE.search(body):
        reasons.append("휴대전화 번호가 있습니다.")
    return reasons


def check_sensitive(text: str) -> list[str]:
    """T1 · T2 글에만 쓰는 검사."""
    raw = normalize(text)
    reasons = []
    if _GOOGLE_LINK.search(raw):
        reasons.append("T1 · T2 글에 드라이브 링크가 있습니다. 링크는 담당자에게만 보이는 덧붙임(private_note)으로 보내세요.")
    body = _URL.sub(" ", raw)
    if _AMOUNT.search(body):
        reasons.append("T1 · T2 글에 금액이 있습니다.")
    if _CREDIT.search(body):
        reasons.append("T1 · T2 글에 신용등급 값이 있습니다.")
    if _FILE.search(body):
        reasons.append("T1 · T2 글에 파일 이름이 있습니다.")
    return reasons


def check_message(grade: str, texts: list[str]) -> list[str]:
    """글 하나(본문 · 버튼 · 입력 칸 이름 등)를 등급에 맞게 검사한다."""
    if grade not in GRADES:   # 보안 검사에 걸린 것이 아니라 잘못 부른 것: 오류로 돌려준다
        raise ValueError(f"등급은 T1 · T2 · T3 · T4 중 하나여야 합니다(받은 값: {grade or '없음'}).")
    reasons: list[str] = []
    for text in texts:
        reasons += check_personal(text)
        if grade in SENSITIVE_GRADES:
            reasons += check_sensitive(text)
    return list(dict.fromkeys(reasons))


def check_space_name(name: str) -> list[str]:
    return check_personal(name)


def is_company_email(email: str, domain: str) -> bool:
    email = (email or "").strip().lower()
    return bool(domain) and email.count("@") == 1 and email.endswith("@" + domain.lower())
