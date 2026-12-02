"""챗봇이 쓰는 문구. 말투는 홍비 님 request-templates.md에 맞춘다."""

OVERVIEW = """📌 공고 개요
[{bid_no}] {title}
- 수요기관: {agency}
- 예산 구간: {budget_band}
- 입찰마감: {deadline:%m/%d %H:%M} (D-{dday})
- 적합도: {score}점 · {grade}
- 대표 확인: {ceo_review}
- 과거 이력: {history}
- 공고: {url}"""

REMIND_TOMORROW = "{mention} 님, {name} 요청 기한이 내일({due:%m/%d %H}시)입니다. 현재 미회신 상태입니다."
OVERDUE = "{mention} {name} 기한({due:%m/%d})이 지났고 미회신입니다. 이 공고 미회신 {count}건"
OVERDUE_PRIVATE = "요청 기록 시트: {log_link}"
NEGATIVE = "{mention} {name}: 담당자가 「{button}」을 눌렀습니다. 다른 방법을 정해 주세요."
DDAY = "🗓 제출 마감까지 D-{n} ({deadline:%m/%d %H:%M})"
ATTACHMENT = "{uploader} 님, 채팅방에 바로 올린 파일은 멤버 모두가 봅니다. 지정 폴더에 다시 올리고 이 채팅방의 파일은 지워 주세요. {operator}"
WRONG_CLICKER = "이 버튼은 {who}만 누를 수 있습니다. 누른 내용은 반영하지 않았습니다."
CLOSED_STATUS = "\n— 채팅방을 닫아 버튼을 뗐습니다."
CLOSE_NOTICE = {"nogo": "이 공고는 참여하지 않기로 해 채팅방을 닫습니다.", "done": "이 공고 일을 마쳐 채팅방을 닫습니다."}
QUOTE = "채팅방에서 온 글: «{text}»"
