# MAJURI-iOS 연동 계획 (Mac 작업 단계)

현재 iOS v0.1 로컬 저장소는 수정하지 않았다. 이 서버는 iOS에서 별도 APIClient를 구현하여 연결한다.

## Figma / SwiftUI 화면 매핑

| 기존 iOS View | 서버 기능 |
|---|---|
| WelcomeView | guest 인증 (명시적인 서버 동기화 시작 시) |
| HomeView / MoodActionSheet | PUT /moods/{date}, GET /moods/{date} |
| ConversationView(isPractice:false) | POST /conversations(kind=reflection), /messages, /finish |
| PracticeView | topic enum, target — POST /conversations(kind=practice) |
| ConversationView(isPractice:true) | 메시지 전송과 turn 저장 |
| ReflectionView | /finish, 편지 draft 생성 |
| LettersView | GET /letters?status=draft |
| LetterDraftView | POST/PUT /letters, 낙관적 version |
| AudioLetterView / VideoLetterView | 네이티브 캡처 후 raw-file upload |
| LetterPreviewView | /save, authenticated media content |
| ShareConfirmationView | saved 후 확인 · /shares, UIActivityViewController |
| RecordsView | GET /records |
| RecordDetailView | 종류별 GET /moods, /conversations, /letters |
| RestView | POST /rests (완료 시만 client_id) |
| SettingsView / NotificationsView | /me, iOS 로컬 알림은 서버와 분리 |
| PrivacyView | /me/ai-consent, /me/records, /me |
| 홈 위젯 4종 | 앱 딥링크로 진입, 백그라운드 자동 전송 없음 |

## 코드 구조 제안

```text
MAJURI/Core/
  Networking/
    APIClient.swift          # URLSession async, Codable
    APIError.swift           # error envelope
    SessionStore.swift       # Keychain access/refresh
    APIModels.swift          # server DTO, snake_case
    Endpoint.swift
  Repositories/
    MoodRepository.swift
    ConversationRepository.swift
    LetterRepository.swift
    RecordRepository.swift
  Sync/
    Outbox.swift             # local write -> user-approved sync
```

- JSONDecoder.keyDecodingStrategy = .convertFromSnakeCase; JSONEncoder.keyEncodingStrategy = .convertToSnakeCase.
- 날짜 분리: localDate는 지역 달력 기준 yyyy-MM-dd 문자열, UTC timestamps는 ISO8601 fractional seconds 및 일반 ISO8601을 모두 읽는다.
- Keychain에 access/refresh를 보관. Authorization: Bearer. 401에는 단일 refresh actor로 중복 refresh를 방지하고 두 토큰을 동시에 갱신한다.
- 기존 UUID를 client_id로 유지해 재시도 중복 생성을 방지. 등록 후 server id / version을 로컬에 따로 저장.
- draft 저장은 debounced PUT, 미리보기/보관 직전에 flush. stale version(409)에는 사용자에게 변경을 확인하도록 한다.
- 오프라인 상황에서 먼저 로컬 UI 표시, 동기화 실패를 숨기지 않고 outbox에 남긴다. 로그아웃 후 다른 계정의 outbox를 전송하지 않도록 account scope를 기록한다.
- 무단 클라우드 업로드 방지: 기존 기기 기록을 서버로 이전한다는 명확한 안내 및 동의가 우선이다.
- 외부 AI 동의와 대화별 선택을 분리. 텍스트가 외부 모델 서비스에 전송될 수 있다는 사실을 명시한다. 철회하면 이후 대화 호출을 로컬로 전환한다.
- 파일은 URLSession uploadTask(fromFile:)로 전송. 크기 및 MIME 타입 확인, 진행률/취소/재시도 제공. 업로드 ID를 편지에 연결한 뒤 미사용 파일 삭제.
- 공유는 개인 기록 저장 후 명시적 버튼으로만 생성. 링크 보유자가 열람 가능함과 만료·취소 기능을 표시한다. 일반 API의 access token을 공유 링크에 포함하지 않는다.

## 접속

Windows API가 같은 PC에서 실행 중이면 Swagger는 127.0.0.1. Mac/iPhone은 그 주소가 자신의 루프백이므로 Windows 서버의 주소 또는 HTTPS 스테이징 도메인을 사용해야 한다.
실기기 접속할 때에는 사용자가 승인한 개발 네트워크와 HTTPS 개발/스테이징을 사용한다. 공개 인터넷 노출을 위해 개발 실행 옵션을 그대로 변경하지 않는다.

## 다음 Mac QA

1. guest → Keychain → 앱 재시작 → refresh.
2. 감정 upsert / 캘린더 새로고침 / 기록 삭제.
3. 연습 메시지 재시도(동일 client_message_id), 돌아보기.
4. 초안 자동 저장 → version 경합 처리 → 텍스트/음성/영상 보관.
5. 공유 HTML 확인, 링크 revoke/expiry, 계정 간 접근 거부.
6. 비행기 모드 로컬 저장 후 사용자 승인 동기화, 개인정보 삭제.
