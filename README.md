# MAJURI Server

**Two Knocks · 마주리 · v0.1**

감정 체크인, 전하고 싶은 말의 연습, 개인 편지와 기록을 지원하는 iOS용 API 서버.
기존 [MAJURI iOS 디자인](https://www.figma.com/design/eqvkHEVaVX3RJkeTLfteKG)과
[MAJURI-iOS](https://github.com/TWOKNOCKS/MAJURI-iOS)의 19개 화면을 기준으로 설계했다.

## 무엇이 구현되었나요?

- **FastAPI / Python 3.12** · SQLite 개발 모드, PostgreSQL 배포용 DB 어댑터, 버전 관리 SQL 마이그레이션
- 게스트 세션, 불투명한 access/refresh token, refresh rotation, 로그아웃 및 계정 삭제
- 감정 기록(하루 한 건 upsert), 대화·역할 연습, 돌아보기, 1분 휴식, 캘린더 기록
- 편지 초안/보관, 오디오·영상 업로드 및 인증된 재생, 이벤트 버전 충돌 방지
- 만료·취소 가능한 공유 링크 및 실제 모바일 열람 HTML (보관 상태 + 명시적 확인만 허용)
- AI 제공자 인터페이스 / 로컬 가이드 / 선택 가능한 OpenAI Responses API 어댑터
- 사용자별 접근 검사, 개인 텍스트 필드 암호화, 요청 크기 제한, 개인 파일 할당량
- 36개 API operation, OpenAPI JSON, Docker Compose, Windows 실행 스크립트, GitHub Actions

## 빠른 실행 — Windows PowerShell

Python 3.12 설치 후 저장소 폴더에서 실행:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --env-file .env --host 127.0.0.1 --port 8000 --reload --no-access-log
```

PowerShell 스크립트 실행이 허용된 환경에서는 `.\scripts\run-dev.ps1`로 위 설치 및 실행 과정을 수행할 수 있다. 허용되지 않으면 위의 명령을 직접 실행한다.

- Swagger UI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- 상태 확인: [http://127.0.0.1:8000/healthz](http://127.0.0.1:8000/healthz)
- DB 준비 상태: [http://127.0.0.1:8000/readyz](http://127.0.0.1:8000/readyz)

최초 실행 시 개발 SQLite DB와 개발 키가 `data/`에 생성된다. 개발 키를 삭제하면 암호화된 기존 기록을 복원할 수 없다.
API 키·DB·로컬 데이터는 Git에 등록되지 않는다.

## PostgreSQL 로컬 개발

Docker Desktop 실행 후:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f api
```

Compose는 PostgreSQL 16과 API를 실행하고 DB 포트는 호스트에 공개하지 않는다. API 포트는 로컬 주소에만 바인딩한다.
Compose에 포함된 DB 비밀번호는 **로컬 개발 전용**이다. 실제 배포에 사용하면 안 된다.

## 코드 구성

```text
app/
  main.py               # FastAPI, lifespan, middleware, error envelope
  config.py             # 개발/테스트/배포 환경
  db.py                 # SQLite/postgreSQL + migrations
  crypto.py             # 텍스트 암호화, token digest
  auth.py               # Bearer 세션 및 발급/회전
  guide.py              # 로컬 가이드 및 외부 AI adapter
  runtime.py            # 의존성 및 throttling
  schemas.py            # pydantic API models
  storage.py            # 미디어 경로 및 삭제 큐
  maintenance.py        # 만료 데이터/미디어 정리
  routes/               # 도메인별 API
migrations/             # 001_initial, 002_media_gc
docs/                   # 설계, ERD, 명세, OpenAPI, iOS 연동, 운영
tests/                  # API 통합 테스트
.github/workflows/ci.yml
```

## 문서

| 문서 | 내용 |
|---|---|
| [Architecture](docs/architecture.md) | 서비스 경계, 구조, 핵심 플로우 |
| [ERD](docs/erd.md) | 테이블 및 관계, 제약 조건 |
| [API Contract](docs/api-contract.md) | 36개 API, 요청/응답, 오류·동시성 |
| [OpenAPI](docs/openapi.json) | 기계 판독 가능한 API 명세 |
| [iOS Integration](docs/ios-integration.md) | 화면/모델 매핑, Keychain, 동기화 계획 |
| [Operations](docs/operations.md) | 배포·비밀 관리·유지보수와 보완사항 |
| [Validation](docs/validation.md) | 이번 실행 환경에서 확인한 테스트와 미검증 범위 |

## 테스트

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m scripts.export_openapi
```

GitHub CI는 SQLite 및 임시 PostgreSQL 스키마에 동일한 API 테스트를 실행하도록 작성했다.
실제 CI 실행 여부는 원격 등록 후 확인한다.

## 현재 한계 / 출시 전 해야 할 일

이 프로젝트는 **초기 백엔드 구현**이다. 앱스토어 출시 수준의 운영·심리 안전 검증을 완료했다는 뜻이 아니다.
이번 단계에서는 SQLite API 테스트를 실행했고 PostgreSQL·Docker 실환경과 외부 AI 실제 호출은 미검증이다.
iOS 기존 로컬 저장 방식은 그대로이며, 이 서버 연동은 별도 Mac 작업이다.

게스트 계정은 로그인 복구가 없으므로 Apple 로그인 및 계정 병합을 후속 구현한다.
외부 AI는 기본 비활성화하고, 서버의 공급자 설정과 사용자 동의 및 대화별 명시적 선택이 모두 있어야 호출된다.
개인 미디어는 현재 사설 로컬 볼륨에 저장하며 배포에서는 암호화된 볼륨 또는 객체 저장소, 접근 감사, 악성 파일 검사 및 만료 정책이 필요하다.
공개 공유 링크는 비밀 토큰을 가진 사람이 만료/취소 전 열 수 있다. 사용자에게 공유 전 이 사실을 명확히 보여줘야 한다.
서비스는 전문적인 치료나 진단, 응급 지원을 제공하지 않는다.
