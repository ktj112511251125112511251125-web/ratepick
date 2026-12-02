# RATEPICK v2.5 — 실패기관 접속 진단 및 우체국 공시 보완

## 적용 방법
1. v2.5 패치를 압축 해제하고 저장소의 동일한 경로에 덮어쓰기. `.github/workflows/check-access.yml` 포함.
2. Commit 완료 후 Actions → **RATEPICK - Check failed source access** → Run workflow → `rescue` 선택.
3. 실행 Summary 하단 Artifacts의 `ratepick-access-mg`, `ratepick-access-nh`, `ratepick-access-post`, `ratepick-access-samsung`, `ratepick-access-suhyup`, `ratepick-access-forest`를 다운로드. 파일 보관 기간 1일. 진단 ZIP은 서버 오류/표 구조 분석용이며 금리 수집 성공을 의미하지 않음.
4. 우체국 과거 공시 표시: **RATEPICK - Collect and publish** → Run workflow → sources `post`. 자동 수집이 성공하면 그 결과를 사용. 실패하고 기존 우체국 데이터가 전혀 없으면 2026-11-23 공식 공개 자료 17개 금리 옵션을 표시.
5. 기존 자동 스케줄, Git 저장 충돌 방지, 정상 기관 수집 방식은 변경하지 않음.

## 변경 사항
- 우체국: 2026-11-23 04:56:27 공식 조회 화면에서 개인 기본금리 17개 옵션(예금 12, 적금 5) 수동 발췌. 정기예금 12개월 3.15%, 정기적금 12개월 3.30%. 일부 상품만 수록, 현재 가입 가능 여부 미확인. 조회일을 금리 시행일로 간주하지 않음. 우대금리 추정 없음. 출처 https://epostbank.go.kr/CCUIII0000.do
- 우체국 부분 수집 시 다른 상품의 마지막 공시 보존.
- 새 진단 작업: 공식 URL에 일반 HTTP 및 Chromium 접속 결과를 비교하고 DNS/TLS/timeout, HTTP 상태, 인식 가능한 오류 문구, 공개 금리표의 셀 및 병합 정보 기록. 비밀 인증키/쿠키/헤더/원본 HTML/개인 자료 저장 안 함. 진단 시 rates.json 변경이나 Pages 배포 없음.
- 삼성증권: 금융감독원 통합연금포털의 원리금보장상품 현황(퇴직연금사업자, 가입자구분, 만기, 약정금리 포함)을 대체 자료로 검토. 실제 포털 접속 및 삼성증권 DC 상품 확인 필요. 포털 자료의 기준일과 금리 유효기간을 혼동하지 않도록 별도 확인 예정. FSS URL은 후보 경로이며 실제 메뉴 접근 성공 미검증.
- MG: HTTP 400 발생 단계 및 브라우저/HTTP 차이를 확인. 자동 수집은 미완료. 제3자 자료 배포 가능 여부 및 원문 기준일 확인 없는 외부 금리 데이터 추가 금지.
- 농축협, 수협, 산림조합의 연결 역시 미완료. 다른 기관의 금리를 대신 사용하지 않음.

## 검증 및 한계
로컬 unittest 79개 통과. 새 workflow YAML 파싱 확인. 원본 ZIP과 rates.json SHA-256 동일. GitHub Actions 실시간 수집은 검증되지 않음. 작업 환경에서 MG 및 우체국 공식 서버 DNS 조회 실패. 이 패치는 자동 연동 완료를 주장하지 않으며 확인 가능한 우체국 과거 공시와 실제 실행환경의 진단 정보를 확보하는 데 집중함.
