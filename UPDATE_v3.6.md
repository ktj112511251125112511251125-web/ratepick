# RATEPICK v3.6

## Apply
Extract this ZIP and replace the files at their matching paths in the existing repository. Commit all files together. Do not replace `site/data/rates.json` or any credentials. Run `RATEPICK - Collect and publish` on main with `sources=annuity` to retrieve the newly supported 10-year return field and deploy. A blank sources input runs all collectors. `publish-only` deploys the updated interface but cannot retrieve the newly supported field.

## Changes
- Fix the existing navigation regression test: validate the local script path independently of the cache-busting URL query, and verify that the script exists. No tests are disabled.
- Add the observed official `earnRate10` field, preserving 0, negative numbers, and unknown values separately. Do not estimate any missing returns.
- Show available 3/5/7/10-year returns directly in the performance comparison table. Show the 1-year column only when numeric values exist. Click each metric header to switch between ascending and descending order; missing values are placed last.
- Default to active products and all coverage levels; stopped, unknown and all sales states remain selectable. Retain the full set of saved disclosure options. Filter by guarantee status, category and financial sector.
- Separate insurance published rates, minimum guarantee descriptions and channel fee structures from historical performance. The all-feeds view distinguishes non-applicable fields.
- Keep the existing API keys, schedules, personal asset storage and other collectors unchanged.

## Verification
141 offline Python regression tests passed (including five new return-field tests); seven LIVE calculation tests passed. No unexpected external requests during regression tests, and the saved rates file hash was unchanged. JavaScript syntax check passed. Chromium UI checks using a synthetic fixture, injected locally (the normal navigation URL was blocked by the test environment), passed for period columns, bidirectional sorting, sales/coverage/guarantee filters, insurance/mixed tables, and runtime errors. Live API calls and GitHub deployment are not tested here. Test data are not included in the public rates file.
