# 운영 및 출시 전 체크리스트

이번 버전은 개발 서버/스테이징 준비용이다. 실제 운영 배포 및 법적/임상적 검증은 별도 작업이다.

## 환경 변수

| 변수 | 의미 |
|---|---|
| MAJURI_ENV | development / test / production |
| MAJURI_DATABASE_URL | sqlite:///… 또는 postgresql://… |
| MAJURI_MEDIA_DIR | 비공개 미디어 볼륨 |
| MAJURI_PUBLIC_BASE_URL | 공개 링크를 만들 실제 HTTPS origin |
| MAJURI_DATA_KEY | Fernet key(운영에서는 외부 비밀관리에서 고정 주입) |
| MAJURI_KEY_PATH | 개발 전용 key 파일 경로 |
| MAJURI_ACCESS_TTL_SECONDS | 기본 900 |
| MAJURI_REFRESH_TTL_SECONDS | 기본 2592000 |
| MAJURI_UPLOAD_LIMIT_BYTES | 기본 32 MiB |
| MAJURI_MEDIA_QUOTA_BYTES | 기본 256 MiB |
| MAJURI_AI_PROVIDER | local(기본) / openai |
| OPENAI_API_KEY | 서버 전용 키 |
| MAJURI_AI_MODEL | 외부 모델 선택(직접 설정) |

### AI 어댑터

[OpenAI Responses API 레퍼런스](https://developers.openai.com/api/reference/resources/responses/methods/create) 및 [마이그레이션 가이드](https://developers.openai.com/api/docs/guides/migrate-to-responses) 기준으로 선택형 HTTP 호출을 구성한다. 모델을 고정하거나 유료 서비스를 활성화하지 않았다.
요청에는 지정된 대화의 최대 12개 메시지, mode/topic, system instructions만 사용하고 explicit account consent와 대화별 opt-in을 검증한다. 요청에는 store:false를 설정하되 이것이 공급자의 모든 보관/처리 정책을 대체하지 않는다. 실제 서비스 조건, 데이터 보존 정책, 지역 및 비용을 별도 검토한다.
명백한 위험 표현은 가이드가 우선 안전 안내를 제공한다. 단순 키워드 규칙이며 임상적으로 검증된 분류기나 위기 대응 체계가 아니다. 공급자의 답변 품질 및 위해 가능성은 출시 전 별도 평가가 필요하다.
외부 API 호출의 실패는 개인 내용을 로그에 출력하지 않고 로컬 가이드로 폴백한다. 실제 외부 호출은 이번 테스트에서 수행하지 않았다.

## DB 및 파일
- production 환경에서 PostgreSQL, HTTPS origin, 외부에서 주입한 지속 키를 강제한다. DB 접속 TLS, 네트워크 격리, access controls, 백업/복구, 암호화된 디스크를 운영 환경에서 별도로 설정한다.
- 암호화 텍스트의 키를 잃으면 복구 불가. 키와 데이터 백업을 분리하고 운영 비밀관리/회전 절차를 정한다. 자동 키 회전은 미구현.
- 파일은 DB에 BLOB으로 넣지 않고 사설 볼륨에 저장, 비공개 파일 경로와 소유자만 기록. 파일 업로드에는 기본 컨테이너 시그니처/ MIME 검사만 수행한다. 완전한 파일 스캔/재인코딩, 객체 저장소의 서버측 암호화, 미디어 전용 서비스는 출시 전 추가한다.
- 공유 링크 토큰 원문은 해시만 저장. URL에 비밀 토큰이 들어가므로 API 및 프록시 액세스 로그에는 해당 경로를 남기지 않아야 한다. UVicorn 실행 명령은 --no-access-log 적용. 공개 페이지는 외부 스크립트/외부 미디어 없음, no-store/no-referrer/noindex.
- 주기 작업: `python -m app.maintenance`. 만료 세션·공유 데이터 및 하루 이상 미연결 업로드 정리, 지연된 media_gc 재시도. 단일 등록된 주기 작업만 운영한다. 프로세스 급종료 후 파일시스템의 .part/DB 미등록 오펀 파일은 별도 운영 점검 및 청소가 필요하다.
- 삭제 API는 활성 DB 행을 제거하고 파일 삭제 큐를 처리한다. 실패 파일은 큐에 남는다. 백업·로그·외부 공급자 보존 기간에 대한 삭제 정책은 아직 운영 구현과 검토가 필요하다.

## 운영 확장
- 현재 request 제한은 **프로세스별 메모리 기반**이다. 인터넷 트래픽 전에는 중앙 rate limiter/gateway, 사용자별 AI 비용 및 요청 제한, abuse 모니터링, 테스트 필요.
- 게스트 세션 분실 시 계정 복구 불가. Apple 로그인, 계정 병합, refresh token reuse 감지/whole-session-family revoke, 디바이스별 관리, token revocation 운영 정책을 추가한다.
- 단일 프로세스 파일 볼륨은 scale-out에 적합하지 않음. 공유 저장소, 객체 스토리지 또는 별도 media worker 도입.
- 스트리밍 AI/SSE, push 서버, WebSocket, 커뮤니티, 결제는 범위 외.
- 실제 PostgreSQL 테스트 및 컨테이너 빌드, 네트워크 및 HTTPS 스테이징의 권한/부하/동시성·실패 테스트가 출시 전 필수.
