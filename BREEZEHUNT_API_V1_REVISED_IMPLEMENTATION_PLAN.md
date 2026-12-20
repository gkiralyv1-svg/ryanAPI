# BreezeHunt REST API v1 Implementation Plan

## Scope and guardrails

This document plans implementation of the approved `GET /api/breezehunt/forecast` contract. It does not implement the endpoint. The existing `/breezehunt` HTML page must remain unchanged in route, response format, and user-visible failure behavior.

The endpoint URL is unversioned: **`GET /api/breezehunt/forecast`**. “v1” identifies the contract release version, not part of the URL.

## Confirmed contract decisions

- The JSON response includes a `units` object.
- API hourly forecasts and daily summaries are sorted chronologically.
- Missing individual measurements and shorter measurement arrays retain the existing null-handling behavior.
- Error codes use lowercase snake_case.
- API responses use `Cache-Control: no-store`; this applies to responses from Flask, not caching inside the Cloudflare Worker.

## Files and independently testable steps

### 1. Configure upstream units

**File:** `breezehunt/forecast.py`

- Add `length_unit="metric"` to the marine API request.
- Add `wind_speed_unit="kmh"` to the weather API request.
- Preserve the existing coordinates, timezone, forecast-day count, and requested hourly fields.
- Keep swell period in seconds and direction values in degrees.

**Tests:** Extend `tests/test_breezehunt_forecast.py` to assert that the two unit parameters are sent along with the existing request parameters.

### 2. Add API-specific data retrieval and narrow validation

**File:** `breezehunt/forecast.py`

To keep existing HTML and CLI behavior intact, add a narrowly scoped API helper rather than changing the shared `get_forecasts()` or `build_forecasts()` behavior. The API helper would retrieve both upstream responses, validate only the structures required to build forecasts, then reuse `build_forecasts()`.

Proposed validation boundary:

- Require each response to be a JSON object with an `hourly` object and a `time` list containing strings.
- Permit measurement arrays to be absent or `None`, and permit arrays shorter than `time`; the existing builder returns `None` for unavailable values.
- If a measurement array is present and non-null, require it to be a list.
- Do not add general per-value normalization or change scoring behavior.

Raise a specific forecast-data validation exception for failures at this boundary. The API route can map it to `502 upstream_error`, while the existing HTML page and CLI remain unaffected.

**Tests:** Cover malformed outer structures, valid missing measurements, and short measurement arrays. Confirm the latter two retain existing null behavior.

### 3. Add the endpoint, ordering, and response serialization

**File:** `ryanapi/web.py`

- Add `GET /api/breezehunt/forecast`.
- Use the API-specific helper from step 2 and reuse `build_daily_summary()`.
- Sort a copy of the hourly forecasts by `time`, then build and sort daily summaries by `date`. Do not mutate the source list.
- Serialize the approved metadata, `units`, `hourly`, and `daily` fields through Flask’s JSON response handling.
- Preserve every contract field, including values represented as JSON `null`.
- Return `200` with empty hourly and daily arrays when there are no records.
- Set `Cache-Control: no-store` on both success and error responses from this API route.

**Tests:** In `tests/test_web.py`, assert response shape, metadata and units, null serialization, sorting, empty results, and the cache header.

### 4. Define deterministic API tie behavior without changing existing consumers

**Files:** `breezehunt/forecast.py`, `tests/test_web.py`, and existing relevant summary tests

The current `build_daily_summary()` selects:

- A daily peak by highest level, then greatest swell height, then greatest swell period.
- A best day by highest level, then greatest daily maximum height, then greatest average period.

For equal comparison keys, Python’s `max()` retains the first item encountered. Consequently, ties currently depend on input order.

**Proposed API rule:** Sort API hourly records by timestamp and daily records by date before using the existing summary builder. Retain its comparison keys. Equal peak records therefore select the earliest timestamp; fully tied best days select the earliest date.

Implement this only through the API’s sorted copies. Do not change `build_daily_summary()` or its callers, so HTML and CLI behavior remain as-is.

**Tests:** Add API tests with tied peak records and tied best days, asserting the proposed earliest-timestamp and earliest-date outcomes. Verify direct calls to the existing summary builder retain their current first-input-wins behavior for tied inputs.

### 5. Map failures to the approved JSON contract

**File:** `ryanapi/web.py`

Return the contract’s nested JSON error envelope and generic public messages. Do not expose upstream bodies, stack traces, or exception details.

| Failure | Status | Error code |
|---|---:|---|
| Upstream request timeout | 504 | `upstream_timeout` |
| Upstream HTTP 429 | 503 | `upstream_rate_limited` |
| Other upstream request/HTTP failure | 502 | `upstream_error` |
| Explicitly identified malformed upstream structure | 502 | `upstream_error` |
| Unexpected server-side failure | 500 | `internal_server_error` |

Handle timeout and HTTP 429 before the broader Requests exception case. Log unexpected server-side exceptions. Include `Retry-After` only when a reliable value is available. Apply `Cache-Control: no-store` to these error responses too.

**Tests:** Mock each error case and assert status, error code, generic message, no detail leakage, and `Retry-After` behavior where applicable.

### 6. Update the API contract

**File:** `BREEZEHUNT_API_CONTRACT.md`

- Mark the contract as approved for release v1 while retaining the unversioned endpoint path.
- Document the `units` object and exact values, matching the explicit upstream parameters.
- Document API ordering and tie-breaking.
- Document the lowercase snake_case error codes and `no-store` policy.
- Keep implementation status accurate; update it only after implementation and tests are complete.

### 7. Verify backward compatibility and dependencies

**Tests:** `tests/test_web.py` and `tests/test_breezehunt_forecast.py`

- Verify `/breezehunt` still returns HTML and retains its current request-failure rendering.
- Verify `/destinations/<origin>` retains its existing response and error style.
- Run the focused forecast and web tests, then the broader test suite if they pass.

**Dependencies:** No new dependency is planned. Flask and Requests are already listed in `requirements.txt`. Flask is absent from `pyproject.toml`, despite being used by the existing application; this plan leaves that unrelated packaging discrepancy unchanged.

## Cloudflare Worker verification limits

The Worker source is not present in this repository. Repository tests can verify that the Python application sends `length_unit=metric` and `wind_speed_unit=kmh` to the Worker endpoints, and that the Python layer handles returned statuses and headers as planned.

Those tests cannot verify that the Worker forwards the parameters to Open-Meteo, includes them in cache keys, or propagates upstream status codes and `Retry-After`. Confirming those behaviors requires inspecting or testing the Worker separately. `Cache-Control: no-store` on Flask responses will not disable or alter Worker-side caching.

## Remaining decisions requiring approval before implementation

1. **Tie rule:** Approve the proposed API-only rule: earliest timestamp wins a fully tied peak, and earliest date wins a fully tied best day.
2. **Worker forwarding:** Is repository-level verification sufficient, with Worker forwarding documented as unverified, or should implementation wait for Worker source/access so forwarding and cache-key behavior can also be confirmed?
3. **Validation boundary:** Approve the proposed narrow checks: required object/hourly/time structure, string timestamps, and list shape for any supplied, non-null measurement arrays; absent, null, or shorter measurement arrays remain valid and produce nulls.
