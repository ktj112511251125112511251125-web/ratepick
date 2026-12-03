# RATEPICK v4.0 - Interest timeline / LIVE

## Apply
- Unzip into the existing RATEPICK repository, preserving `site/` and `tests/` paths. Replace the four matching files.
- Run GitHub Actions `RATEPICK - Collect and publish` with `sources` set to `publish-only`.
- Refresh the page with Ctrl+F5. Back up your personal data before updating.

## Changes
- The main LIVE number shows estimated accumulated net interest from the registered asset/loan start or reference dates, not just today's interest. Today's net interest remains visible.
- The interest timeline shows today, accrued to date, future expected interest and total contract-period expected interest, with a breakdown by product type.
- Today's interest is included in accrued interest. Total contract-period interest is accrued plus future interest, not accrued plus today's interest plus future interest.
- Assets use their entered maturity dates and payment model. Contract loans use their repayment schedule, including registered partial prepayments. Overdraft forecasts require a future maturity date and assume current used balance and rate continue. Legacy balance-only loans have no future forecast. Missing projections are excluded from the projected subtotals; projected net interest is not shown when a valid registered product lacks a forecast. Incomplete entries are excluded and counted separately.
- All amounts are estimates, not actual bank transaction records. Historical rate changes, unrecorded transactions, fees, taxes, and interest before the input reference date are not reconstructed. Different products have different maturities; the aggregate is not a same-period return.
- Existing storage keys, loan repayment/history handling, collection logic and rate data are unchanged. No API keys or personal data are included.

## Verification
- `node --test tests/live_v3_test.cjs`: 34 tests passed, including 26 previous tests and 8 new timeline tests.
- Desktop and mobile Chromium rendering with in-memory sample storage and a mocked rate response passed; no runtime errors or page-wide horizontal overflow. The preview uses illustrative data, not personal information. Live GitHub deployment and the full Python collector test suite have not been run for this patch.
