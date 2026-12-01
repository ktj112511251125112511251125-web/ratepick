# RATEPICK v2.1 복구 패치

## 적용 순서
1. 기존 GitHub main의 최신 파일을 Pull한 뒤 이 ZIP을 저장소 최상위 폴더에 압축 해제하고 동일 경로 파일을 덮어씁니다. `.github` 폴더도 포함합니다. 기존 `site/data/rates.json` 및 API KEY는 변경하지 않습니다.
2. Commit / Push합니다.
3. Actions → RATEPICK - Collect and publish → Run workflow → sources에 `mirae,mg,post` 입력 → Run workflow. 정상 수집 기관을 다시 조회할 필요가 없습니다.
4. 실패가 계속되면 Actions → RATEPICK - Diagnose public sources → Run workflow → source `rescue` 선택 → Run workflow. 이 진단은 사이트 데이터나 저장소를 변경하지 않습니다.
5. 완료된 해당 Actions 실행 화면 맨 아래 Artifacts에서 `ratepick-diagnostic-mirae`, `ratepick-diagnostic-mg`를 우선 내려받습니다. 미래에셋 공식 XLSX 원본 및 상세 로그, MG 공식 공개 금리표 텍스트가 수집 가능한 경우 포함됩니다. 다른 실패 기관도 각 진단 ZIP을 제공합니다. ZIP 그대로 ChatGPT에 첨부하면 됩니다. API KEY나 로그인 정보를 보내지 마십시오.

## 변경 사항
- 미래에셋: 만기와 기관명 헤더 순서가 다른 경우, `1년물`/`1년 만기` 등 만기 표기, 기관명 별칭 인식 보완. 지난달 제안서만 확인되고 기존 데이터가 종료된 경우 현재 적용분 없음으로 표시하되 파싱 실패 메시지를 함께 남기고 마지막 성공일은 변경하지 않습니다. 12월 실제 공시 확인 및 실제 파일 파싱은 검증 필요.
- MG: 외부 archive 및 기존 지도 방식에 의존하지 않는 공식 금고 직접 조회 추가. 공식 공개 금고 목록에서 확인된 6개(신당1.2.3동, 부산중앙, 서울미래, 서울누리, 서서울, e-푸른)만 시범 조회합니다. 조회 시 공식 목록의 본점명과 코드 및 금리 페이지 최종 URL 코드를 대조합니다. `조회기준일(YYYY/MM/DD)`, `만기지급식 기본이율`, `연3.2%` 등 공식 공시 표기 인식. 월지급식과 중도해지율을 만기이율로 사용하지 않습니다. 적립식은 실제 공개 링크가 확인될 때만 수집합니다. 전국 수집 완료가 아닙니다.
- 우체국: 두 공식 호스트를 조회하고 브라우저 첫 화면 공시표까지 검사. 날짜 괄호 표기 보완. 실제 서버 접속 검증 필요.
- 농축협: 공식 출처 링크를 농축협 금융상품몰 예금금리 검색으로 변경. 기존 등록 조합 수집 유지. 통합 검색 자동화는 아직 미완성.
- 삼성증권: HTTP 상태코드가 있는 오류를 표시. DC 적용기간 및 금리표 미확인 시 실패 유지. 수협 회원조합과 산림조합도 현재 실시간 성공 미확인.
- 진단: `rescue` 선택 시 미래에셋, MG, 삼성증권, 농축협, 수협, 우체국 6개 기관을 병렬 검사. 미래에셋 공시 원본 XLSX 다운로드 성공 시 진단 아티팩트에 저장하고 헤더 로그 범위를 확장합니다. MG 직접 조회 시 공개 텍스트만 저장합니다.

## 검증 범위
- 기존 40개 + 신규 6개 = 46개 단위 테스트 통과. 테스트에 모의 값만 사용, 저장 금리 JSON에 쓰지 않았습니다.
- YAML, 진단 Python 스크립트 문법 검증. 원본 ZIP과 금리 JSON SHA-256 동일.
- 현재 작업 환경에서 외부 서버 DNS 접속 실패. GitHub Actions 실제 실행 및 모든 기관의 실시간 수집 성공은 검증할 수 없습니다. 공개 사이트의 확인된 표기와 링크를 바탕으로 수정했으나 여전히 실제 HTML/XLSX 구조 및 네트워크 접근 확인이 필요합니다.
- 자동 업데이트 일정, 기존 정상 수집기, 화면 기능, 인증키, 저장 데이터는 보존됩니다.

## 확인한 공개 원문
- 미래에셋 공식 게시판: https://securities.miraeasset.com/bbs/board/message/list.do?categoryId=1494
- MG 공식 금고별 목록 예: https://www.kfcc.co.kr/map/list.do?key=%EC%8B%A0%EB%8B%B91.2.3%EB%8F%99&sel=1
- MG 공식 금리표 구조 예: https://www.kfcc.co.kr/map/goods_19.do?OPEN_TRMID=0101&gubuncode=13
- 우체국: https://www.epostbank.go.kr/CCUIII0000.do
- 농축협: https://wmall.nonghyup.com/servlet/SFDPW0160R.view
