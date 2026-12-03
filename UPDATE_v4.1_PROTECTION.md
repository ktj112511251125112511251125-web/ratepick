# RATEPICK v4.1 — 예금자보호 비교 강화

## 적용
- v4.0을 기준으로 화면 비교용 기능만 수정했습니다. ZIP의 폴더 구조대로 `site/`, `tests/` 파일을 기존 GitHub 저장소에 덮어씁니다.
- 기존 `site/data/rates.json`, `snapshots/`, 수집 코드, 인증키, 자동 실행 일정 및 개인 저장 데이터를 덮어쓰지 않습니다.
- GitHub Actions → RATEPICK - Collect and publish → sources: `publish-only` → Run workflow. 완료 후 Ctrl+F5.

## 기능
- 예금, 적금, DC, IRP, DB, 연금저축 표에 예금자보호 구분 표시. DC 상품 등록 창, 비교 카드, 예금·적금 상세 및 CSV에도 적용.
- DC·IRP 최초 필터: 보호 유형·공시 확인·국가 지급. 전체 상품, 공시상 보호 확인만, 유형상 보호, 국가 지급, 비보호, 미확인 선택 가능. 원리금보장 상품이라도 예금자보호와 구분.
- DC 등록창은 메인 예금자보호 및 ELB/DLB·발행어음·RP 제외 필터를 이어받고, 창에서 변경 가능. 기존 상품 직접 입력은 유지. 예금·적금과 연금저축 기본 검색은 기존과 동일하게 전체 보호 상태로 표시(연금저축의 판매/공시 유형 기본 조건은 유지).
- '공시상 보호'는 원본 보호 항목의 명시된 값. '보호 대상 유형'은 제도와 원본 상품 유형을 기준으로 분류하며 개별 상품의 보호 여부를 확인한 것은 아닙니다. 원본과 유형 충돌 시 미확인. 우체국은 국가 지급 책임을 별도 표시. DB형은 비보호. 분류가 불명확한 예탁금이나 특수상품은 미확인.
- 1억원은 금융기관별 1인당 원금과 소정의 이자 합산 한도. DC·IRP의 보호 상품 및 연금저축보험·신탁은 일반 예금과 별도 한도. 실제 계약·보호대상 등록부 확인 필요. 등록 자산의 실제 보호액을 확정하거나 자동 계산하지 않습니다.

## 출처
- 금융위원회: https://www.fsc.go.kr/po020201/84975
- 우체국예금·보험에 관한 법률 제4조: https://www.law.go.kr/LSW/lsLawLinkInfo.do?chrClsCd=010102&lsJoLnkSeq=900336628
- KB국민은행 퇴직연금 보호 안내: https://kbthink.com/pension/retirement/retirement-pension-deposit-protection.html

## 검증
- Python 오프라인 회귀 테스트 143개, Node LIVE 및 보호 분류 테스트 40개, 총 183개 통과.
- 저장된 rates.json의 SHA-256 해시 유지 확인. JavaScript 구문 검사 및 HTML 연결 경로 검사 완료.
- 실제 브라우저 페이지 접근은 실행 환경에서 차단되어 화면 동작 검증 및 GitHub 배포 확인은 하지 못했습니다.
