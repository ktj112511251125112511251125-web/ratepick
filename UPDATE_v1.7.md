# RATEPICK v1.7 — MG / 신협 연동 시험판

기존 RATEPICK 저장소에 덮어쓰는 패치입니다. 기존 API Secret, `fss.py`, `site/data/rates.json`, Android 예제는 그대로 유지하세요. 기존 `site/data/rates.json`을 지우거나 ZIP을 그대로 업로드하지 마세요. 개인 등록 상품은 v1.6과 동일한 브라우저 저장 키를 사용합니다.

## 업로드 순서
1. ZIP을 압축 해제합니다.
2. GitHub `ratepick`의 Code 탭 루트에 `collect_rates.py`, `cooperative.py`, `requirements.txt`를 업로드합니다.
3. `site` 폴더 안에 `index.html`을 교체합니다.
4. `tests` 폴더 안에 `test_cooperative.py`(신규), `test_workflow_data.py`(교체)를 올립니다. 기존 `test_collect.py`를 유지합니다.
5. `.github/workflows/update.yml`을 교체합니다. Windows에서 점으로 시작하는 폴더가 보이지 않으면 해당 파일을 직접 열고 GitHub의 편집 버튼으로 내용을 교체해도 됩니다. 기존 `update.yml` 이름을 유지합니다.
6. Actions → RATEPICK - Collect and publish → Run workflow → main.
7. 배포 성공 후 금리 대시보드의 금융권역과 하단 데이터 연결 현황을 확인합니다. 처음에는 신협 공시 페이지 수에 따라 시간이 오래 걸릴 수 있습니다.

## 수집 범위와 제한
- 은행/저축은행: 기존 금융감독원 API와 FSS_API_KEY 그대로 사용.
- MG: https://github.com/if1live/shiroko-kfcc 에 공개된 interest-rate 브랜치의 `details/rate_*.json`을 한 번에 읽음. 각 금고별 기본이율과 실제 기재 기간 및 기준일만 정규화. 기준일이 31일보다 오래된 신규 수집 자료, 0% 및 기간 0 등 불명확한 행 제외. 우대금리/가입방법/이자방식은 미확인(단리 가정). 전국 파일 중 유효 파일 수를 표시. 제3자 공개자료이며 공식 원천은 https://www.kfcc.co.kr/map/main.do . 해당 공개자료의 재배포 이용허락은 확인되지 않았으므로 공개 서비스에 재게시하기 전에 제공자의 이용조건을 확인하세요. 이 패치 자체에 제3자 소스 코드나 전체 원본 금리 데이터는 포함하지 않았습니다.
- 신협: https://www.cu.co.kr/cu/ad/inrstCmpr/findInrst15CmprList.do?mi=201001 / https://www.cu.co.kr/cu/ad/inrstCmpr/findInrst17CmprList.do?mi=201002 공식 비교공시에서 Playwright를 사용해 공개 검색을 수행. 첫 검증 범위는 전국 12개월, 1천만원 조회 조건의 예금과 적금. 기본/최고우대금리, 이자 및 적립방식을 가능한 범위에서 읽음. 공시상 금액 구간에 따른 이율 변동 가능. 실제 가입약정 확인 필요. 전국 페이지가 끝까지 확인되지 않으면 이전 정상 자료 유지 및 오류 표시. 가입가능 여부나 특판 전체를 보장하지 않음. 향후 기간 확장 가능.
- DC: 우리은행 기존 수정 코드 유지, 미래에셋 기존 스냅샷 유지. 이번 패치에서는 DC 신규 연동 없음.
- UI: MG/CU 권역 표시, 권역/지역 검색, 시장 요약, 원문 링크, CSV, 상품 등록, v1.6 통합/예적금/DC 분리 및 실시간 계산 유지. MG의 우대금리는 미확인으로 표시. MG 단리 가정과 신협 1천만원 기준 경고 표시.
- 외부 접속 및 실제 GitHub 배포는 이 환경에서 검증하지 못했습니다. Python 모의 테스트 12건, JS 문법 검사 및 모의 데이터 브라우저 테스트 통과. 실제 데이터는 Actions 로그 및 데이터 연결 현황에서 확인하세요.

## 실패 시 확인할 것
Actions가 녹색이어도 개별 소스가 실패할 수 있습니다. `Collect public rates` 단계와 화면 하단의 MG/신협 예금/신협 적금 수집 상태를 확인하세요. 이전 정상 자료를 보존하며, 정상 자료가 없으면 0개로 표시합니다. 키나 계정 비밀번호는 공유하지 마세요.
