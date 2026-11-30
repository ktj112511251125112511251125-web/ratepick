# RATEPICK v1.8 — DC 4개 사업자 연동 시험판

이 업데이트는 v1.7 MG·신협 패치를 포함합니다. 기존 GitHub 저장소에 있는 FSS_API_KEY와 site/data/rates.json, fss.py는 그대로 유지합니다. 개인 LIVE 상품의 브라우저 저장 키도 바꾸지 않았습니다. 실제 계좌 조회는 하지 않습니다.

## 교체/추가할 파일

### v1.7이 이미 설치되었다면
- 루트: collect_rates.py 교체, pension.py 신규, requirements.txt 교체
- site: index.html 교체
- tests: test_pension.py 신규, test_workflow_data.py 교체
- .github/workflows: update.yml 교체 (Chromium 실행 단계 이름 변경; 기존 자동 수집 시간 유지)

### v1.7을 아직 설치하지 않았다면
위 파일 및 압축파일 속 cooperative.py, tests/test_cooperative.py도 함께 추가하세요. v1.7의 MG/신협 수집 시험판을 포함합니다.

압축을 푼 뒤 **파일을 해당 위치에** 업로드하고 Commit changes. Actions → RATEPICK - Collect and publish → Run workflow. 기존 workflow가 실행 중이라면 완료된 뒤 한 번만 실행하세요. 테스트까지 완료되면 GitHub Pages가 배포됩니다.

## 수집 방법 및 확인 사항
- 우리은행: 공식 금리 공시 HTML 표의 DB/DC/IRP 열 분리. 심의필 날짜와 실제 금리적용기간 분리. 직접 요청 실패 시 공개 브라우저 화면 조회. 고정 만기만 수집.
- 한국투자증권: 자사·타사 공시표의 DC 열 추출. 공식 도메인 대체 페이지도 확인. 같은 적용기간의 자료는 우선순위 높은 원문 사용.
- 삼성증권: 개인고객 DC/IRP 공식 공개 페이지 및 금리 조회 탭 확인. 명시적 DC 금리와 적용기간이 확인되는 표만 수집. 실제 금리표/자동 연동 성공 여부는 미검증. 다른 사업자의 삼성증권 발행 상품을 삼성증권 취급상품으로 바꿔 넣지 않음.
- 미래에셋증권: 최신 DC/IRP 상품제안서 XLSX 링크와 공시 기간, 제공기관, 상품유형, 고정 만기 및 금리 추출. 원본 XLSX 다운로드 및 실제 파일 구조는 실행 후 검증 필요. 동일 공시월의 기존 수록 건수보다 작으면 기존 자료를 유지.
- 공통: 신용등급/보호여부가 명시되지 않으면 미확인. 공시 적용기간 미확인, DB/IRP 전용, 범위형 만기는 임의 추정하지 않음. 실패 시 기존 데이터 유지 및 오류 표시. 과거 자료는 종료 자료로 표시. 공시 자체가 가입 가능을 보장하지 않음.
- 테스트: Python 모의 테스트 19개, JavaScript 문법 검사. 이 환경의 금융기관 DNS 접속 제한으로 실제 자동 수집/배포 및 실제 미래에셋 XLSX는 미검증입니다.

## 사용 방법
DC형 화면의 취급사업자에서 미래에셋증권/우리은행/삼성증권/한국투자증권 선택. 2026-11-30 기준 12월 예정 금리는 '예정 적용' 필터에서 확인하고, 12월부터 '현재 적용'에서 확인하세요. ELB/DLB, 발행어음, RP는 일반 정기예금과 위험이 달라 초기에는 제외합니다. 체크 해제 또는 상품 유형 선택 시 비교 가능. 상품 등록 시 약정금리를 확인하세요.

## 공식 출처
- 우리은행: https://svc.wooribank.com/svc/Dream?withyou=RPRPS0109
- 한국투자증권: https://pension.koreainvestment.com/pension/nwEtcinfo/BizNotice.jsp?cmd=A_NW_32950
- 삼성증권: https://www.samsungpop.com/ux/kor/pension/products/individual/tab_guarantee1.pop
- 미래에셋증권: https://securities.miraeasset.com/bbs/board/message/list.do?categoryId=1494

MG의 제3자 수집 공시자료를 공개 재게시하기 전 이용조건을 확인하세요. 공시 자료를 수집할 권한 및 이용조건에 맞게 사용해야 합니다.
