# API 계약 v0.1

개발 base URL: `http://127.0.0.1:8000`. 모든 개인 API는 `Authorization: Bearer <access_token>`.
JSON은 snake_case, 날짜는 `YYYY-MM-DD`, 시간은 UTC ISO-8601, ID는 UUID.
공개 공유 API와 /healthz, /readyz, guest/refresh는 인증 예외다.
정확한 schema 및 required/nullable 상태는 [openapi.json](openapi.json)을 기준으로 한다.

## API 목록 (36 operations)

| Method | Path | 기능 |
|---|---|---|
| GET | /healthz | liveness |
| GET | /readyz | DB 연결 준비 |
| POST | /v1/auth/guest | 게스트 계정 + access/refresh 발급 |
| POST | /v1/auth/refresh | refresh 회전 |
| POST | /v1/auth/logout | 현재 세션 폐기 |
| GET | /v1/me | 내 계정 |
| PUT | /v1/me/ai-consent | 외부 AI 동의/철회 |
| DELETE | /v1/me | 계정 전체 삭제 |
| DELETE | /v1/me/records | 계정 유지, 모든 기록 삭제 |
| PUT | /v1/moods/{local_date} | 하루 감정 upsert |
| GET | /v1/moods | 기간 감정 목록 |
| GET | /v1/moods/{local_date} | 날짜 감정 상세 |
| DELETE | /v1/moods/{local_date} | 날짜 감정 삭제 |
| POST | /v1/conversations | 대화 또는 연습 시작 |
| GET | /v1/conversations/{id} | 대화 상세/메시지 |
| POST | /v1/conversations/{id}/messages | 메시지와 가이드 응답 |
| POST | /v1/conversations/{id}/finish | 돌아보기 저장 |
| DELETE | /v1/conversations/{id} | 대화 삭제 |
| POST | /v1/letters | 편지 초안 생성 |
| GET | /v1/letters | 초안·보관 목록 |
| GET | /v1/letters/{id} | 편지 상세 |
| PUT | /v1/letters/{id} | version 기반 초안 수정 |
| POST | /v1/letters/{id}/save | 비공개 보관 |
| DELETE | /v1/letters/{id} | 편지 삭제, 공유 폐기 |
| POST | /v1/media?format=audio/video | 바이너리 업로드 |
| GET | /v1/media/{id} | 파일 메타데이터 |
| GET | /v1/media/{id}/content | 소유자 파일 열람 |
| DELETE | /v1/media/{id} | 미연결 파일 삭제 |
| POST | /v1/letters/{id}/shares | 확인 후 공유 링크 발급 |
| GET | /v1/letters/{id}/shares | 공유 상태 목록(토큰 원문 제외) |
| DELETE | /v1/letters/{id}/shares/{share_id} | 공유 취소 |
| GET | /v1/public/shares/{token} | 공개 편지(유효 토큰 한정) |
| GET | /v1/public/shares/{token}/media | 유효 토큰 미디어 |
| POST | /v1/rests | 휴식 기록 |
| DELETE | /v1/rests/{id} | 휴식 기록 삭제 |
| GET | /v1/records?from_date&to_date | 날짜별 통합 기록 |

별도 웹 경로 `GET /s/{token}`은 브라우저용 공유 열람 페이지로 OpenAPI operation 수에 포함되지 않는다.

## 핵심 요청 예시

### 첫 세션

`POST /v1/auth/guest` (body 없음).
응답 201:
```json
{
  "user": {"id": "bdbdadd8-9b8e-43a9-a575-9d1d4b7e187a", "ai_consent": false, "created_at": "2026-12-20T08:00:00Z"},
  "access_token": "<issued token>",
  "refresh_token": "<issued token>",
  "token_type": "bearer",
  "expires_in": 900
}
```
`POST /v1/auth/refresh` body `{"refresh_token":"<current token>"}`. 성공 시 기존 access 및 refresh 모두 폐기되므로 Keychain에서 두 토큰을 함께 교체한다.

### 감정
`PUT /v1/moods/2026-12-20`:
```json
{"local_date":"2026-12-20","mood":"calm","note":""}
```
mood = happy, calm, tired, sad, angry, anxious, surprised, neutral.

### 연습
`POST /v1/conversations`:
```json
{
  "client_id":"9e1b9c6a-e888-44a9-a414-2ca03f827c93",
  "kind":"practice","topic":"opinion","target":"팀원",
  "local_date":"2026-12-20","external_ai":false
}
```
또는 kind reflection + topic/target 생략. topic은 opinion, refusal, apology, gratitude, hurt, custom. custom일 때 custom_topic 필수.
응답의 message 배열 첫 guide와 version을 사용한다.

`POST /v1/conversations/{id}/messages`:
```json
{"client_message_id":"39b72904-c9cc-4160-a4b5-4765566b2164","text":"내 말을 끝까지 들어줬으면 해."}
```
응답에 저장된 user + guide 두 메시지, seq, provider, version이 포함된다. 동일 client_message_id와 텍스트 재전송은 같은 turn을 반환한다.
다른 요청이 먼저 성공하여 409가 반환되면 conversation 상세를 갱신한다.

`POST /v1/conversations/{id}/finish`:
```json
{"reflection":"내 말을 끝까지 들어줬으면 해.","version":1}
```

### 편지·음성·영상
글 편지:
```json
{
  "client_id":"015222bf-778b-47d8-9445-662bda8987a8",
  "format":"text","recipient":"가족","body":"고마웠어.",
  "local_date":"2026-12-20"
}
```
`POST /v1/letters` → draft/version. PUT 수정은 모든 편집 필드와 현 version 전달:
`format, recipient, body, media_id, local_date, version`. `POST /save`에 version 전달.
글 편지는 빈 본문으로 저장할 수 없고 음성/영상은 해당 형식 파일을 요구한다.

미디어: `POST /v1/media?format=audio` / `video`; body는 raw bytes.
Content-Type: audio/mp4, audio/x-m4a, video/quicktime, video/mp4. 32 MiB 기본 요청 한도, 사용자 256 MiB 기본 할당량.
응답의 id를 media_id에 전달. 미디어를 다운로드하거나 재생하려면 인증 헤더를 보낸다. 다른 계정 파일 ID를 붙일 수 없다.

공유: saved 상태 편지에 `POST /v1/letters/{id}/shares`:
```json
{"confirm_share":true,"expires_in_hours":24}
```
201: id, url, expires_at. 공유 링크는 발급시에만 반환. 만료 1~168시간. 링크 보유자는 그 편지만 열 수 있고 계정/다른 기록에 접근할 수 없다. 공유 UI에서 비밀 링크임을 명시하고 외부 전송은 사용자가 선택한다.

### 휴식 / 기록 / 삭제
`POST /v1/rests` {client_id,local_date,duration_seconds:60}. 
`GET /v1/records?from_date=2026-12-01&to_date=2026-12-31&limit=50&offset=0` 
kind: mood, conversation, practice, letter, rest. 본문은 별도 상세 API에서 조회.
`DELETE /v1/me/records` 또는 `DELETE /v1/me` body:
```json
{"confirm_delete":true}
```
204가 성공. 전자는 로그인 유지, 후자는 모든 세션 폐기.

## 오류 및 클라이언트 처리

```json
{"error":{"code":"conflict","message":"기록이 변경되었어요. 다시 불러와 주세요."}}
```

| HTTP | 처리 |
|---|---|
| 401 | access 만료 시 refresh 1회, 실패하면 다시 인증(기존 로컬 기록 보존) |
| 403 | 외부 AI 동의 없음 등 권한 조건 |
| 404 | 리소스 없음 또는 타 사용자 소유 |
| 409 | 중복 ID 내용 충돌, version 경합 또는 불가능한 상태. 상세 갱신 |
| 413 | 요청/미디어/개인 quota 제한 |
| 415 | 지원하지 않는 미디어 |
| 422 | 입력 오류 (fields는 경로/타입만, 입력 원문 미포함) |
| 429 | 제한 발생. 지수 백오프 |
| 500/503 | 저장 또는 서버 장애. UI에서 재시도/로컬 보존 |

리소스 생성 동시성: client_id 저장 시 최초 ID 반환, 재시도에는 최초 요청 ID를 재사용하고 내용을 바꾸려면 update API 호출. 편지/대화 쓰기는 version으로 동시 수정 검증. 기록 목록 limit/offset.
