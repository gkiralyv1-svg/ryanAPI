# BreezeHunt REST API v1 Implementation Plan

## Scope and guardrails

This document plans implementation of the approved `GET /api/breezehunt/forecast` contract. It does not implement the endpoint. The existing `/breezehunt` HTML page must remain unchanged in route, response format, and user-visible failure behavior.

The contract currently specifies an unversioned URL even though it is referred to as v1. The plan follows the contract path; confirm whether “v1” is only a release label or should be part of the URL before implementation.

## Files to modify

| File | Planned changes |
|---|---|
| `breezehunt/forecast.py` | Set explicit upstream measurement units. Add narrow validation and a distinguishable exception for malformed/unusable provider data if needed for the API’s `502` mapping. |
| `ryanapi/web.py` | Add the JSON route, sort API records, assemble and serialize the contract response, apply `no-store`, and map failures to JSON status/error responses. Keep existing routes and their behavior intact. |
| `tests/test_breezehunt_forecast.py` | Test explicit unit parameters and preserve current forecast-building behavior. |
| `tests/test_web.py` | Test endpoint success, schema, ordering, empty data, cache header, error mapping, and existing HTML-route compatibility. |
| `BREEZEHUNT_API_CONTRACT.md` | Once implementation is complete, update proposal/approval wording and any statements that no longer describe the implemented state. |

No dependency manifest changes are planned. `requirements.txt` already includes Flask and Requests, and this work requires no new package. `pyproject.toml` does not declare Flask although the existing app imports it; address that separately only if this feature is expected to make `pyproject.toml` a complete installation source.

## Independently testable implementation steps

### 1. Configure upstream units

**File:** `breezehunt/forecast.py`

- Add `length_unit="metric"` to the marine API request.
- Add `wind_speed_unit="kmh"` to the weather API request.
- Keep the existing coordinates, timezone, forecast-day count, and requested hourly fields unchanged.
- Swell period remains in seconds and direction values in degrees; do not transform those values.

**Tests:** In `tests/test_breezehunt_forecast.py`, mock the Requests calls and assert the exact parameters sent to each upstream endpoint, including the unit settings. Retain the existing tests for joining marine and weather records, classifications, and missing weather timestamps.

### 2. Add API route and chronological output

**File:** `ryanapi/web.py`

- Add `GET /api/breezehunt/forecast` as a separate Flask route.
- Reuse `get_forecasts()` and `build_daily_summary()` rather than duplicating data retrieval, swell scoring, or aggregation.
- Sort a new list of hourly forecast records by `time` before summarizing; do not mutate a shared input list.
- Build daily summaries from the sorted records and sort the daily output by `date`.
- Preserve source values and existing timestamp strings. The sort provides lexical ordering of the contract’s `YYYY-MM-DDTHH:MM` local timestamps; it does not convert them to timezone-aware instants.

**Tests:** Use unsorted mocked hourly input and assert both the response’s hourly timestamps and daily dates are sorted. Verify daily summaries are calculated from the same hourly records.

### 3. Assemble and serialize the success response

**File:** `ryanapi/web.py`

Return JSON with the contract’s top-level shape and metadata:

- `location`: Nazaré and its configured latitude/longitude.
- `timezone`: `Europe/Lisbon`.
- `units`: swell height in meters, swell period in seconds, swell and wind directions in degrees, and wind speed in km/h.
- `hourly`: all documented hourly keys.
- `daily`: all documented daily keys, including `is_best_day`.

Use Flask’s JSON response handling. Preserve all documented fields when values are unavailable so Python `None` serializes as JSON `null`; do not replace unavailable measurements with zero or omit keys. Return `200` with empty hourly and daily arrays when there are no forecast records. Add `Cache-Control: no-store` to this endpoint’s responses without changing other routes.

**Tests:** Assert response status and JSON content type; exact metadata, field presence, values and null serialization; empty-array success; and the `Cache-Control: no-store` header.

### 4. Validate upstream data needed by the contract

**File:** `breezehunt/forecast.py` (or a narrowly scoped helper in that module)

- Check the minimum required upstream structure before builders index it, so malformed data can be identified as a provider/data failure rather than accidentally becoming an internal `500`.
- Use a specific validation exception or equivalent narrow signal that the route can map to `502 UPSTREAM_ERROR`.
- Treat expected unavailable measurements as valid nulls. Validation must not reject missing individual measurement values that the contract allows to be `null`.

**Tests:** Cover missing required structures and malformed required timestamp/data containers, and verify these are distinguished from valid null measurements. The precise validation boundary is a technical uncertainty listed below and should be agreed before coding.

### 5. Map failures to the approved JSON error contract

**File:** `ryanapi/web.py`

Return an `error` object containing a stable `code` and generic `message`; do not return upstream response bodies, stack traces, or exception details.

| Failure | Status | Error code |
|---|---:|---|
| Upstream request timeout | 504 | `UPSTREAM_TIMEOUT` |
| Upstream HTTP 429 | 503 | `UPSTREAM_RATE_LIMITED` |
| Other upstream unsuccessful response or network/request failure | 502 | `UPSTREAM_ERROR` |
| Explicitly identified malformed/unusable upstream data | 502 | `UPSTREAM_ERROR` |
| Unexpected server-side failure | 500 | `INTERNAL_ERROR` |

Check timeout and 429 cases before the broader `RequestException` handling. Log unexpected failures using the application’s logger. Include `Retry-After` only if a trustworthy interval is available; do not invent one. Keep this API error handling independent of the existing HTML route’s request-failure rendering and the existing flat error style on `/destinations/<origin>`.

**Tests:** Mock each failure category and assert the HTTP status, JSON envelope, code, generic message, absence of provider details, and presence of `Retry-After` only when supplied reliably. Include a generic unexpected exception case.

### 6. Verify backward compatibility and update the contract document

**Files:** `tests/test_web.py`, `BREEZEHUNT_API_CONTRACT.md`

- Add or retain a regression test that `/breezehunt` continues to return HTML and renders its existing request-error message on `RequestException`.
- Verify `/destinations/<origin>` behavior and its flat error response remain unchanged.
- Update the contract document’s proposal/approval and implementation-status wording after the endpoint is implemented; do not document implementation as complete before it is verified.
- Run the focused forecast and web tests, then the existing test suite if focused tests pass.

## Expected test outcomes

1. Upstream request mocks receive the explicit unit parameters along with unchanged location, timezone, and hourly fields.
2. Forecast joining, classifications, null handling, and daily summary calculations remain consistent with existing tests.
3. API success is `200` JSON with the approved response shape, metadata, units, sorted arrays, and explicit `null` values.
4. No forecast data produces `200` with `hourly: []` and `daily: []`.
5. Timeout, rate limit, other upstream failure, malformed provider data, and unexpected server error produce their respective status and error code from the mapping table, without leaking internal details.
6. API responses include `Cache-Control: no-store`.
7. `/breezehunt` remains HTML with its current behavior; `/destinations/<origin>` retains its existing behavior.
8. No new dependency is required, and no dependency manifest changes are expected.

## Remaining technical uncertainties

1. **URL versioning:** The contract specifies `/api/breezehunt/forecast` while calling the approved contract v1. Confirm whether v1 is a document/release label or should be included in the URL.
2. **Worker forwarding:** The Worker implementation is not present in this repository. Confirm it forwards `length_unit` and `wind_speed_unit` to Open-Meteo and propagates relevant status codes and any reliable `Retry-After` header.
3. **Malformed-data boundary:** Define which malformed structures or values make data “unusable” and therefore map to `502`—for example, absent `hourly`/`time` containers, invalid timestamps, mismatched array lengths, wrong measurement types, or non-finite numeric values. Allowed unavailable measurements must remain valid nulls.
4. **Timestamp ordering semantics:** Sorting the contract’s local wall-clock timestamp strings gives chronological lexical order for ordinary values, but timestamps do not include UTC offsets and can be ambiguous around daylight-saving transitions. Confirm this matches the intended contract; do not silently change timestamp representation.
5. **Tie behavior:** The daily best-day and peak-record helpers have existing tie behavior. Confirm that retaining it, with sorted input as described, is acceptable; otherwise the contract must define tie-breaking explicitly.
6. **Packaging source:** Flask is listed in `requirements.txt` but not in `pyproject.toml`. Confirm which manifest is authoritative for deployment before deciding whether to address the pre-existing metadata discrepancy.
