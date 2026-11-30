# Android Studio WebView 연동 예제 (미빌드)

1. Android Studio > New Project > Empty Views Activity (Kotlin), 최소 SDK 24 이상 선택.
2. 생성된 MainActivity.kt를 예제 MainActivity.kt의 내용으로 교체. package 이름은 실제 프로젝트와 맞춥니다.
3. `site`와 `host`의 YOUR_GITHUB_ID를 실제 소문자 GitHub 사용자명으로 교체합니다. 저장소 이름이 다르면 URL과 경로 제한도 수정합니다.
4. AndroidManifest.xml의 `<manifest>` 내부, `<application>` 외부에 아래 권한 추가:

```xml
<uses-permission android:name="android.permission.INTERNET" />
```

5. Run으로 에뮬레이터 또는 기기에서 테스트. GitHub Pages가 먼저 배포되어 정상 접속되어야 합니다.
6. JavaScript/DOM Storage는 이자 시계와 로컬 보유내역 저장에 필요합니다. HTTPS 외부 링크는 브라우저로 열리도록 제한합니다. CSV 다운로드는 기본 WebView에서 별도 구현이 필요할 수 있습니다. 앱의 로컬 저장소는 PC 웹 브라우저의 저장소와 공유되지 않습니다. 개인 정보나 API 키를 앱에 넣지 않습니다.

네이티브 앱으로 확장 시 같은 주소의 `/ratepick/data/rates.json`에서 `sources` 객체를 읽어 화면을 구성하면 됩니다. `updated_at`, 기관별 `status`, `last_success`, DC `valid_from`/`valid_to`를 함께 표시하세요.
