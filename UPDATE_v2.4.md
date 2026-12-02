# RATEPICK v2.4 - GitHub 저장 충돌 복구

## 적용 범위
v2.3까지 적용된 저장소에 다음 파일만 덮어씁니다. 기존 금리 데이터 파일은 포함하지 않습니다.
- `.github/workflows/update.yml`
- `sync_rate_data.py`
- `tests/test_sync_rate_data.py`
- `UPDATE_v2.4.md`

## 해결하는 오류
`[rejected] HEAD -> main (fetch first)` / `failed to push some refs`.
수집 중 main이 변경되면 기존 방식의 git push가 거절되어 Pages 배포까지 중단됐습니다.

## 변경 방식
- 시작 시 main의 최신 커밋을 체크아웃합니다.
- 수집 후 원격 main을 다시 가져오고, 수집 시작 전 데이터/수집 결과/최신 main을 기관별로 비교합니다.
- 다른 기관 데이터 변경 및 소스코드 변경을 보존합니다. 동일 기관을 양쪽에서 서로 다르게 변경했다면 main 자료를 우선하며 경고를 기록합니다.
- 푸시 직전 main이 또 변경되면 최대 3회 저장을 시도합니다. 강제 푸시는 하지 않습니다.
- 저장이 최종 실패한 경우에만 `ratepick-unsaved-rates` 아티팩트에 수집 원본을 1일 보관합니다. 저장 실패 시 Pages 배포는 진행하지 않습니다.
- 원격 데이터의 스키마가 바뀌거나 Git 권한 오류가 있으면 안전하게 중단합니다.

## 적용 및 실행
1. 기존 수집이 실행 중이면 종료될 때까지 새 수집을 시작하지 않습니다.
2. 위 파일을 동일 경로로 모두 업로드하고 main에 커밋합니다.
3. Actions > RATEPICK - Collect and publish > Run workflow에서 main을 선택해 새 실행을 시작합니다. 기존 실패한 실행의 Re-run jobs는 사용하지 않습니다.
4. 수집 대상만 확인하려면 sources에 `mg,nh,post` 입력. 전체 수집은 공란.
5. `Keep latest successful source data` 및 `deploy` 성공 여부를 확인합니다.
6. 저장에 실패하면 새 실행의 Artifacts에서 `ratepick-unsaved-rates`를 만료 전에 다운로드할 수 있습니다.

## 검증
- 전체 71개 테스트 통과(기존 62개 + 신규 9개).
- 임시 bare Git 저장소와 shallow clone으로 원격 변경 및 푸시 경쟁 상황 재현 후 병합/재시도 성공.
- 기존 `site/data/rates.json` SHA-256 변경 없음.
- 실제 GitHub Actions 실행 및 금융기관별 신규 수집 결과는 미검증. 수집 단계 자체의 성공은 모든 금융기관이 정상 조회됐다는 뜻이 아닙니다.
