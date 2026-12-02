# RATEPICK v3.1 — 테스트/배포 오류 복구 패치

## 변경 사항
- v3.0의 테스트 파일 및 공시 테스트 fixture를 동일 버전으로 정리합니다.
- 실제 API 인증키와 외부 네트워크 없이 Python 회귀 테스트를 수행합니다. 미처 모의 처리하지 않은 접속이 있으면 실패로 처리합니다.
- 테스트 실패 시 Actions Summary에 실패한 테스트 이름과 traceback을 표시합니다. 테스트를 건너뛰거나 오류를 무시하지 않습니다.
- LIVE 자산 계산 Node 테스트도 배포 전에 실행합니다.
- 연금 API 진단 Summary에 사용한 Secret 이름만 표시합니다. 인증키 값은 노출하지 않습니다.
- 기존 수집 코드, 화면, site/data/rates.json, 연금 원본 및 개인 저장 정보는 변경하지 않습니다.

## 적용 방법
압축을 풀어 각 파일을 동일한 경로에 덮어씁니다. 특히 .github/workflows/update.yml과 tests/ 폴더의 하위 파일을 누락하지 마세요. main 브랜치에 반영한 뒤 기존 실패 실행의 Re-run이 아니라 신규 Run workflow를 실행합니다.

1. RATEPICK - Collect and publish → sources: publish-only (기존 저장 자료와 v3.0 화면 재배포)
2. RATEPICK - Check pension API → Run workflow (별도 입력 불필요). Summary에서 Credential name: FSS_PENSION_API_KEY 확인.
3. API 진단이 끝나면 새 ratepick-pension-api-check.zip Artifact를 내려받아 공유합니다. 이전 인증키 테스트 결과와 구분해야 합니다. 인증키 자체를 공유할 필요는 없습니다.
4. 대출 및 연금저축의 기존 Finlife API 수집은 별도로 annuity,mortgage,jeonse,credit 실행으로 검증합니다.

연금 진단은 실제 자동 수집 통합과 별개입니다. code 000으로 유효한 응답이 나와도 제공기관과 취급사업자를 혼동하지 않도록 실제 필드 검증이 필요합니다. 그 전에는 공식 엑셀 데이터 유지합니다.

## 검증 범위
- 로컬 Python 3.13.5: 123개 회귀 테스트 통과, 외부 접속 0회, 기존 금리 파일 SHA-256 동일.
- Node: LIVE 기능 7개 테스트 통과.
- 실제 GitHub의 실패 테스트 traceback은 첨부 화면에 없어 특정 실패 원인은 아직 확정하지 못했습니다. 이 패치는 확인 가능한 테스트 버전 및 실행 환경을 정리합니다. 실제 GitHub 배포 및 새 연금 인증키 유효성은 미검증입니다.
