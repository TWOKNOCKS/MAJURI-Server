# ERD · 데이터 모델

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : authorizes
    USERS ||--o{ MOODS : records
    USERS ||--o{ CONVERSATIONS : starts
    CONVERSATIONS ||--o{ MESSAGES : contains
    USERS ||--o{ MEDIA : owns
    USERS ||--o{ LETTERS : writes
    MEDIA o|--o{ LETTERS : attaches
    LETTERS ||--o{ SHARES : exposes_when_confirmed
    USERS ||--o{ RESTS : logs
    USERS {
      text id PK
      int ai_consent
      text ai_consent_at
      text created_at
    }
    SESSIONS {
      text id PK
      text user_id FK
      text access_hash UK
      text refresh_hash UK
      text access_expires_at
      text refresh_expires_at
      text revoked_at
    }
    MOODS {
      text id PK
      text user_id FK
      text local_date
      text mood_enc
      text note_enc
      text updated_at
    }
    CONVERSATIONS {
      text id PK
      text user_id FK
      text client_id
      text kind
      text topic
      text target_enc
      text custom_topic_enc
      int external_ai
      text state
      text reflection_enc
      int version
      text local_date
    }
    MESSAGES {
      text id PK
      text conversation_id FK
      int seq
      text role
      text body_enc
      text client_message_id
      text provider
    }
    MEDIA {
      text id PK
      text user_id FK
      text file_name UK
      text format
      text content_type
      int size_bytes
    }
    LETTERS {
      text id PK
      text user_id FK
      text client_id
      text format
      text recipient_enc
      text body_enc
      text media_id FK
      text status
      int version
      text local_date
      text saved_at
    }
    SHARES {
      text id PK
      text letter_id FK
      text token_hash UK
      text expires_at
      text revoked_at
    }
    RESTS {
      text id PK
      text user_id FK
      text client_id
      text local_date
      int duration_seconds
    }
```

실행 DDL: `migrations/001_initial.sql`, `migrations/002_media_gc.sql`. 추가 운영 테이블 `schema_migrations`와 `media_gc`는 사용자 기록과 분리한다.

## 정합성

| 테이블 | 제약/인덱스 |
|---|---|
| moods | UNIQUE(user_id, local_date), user-date index |
| conversations | UNIQUE(user_id, client_id), version, kind/state check |
| messages | UNIQUE(conversation_id, seq), UNIQUE(conversation_id, client_message_id) |
| letters | UNIQUE(user_id, client_id), 상태/형식 check, (media_id, user_id) 복합 FK |
| shares | token digest UNIQUE, 만료 및 취소 |
| rests | UNIQUE(user_id, client_id), duration 1~300초 |
| media_gc | 삭제 요청 file_name PK · DB 트랜잭션 이후 파일 정리 |

UUID를 문자열로 저장해 개발 SQLite와 PostgreSQL 간 스키마를 통일한다. 모든 UTC 시간 문자열은 고정 포맷 ISO-8601 UTC이고, local_date는 TEXT yyyy-MM-dd(클라이언트 지역 날짜). 실제 배포 전 PostgreSQL 성능·타입 튜닝 가능.

## 저장·삭제 및 민감도

암호화하는 필드: mood, note, message body, recipient, target, custom topic, letter body, reflection.
분류/시간/형식/ID/상태는 조회를 위해 평문 메타데이터다. 메타데이터 자체도 개인 정보일 수 있으므로 DB 접근을 제한한다.
비밀 토큰 원문을 DB에 저장하지 않는다. 미디어 콘텐츠는 앱 사설 파일 경로로 저장한다(운영에서는 별도의 암호화 볼륨 필수).
User 삭제 시 자식 행 cascade, 편지 삭제 시 share cascade, conversation 삭제 시 message cascade. 미디어 참조는 사용자 소유를 FK로 검사한다.
