# 검증 결과 · 2026-12-20

작업 환경 Linux, Python 3.12.16. FastAPI 0.141.1 / Pydantic 2.13.4 / httpx 0.28.1 / cryptography 50.0.0.
실제 실행한 SQLite API 통합 테스트 13개 전부 통과. OpenAPI 27 paths / 36 operations 확인.

- health/readiness, Bearer 인증 및 no-store
- access/refresh token rotation 및 logout
- 하루 감정 upsert, 사용자 데이터 격리, 암호문 저장
- 대화 메시지 idempotency 및 version, 대화 종료
- 외부 AI 동의와 철회
- 명백한 위기 표현에 대한 로컬 안내
- 편지 version/빈 편지 검증
- 공유 확인, 만료, 취소, XSS 문자열 탈출
- 파일 크기·유형·사용자 소유권·연결·삭제
- 휴식 idempotency 및 날짜별 통합 기록
- 기록/계정 삭제
- 검증 오류의 개인정보 원문 미포함 및 JSON 용량 제한
- 외부 Responses API mock 요청 및 폴백

실제 PostgreSQL/Docker 환경이 제공되지 않아 해당 환경 실행은 미검증. CI에서 PostgreSQL 임시 스키마 테스트를 실행하도록 구성했다.
외부 유료 모델 실제 호출 미실행 (mock transport만 실행).
MAJURI-iOS 앱 코드·UI 및 실제 기기 연동, 원격 HTTPS 배포는 이번 서버 단계의 범위 외다.

별도로 Uvicorn을 로컬에서 실제 구동하여 HTTP healthz 200, readyz 200, guest 세션 발급 201 응답을 확인했다.
