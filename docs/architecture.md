# MAJURI Server — Architecture v0.1
2026-12-20 · Two Knocks

## 제품 경계

마주리는 현실에서 바로 말하기 어려운 감정과 표현을 정리하고 연습하며, 원하는 경우 편지로 기록하는 서비스다.
서버는 개인 기록의 동기화와 계정, 대화 가이드, 편지 보관·공유를 담당한다.
마을/게임 로직, 공개 커뮤니티, 캐릭터 상점은 초기 범위에서 제외한다.

## 구조

```mermaid
flowchart LR
    I["MAJURI iOS<br/>SwiftUI · WidgetKit"] -->|HTTPS / Bearer| API["FastAPI<br/>/v1"]
    W["편지 수신자<br/>웹 브라우저"] -->|"만료 링크 /s/token"| API
    API --> AUTH["세션 · 권한 · 동의"]
    API --> MOOD["감정 · 일기"]
    API --> CONV["대화 · 표현 연습"]
    API --> LETTER["편지 · 공유"]
    API --> RECORD["날짜별 기록 · 휴식"]
    AUTH --> DB[("SQLite 개발 / PostgreSQL 배포")]
    MOOD --> DB
    CONV --> DB
    LETTER --> DB
    RECORD --> DB
    LETTER --> MEDIA[("비공개 파일 볼륨")]
    CONV --> G["Conversation Guide"]
    G --> LOCAL["로컬 가이드 · 기본"]
    G -. "서버 설정 + 사용자 동의 + 대화별 선택" .-> EXT["외부 AI provider"]
    JOB["운영 유지보수 작업"] --> DB
    JOB --> MEDIA
```

단일 FastAPI 모듈러 모놀리스로 시작한다. 서비스가 분리되기 전까지 대화/편지/계정 모듈 하나의 트랜잭션 모델을 유지하고, DB와 미디어를 인터페이스로 분리한다.
애플리케이션이 합리적으로 커질 때 큐, 객체 저장소, 별도 AI worker를 도입한다.

## 핵심 사용자 플로우

### A. 오늘의 기분
```mermaid
sequenceDiagram
    participant I as iOS
    participant A as API
    participant D as DB
    I->>A: PUT /v1/moods/{local_date}
    A->>D: user_id + local_date unique upsert
    D-->>A: 오늘의 mood
    A-->>I: MoodOut (id, mood, updated_at)
    I->>A: GET /v1/records?from_date&to_date
    A-->>I: 해당 기간의 요약 기록
```
서버 시간은 UTC, 사용자가 체크인한 기준 달력 날짜는 iOS가 지역 날짜 `YYYY-MM-DD`로 전달한다.

### B. 말하기 연습
```mermaid
sequenceDiagram
    participant I as iOS
    participant A as API
    participant G as Guide
    participant D as DB
    I->>A: POST /v1/conversations
    A->>D: conversation active + 첫 guide 메시지
    A-->>I: conversation id / version 0
    I->>A: POST /messages (client_message_id, text)
    A->>D: 소유자·active·중복·version 검사
    A->>G: 제한된 세션 문맥
    G-->>A: 답변 및 provider
    A->>D: version compare-and-swap + 메시지 2개
    A-->>I: user + guide 메시지, 새 version
    I->>A: POST /finish (reflection, version)
    A->>D: finished 기록
    A-->>I: 사용자가 다듬은 최종 문장
```
AI나 캐릭터는 실제 상대의 생각이나 반응을 단정하지 않는다. 서버 AI는 선택 기능이며 로컬 가이드가 기본이다.

### C. 글/음성/영상 편지
```mermaid
flowchart TD
    A["글 작성 / 녹음 / 촬영"] --> B{"미디어?"}
    B -->|예| C["POST /v1/media<br/>인증, 타입/크기, quota"]
    B -->|아니오| D["POST /v1/letters"]
    C --> D
    D --> E["draft 저장 및 version 업데이트"]
    E --> F["미리보기"]
    F --> G["POST /save · saved"]
    G --> H["나만 보기"]
    G -->|공유 확인| J["POST /shares"]
    J --> K["/s/{token} 웹 열람"]
    J --> L["만료 또는 명시 취소"]
```
보관한 편지는 불변이다. 공유는 별도 행위이며, 공유 여부는 보관 상태와 무관하다. 기록 삭제 시 공유 행도 함께 삭제된다.

## 도메인 정책

- `users`: 게스트부터 시작. access token은 15분, refresh 30일(기본값), 두 토큰 모두 해시만 저장. refresh 시 회전. Apple 로그인/복구는 다음 개발.
- 감정: 한 사용자/날짜당 한 건. 기존 로컬 iOS 기록과 동기화 시 해당 날짜의 값을 upsert.
- 대화: active → finished. 50번의 사용자 발화 제한. client message UUID로 재시도 중복 방지. 외부 모델 호출은 DB 쓰기 트랜잭션 밖에서 수행한다.
- 편지: draft → saved. draft의 수정엔 version 필요. 저장 후 공유 링크 생성 가능. 영상과 음성은 앱에서 캡처하고 서버에 파일로 업로드한다.
- 하루 기록: 감정·완료된 대화·보관편지·휴식을 합쳐 날짜별 조회. 목록에 본문/수신자/상대 이름을 포함하지 않는다.
- 개인정보: 모든 개인 API에서 인증 user_id 소유권 검사. 비공개가 기본, 명시 공유만 예외. 전체 기록 삭제 또는 계정 삭제 지원.

## API·인프라 확장 순서

1. SQLite 개발, PostgreSQL CI, iOS APIClient / Keychain 및 실제 왕복 검증.
2. Apple Sign in 계정 및 게스트 병합, 충돌·동기화 UX, 인증/복구 정책.
3. 암호화 객체 저장소 및 업로드 검사, 만료/삭제 작업, 중앙 rate limiter.
4. 외부 AI 품질·한국어 안전성 검증, 비용 제한·모니터링, 위기 지원 안내.
5. 실제 HTTPS 스테이징·배포·백업·복구·개인정보 문서 검토.
