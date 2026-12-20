# BreezeHunt REST API Contract Review

## Review against the repository

**No application files were modified.** The proposed route does not exist yet; this review compares its proposed behavior with the current forecast and Flask code.

## Confirmed decisions

- **Endpoint intent and method:** `GET /api/breezehunt/forecast` is an additive API proposal. No matching route currently exists. Adding a separate route would leave the existing `/breezehunt` HTML route intact.
- **Fixed coordinates and timezone:** `39.6115`, `-9.0841`, and `Europe/Lisbon` match the constants used in `breezehunt/forecast.py`. The source comments identify the location as Nazaré, though there is no separate location-name constant.
- **Forecast keys:** The hourly dictionaries produced by `build_forecasts()` have exactly `time`, `swell_height`, `swell_period`, `swell_direction`, `wind_speed`, `wind_direction`, and `level`.
- **Daily keys:** `build_daily_summary()` produces `date`, `min_swell_height`, `max_swell_height`, `avg_swell_period`, `max_level`, `peak_time`, and `is_best_day`. These match the proposed names.
- **Broad types:** Timestamps and dates are strings; measurements are numeric or `None`; classification values are integers or `None`; and `is_best_day` is a boolean. JSON serialization would represent Python `None` as `null`.
- **Scoring and missing hourly values:** `classify_swell()` returns an integer level from 0 to 3 when both swell height and period are available, otherwise `None`. Missing weather matches or unavailable/out-of-range hourly values are returned as `None` by the forecast processing.
- **Daily summary null behavior:** Empty measurement collections produce `None` for their corresponding min/max/average fields. When there are no valid levels, `max_level` and `peak_time` are `None`, and `is_best_day` is `False`.
- **Empty input:** `build_daily_summary([])` returns `[]`. An empty marine time list produces an empty hourly list. The proposed `200` with empty arrays is consistent with the processing output, although the current page’s behavior is simply to render without its forecast section—it does not define an API status contract.
- **Reuse:** `get_forecasts()` retrieves and combines hourly data; `build_forecasts()` joins by timestamp and calls `classify_swell()`; `build_daily_summary()` computes daily output. Reusing these does not require changing the scoring logic.
- **Web compatibility:** The existing page catches `RequestException`, renders an error message, and otherwise retains HTML behavior. A separate JSON route can have its own error behavior without changing that route.

## Decisions requiring correction or qualification

- **Wind-speed units:** The proposed `km/h` unit is **not explicitly set in the repository’s request parameters**. `get_weather_forecast()` requests `wind_speed_10m` but does not pass a `wind_speed_unit` parameter. Open-Meteo’s default for this field is km/h, so the proposed unit is consistent with that provider default, but it is not guaranteed by the checked-in query itself. The Worker source is also unavailable here, so any Worker-side transformation cannot be ruled out. Either document km/h as dependent on the upstream default or explicitly confirm/set the unit before treating it as a guaranteed contract.
- **Other units:** Likewise, the marine request asks for `swell_wave_height`, `swell_wave_period`, and `swell_wave_direction`, but includes no unit overrides. The proposed meters, seconds, and degrees align with the usual Open-Meteo variable units, but those units are not explicitly encoded by the Python query. The proposed `units` object would be new API metadata, not data currently returned by the processing functions.
- **Daily output is not sorted explicitly:** The implementation preserves first-seen order from the hourly input and groups days in that order; it does not sort hourly records or daily summaries. “Ordered by timestamp/date” is only safe if the upstream data ordering is guaranteed. To match actual behavior precisely, specify source order, or sort deliberately in the API/processing layer.
- **Error response shape:** The proposed nested form, `{"error":{"code":"…","message":"…"}}`, differs from the existing JSON route convention in `ryanapi/web.py`, which returns a flat string such as `{"error":"Route lookup unavailable"}`. A structured envelope is possible for this new API, but it is a new convention and should be a conscious choice rather than described as existing behavior.
- **Error statuses and mappings are proposals, not current behavior:** `/destinations/<origin>` maps `RequestException` to `502`. The BreezeHunt page instead catches `RequestException` and returns a rendered page (normally `200`). No code currently maps an upstream rate limit to `503`, a timeout to `504`, or unexpected errors to a JSON `500`.
- **Timeout handling:** Forecast HTTP calls use a 30-second timeout. A timeout is a `RequestException`, and the current page treats it like other request failures. Mapping it to `504` would require explicit new handling in the API route.
- **Rate-limit handling:** The weather-fetch function logs status `429` before calling `raise_for_status()`. The marine-fetch function has no equivalent special logging. If the Worker propagates a `429`, it becomes an HTTP error under the current code, but no current code maps it to the proposed `503` contract.
- **Malformed upstream data:** `build_forecasts()` directly indexes expected keys such as `hourly` and `time`. Missing or malformed structures can raise errors that are not handled by the BreezeHunt page’s `RequestException` catch. Mapping those failures to `502` would require new handling and careful separation from genuine internal errors.
- **All fields always present:** Current builders include their documented output keys, but they do not validate or normalize every upstream value’s type. A contract guaranteeing every field with a particular JSON type is stronger than the current code for malformed or unexpected provider data.
- **Location name:** The code’s comments and URLs indicate Nazaré, but `"name": "Nazaré"` is not currently emitted by forecast processing or read from a location metadata object. It would be static API metadata.
- **Cache claims:** The Python code calls the Worker’s `/marine` and `/weather` endpoints, but no Worker implementation or cache headers are checked in. The 30-minute TTL and cache-key behavior cannot be confirmed from this repository. `Cache-Control: no-store` on the Flask response would be a new downstream-client policy; it would not itself disable the Worker’s internal cache.
- **Versioning:** Starting unversioned and reserving a versioned path for breaking changes is a reasonable policy, but it is not established by existing routes or tests. It is a proposed API governance decision.

## Open questions

1. Should units be explicitly guaranteed by setting upstream unit parameters, or should the API document the provider’s defaults?
2. Can the Worker alter units, cache keys, status codes, or response bodies? Its code/configuration is not present here.
3. Should arrays preserve upstream order, or should the API guarantee sorted hourly timestamps and dates?
4. Should the new endpoint use the existing flat `{"error":"…"}` style, or establish the proposed structured error object?
5. Which upstream failures should map to `502`, `503`, and `504`, and should unexpected processing errors return a JSON `500`?
6. Should timestamps remain local strings without offsets? The current upstream requests specify `Europe/Lisbon`, but the output timestamp does not include a UTC offset.
7. Should the API expose the location name as static metadata, given that only coordinates and timezone are configured directly in the forecast module?

The response fields and processing reuse largely match the implementation. The main changes needed to make the contract accurately grounded are to qualify the unit guarantees, avoid claiming sorted results unless sorting is added, and label cache/error/versioning behavior as new API decisions rather than existing behavior.
