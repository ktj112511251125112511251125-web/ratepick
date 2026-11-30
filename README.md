# RATEPICK GitHub 연동 배포용 패키지 v1.3

## 빠른 시작 (Windows / GitHub)
API 키는 채팅이나 소스에 붙여넣지 마세요. 기존 GitHub 계정으로 Public 저장소 `ratepick`을 생성하고 ZIP을 해제한 내부 파일들을 그대로 올립니다. ZIP 자체를 올리는 것이 아닙니다. GitHub Desktop 또는 git을 쓰면 `.github` 폴더도 함께 업로드됩니다.

1. 저장소 Settings > Secrets and variables > Actions > New repository secret: 이름 `FSS_API_KEY`, 값은 금감원 발급 키.
2. Settings > Pages > Source: GitHub Actions 선택.
3. Actions > RATEPICK - Collect and publish > Run workflow > main > Run workflow. 최초 수동 실행 후 기관별 조회 결과를 확인합니다.
4. Settings > Pages에서 생성된 웹사이트 주소로 접속.

최초 업로드 때 자동 실행하지 않도록 push 트리거를 제거했습니다. 단, 예약 실행은 지정 시간에 시작할 수 있습니다. 자동 수집은 한국시간 오전 7:17, 오후 6:17 예정입니다. 최초 수동 실행 전에는 API 키와 Pages 설정을 완료하세요.


## 현재 상태 (중요)
- 기존 화면 및 DC 이자 시계 유지. 예·적금 가상 금리 제거.
- 금융감독원 은행/저축은행 예·적금 API 수집 코드 및 우리은행 DC HTML 공시표 수집 코드 포함. 실제 금융기관 호출은 제작 환경에서 검증되지 않았으며, GitHub Actions에서 처음 실행한 결과를 확인해야 합니다.
- 미래에셋증권: 기존 2026년 11월 공개자료 일부 86개 옵션과 최신 게시물 탐색 코드. 최신 엑셀 다운로드/금리 추출 미완성. MG, 신협, 기타 상호금융 수집 미연동. 삼성증권 제외. 우리은행의 기간 범위형 상품(예: 3개월 이상~6개월 미만)은 현재 파서에서 제외합니다. 전 금융기관·특판·판매 가능 여부를 보장하지 않습니다.
- 파서 및 수집 테스트는 모의 입력 기준입니다. 실제 자료 또는 API 키 없이 운영 성공을 주장하지 않습니다.
- 공시 조회 실패 시 이전 자료와 상태 표시. 현재/예정/종료 DC 금리 필터 제공. `updated_at`은 실행 시각이지 전체 수집 성공 시각이 아닙니다. 기관별 `last_success`와 `status`를 확인하세요.
- 실시간 이자 시계는 입력한 약정금리와 경과시간에 따른 단리 추정이며 계좌 조회가 아닙니다. 원금/보유 내역은 브라우저 로컬 저장소에만 저장되며 서버에 전송되지 않습니다. 웹/앱의 개인 보유 내역은 별도 동기화되지 않습니다.
- 공시자료의 재배포/자동 접근 이용조건을 확인 후 공개 배포하세요. API 키와 개인 금융정보를 공개 저장소에 올리지 마세요.

## 1. GitHub 준비
1. https://github.com/new 에서 `ratepick` 이름의 Public 저장소 생성, README 추가. 기본 브랜치 main 사용.
2. ZIP을 풀고 아래 파일을 저장소 루트에 모두 복사합니다. 특히 `.github/workflows/update.yml`을 누락하지 마세요. GitHub Desktop으로 clone 후 복사하고 commit, push하면 편리합니다. 웹 업로드 시 숨김 폴더가 누락되면 GitHub의 Add file > Create new file에서 `.github/workflows/update.yml` 경로로 파일을 직접 생성합니다.
3. Settings > Pages > Build and deployment > Source > GitHub Actions를 선택합니다. 최초 수동 실행 전에 Pages 설정을 완료하세요.
4. Settings > Secrets and variables > Actions > New repository secret에서 Name `FSS_API_KEY`, Secret에 발급받은 금감원 금융상품한눈에 키를 입력합니다. 키 없이 실행해도 다른 자료 조회를 시도합니다. 키를 소스에 입력하지 마세요.
5. Actions > RATEPICK - Collect and publish > Run workflow > main > Run workflow. 실패하면 작업 로그와 사이트의 데이터 연결 현황 확인. 저장소에 main 브랜치 쓰기 제한이 있다면 자동 데이터 저장 push가 실패할 수 있습니다.
6. Pages에 표시되는 URL로 접속. 예: `https://YOUR_GITHUB_ID.github.io/ratepick/`. JSON 데이터 예: `https://YOUR_GITHUB_ID.github.io/ratepick/data/rates.json` (YOUR_GITHUB_ID를 실제 ID로 바꾸세요).
7. 매일 한국 시간 07:17, 18:17 자동 수집 시도. GitHub 예약 실행은 지연/중단될 수 있고 서비스 정책/무료 플랜 제한을 따릅니다. 웹 새로고침은 저장된 JSON을 다시 읽는 기능이며 수집 실행은 Actions에서 합니다.

## 2. 금융감독원 인증키
- https://finlife.fss.or.kr/ (금융상품한눈에, DART/CODEF가 아님). 기존 신청 절차는 오픈 API > 인증키 신청. 사용자가 인증키 신청 화면에 접속한 상태입니다. 실제 API 호출은 제작 환경의 네트워크 제한으로 아직 확인하지 못했습니다. WEB+APP 용도에 맞게 신청하고 키는 저장소 Secrets에 등록하세요.
- 예금 `depositProductsSearch`, 적금 `savingProductsSearch`, 은행 `020000`, 저축은행 `030300`.
- `fss.py`가 페이지를 순회하여 금리 옵션을 정규화합니다. `collect_rates.py`는 수집 결과를 `site/data/rates.json`에 저장합니다. 키는 GitHub 비밀 변수에서만 읽습니다.

## 3. Android Studio
초기에는 WebView 방식으로 동일한 웹 화면을 앱으로 만드는 방법을 권장합니다. Android Studio에서 Kotlin Empty Views Activity 프로젝트를 생성한 뒤 아래 `android_example/README.md`와 코드를 참고하세요. 예제 URL을 실제 Pages 주소로 바꿔야 하며, 전체 Android Studio 프로젝트나 빌드된 APK는 포함되지 않습니다. 실제 앱 빌드/기기 테스트 미실시. 추후 네이티브 UI가 필요하면 동일한 `data/rates.json`을 HTTPS로 읽으면 됩니다. 앱에는 금감원 키를 넣지 않습니다.

## 4. 구조
```
.github/workflows/update.yml   # 자동 수집 및 Pages 배포
collect_rates.py              # 기관별 수집기
fss.py                        # 금융감독원 API
requirements.txt
site/index.html               # 웹 화면
site/data/rates.json           # 공시 데이터/연결 상태
 tests/test_collect.py         # 파서 단위 테스트
android_example/              # Android WebView 참고 코드
```
로컬 확인(선택): `python -m pip install -r requirements.txt`, `python -m unittest discover -s tests -v`, `python -m http.server 8000 --directory site` 실행 후 http://localhost:8000/ 접속. 로컬 HTML 더블클릭은 브라우저 보안 설정에 따라 JSON 로딩이 막힐 수 있습니다.
