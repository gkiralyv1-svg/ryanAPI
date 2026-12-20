# BreezeHunt Forecast API Contract

Approved contract, release v1. The endpoint remains unversioned; “v1” identifies this contract release, not part of the URL. This document describes the contract and does not by itself assert that implementation or deployment is complete.

## 1. Method and endpoint

```http
GET /api/breezehunt/forecast
Accept: application/json
```

The endpoint returns the current fixed-location BreezeHunt forecast. It does not accept a location parameter: the existing forecast integration is configured for Nazaré.

## 2. Successful response

Return **`200 OK`** with `Content-Type: application/json`. The response contains metadata, hourly forecasts, and daily summaries:

```json
{
  "location": {
    "name": "Nazaré",
    "latitude": 39.6115,
    "longitude": -9.0841
  },
  "timezone": "Europe/Lisbon",
  "units": {
    "swell_height": "m",
    "swell_period": "s",
    "swell_direction": "degrees",
    "wind_speed": "km/h",
    "wind_direction": "degrees"
  },
  "hourly": [
    {
      "time": "2026-11-02T10:00",
      "swell_height": 3.5,
      "swell_period": 13.0,
      "swell_direction": 290.0,
      "wind_speed": 12.0,
      "wind_direction": 250.0,
      "level": 1
    },
    {
      "time": "2026-11-02T11:00",
      "swell_height": 6.2,
      "swell_period": 15.0,
      "swell_direction": 300.0,
      "wind_speed": 15.0,
      "wind_direction": 270.0,
      "level": 3
    }
  ],
  "daily": [
    {
      "date": "2026-11-02",
      "min_swell_height": 3.5,
      "max_swell_height": 6.2,
      "avg_swell_period": 14.0,
      "max_level": 3,
      "peak_time": "2026-11-02T11:00",
      "is_best_day": true
    },
    {
      "date": "2026-11-03",
      "min_swell_height": 2.8,
      "max_swell_height": 4.1,
      "avg_swell_period": 12.5,
      "max_level": 2,
      "peak_time": "2026-11-03T14:00",
      "is_best_day": false
    }
  ]
}
```

### Field definitions

| Field | Type | Meaning |
|---|---|---|
| `location` | object | Fixed forecast location metadata |
| `location.name` | string | Human-readable location name |
| `location.latitude` | number | Latitude in decimal degrees |
| `location.longitude` | number | Longitude in decimal degrees |
| `timezone` | string | IANA timezone used for forecast timestamps and daily grouping |
| `units` | object | Units for measurement fields |
| `hourly` | array of objects | Hourly forecast records, in timestamp order |
| `hourly[].time` | string | Local timestamp formatted `YYYY-MM-DDTHH:MM` |
| `hourly[].swell_height` | number or `null` | Swell height, meters |
| `hourly[].swell_period` | number or `null` | Swell period, seconds |
| `hourly[].swell_direction` | number or `null` | Swell direction, degrees |
| `hourly[].wind_speed` | number or `null` | Wind speed, km/h |
| `hourly[].wind_direction` | number or `null` | Wind direction, degrees |
| `hourly[].level` | integer or `null` | Existing swell classification: 0–3 |
| `daily` | array of objects | Daily summaries, ordered by local date |
| `daily[].date` | string | Local calendar date formatted `YYYY-MM-DD` |
| `daily[].min_swell_height` | number or `null` | Minimum available swell height that day, meters |
| `daily[].max_swell_height` | number or `null` | Maximum available swell height that day, meters |
| `daily[].avg_swell_period` | number or `null` | Mean of available swell periods that day, seconds |
| `daily[].max_level` | integer or `null` | Highest available classification that day, 0–3 |
| `daily[].peak_time` | string or `null` | Timestamp for the selected peak forecast record |
| `daily[].is_best_day` | boolean | Whether the day is selected as the best among valid days |

The direction fields are numeric degrees as returned by the existing forecast source. This contract does not add a directional convention or change direction values.

The Python application requests metric marine height and wind speed in km/h. The Cloudflare Worker source is not in this repository, so whether it forwards these parameters to the upstream provider is an external dependency and cannot be verified here.

## 3. Null and missing values

- A known forecast measurement that is unavailable is represented as JSON `null`, not omitted or replaced with zero.
- For example, an unmatched weather timestamp yields `null` for `wind_speed` and `wind_direction`. Missing swell height or period also means `level` is `null`.
- Daily summary measurements and `peak_time` are `null` when the required source values are unavailable. A day without any valid level has `max_level: null` and `is_best_day: false`.
- The endpoint should return all documented fields for each record, even when their value is `null`. This makes client parsing predictable.
- Missing measurement arrays, `null` measurement arrays, and shorter-than-time measurement arrays are treated as unavailable measurements and yield `null` values where applicable.
- A valid response with no forecast records should be `200 OK` with `"hourly": []` and `"daily": []`, consistent with the current page’s handling of an empty result rather than treating it as an upstream error.
- Upstream timestamp values must be strings in the consistent `YYYY-MM-DDTHH:MM` format. Invalid required response structures or timestamps are unusable upstream data.

## 4. Ordering and tie-breaking

- Hourly records are ordered by timestamp ascending.
- Daily summaries are ordered by local date ascending.
- The API sorts hourly records before building daily summaries. For equal peak comparison values (level, swell height, and swell period), the earliest timestamp wins.
- For fully tied best-day comparison values (maximum level, maximum swell height, and average swell period), the earliest date wins.
- These deterministic rules apply to the API route only. The shared `build_daily_summary()` behavior and its other callers are not changed.

## 5. Error response and status codes

Use a consistent JSON error envelope and do not include upstream response bodies, stack traces, or other internal details:

```json
{
  "error": {
    "code": "upstream_timeout",
    "message": "The forecast provider did not respond in time."
  }
}
```

| Status | Error code | Use |
|---|---|---|
| `502 Bad Gateway` | `upstream_error` | Worker/upstream returned an unsuccessful response, or returned malformed/unusable forecast data |
| `503 Service Unavailable` | `upstream_rate_limited` | Upstream rate-limited the forecast request; include `Retry-After` only if a reliable retry interval is available |
| `504 Gateway Timeout` | `upstream_timeout` | A request to the Worker timed out |
| `500 Internal Server Error` | `internal_server_error` | Unexpected server-side failure; return a generic message, not exception details |

An upstream rate limit is not a rate limit imposed on this API’s caller. Mapping it to `503` communicates temporary provider unavailability.

Example timeout response:

```http
HTTP/1.1 504 Gateway Timeout
Content-Type: application/json
```

```json
{
  "error": {
    "code": "upstream_timeout",
    "message": "The forecast provider did not respond in time."
  }
}
```

## 6. Location and timezone

The response identifies the configured location as Nazaré at latitude `39.6115`, longitude `-9.0841`, and reports `Europe/Lisbon` as the timezone. These match the current forecast module’s configuration.

Hourly timestamps are currently local wall-clock strings without a UTC offset. The `timezone` field clarifies their intended timezone and daily date grouping. This preserves current processing output, though it means a timestamp during a daylight-saving transition may not identify a unique instant. A future contract revision could adopt offset-aware timestamps, but changing the current representation should not be done implicitly.

## 7. Cache behavior

The Python forecast module requests data from the Cloudflare Worker’s `/marine` and `/weather` endpoints. The Worker source, cache configuration, cache-key behavior, and response headers are not in this repository. Worker forwarding of unit parameters and cache behavior therefore remain unverified external dependencies; this API contract makes no claim about Worker cache duration, cache hits, or cache-key composition.

The Flask API returns `Cache-Control: no-store` so clients and intermediary caches do not independently retain forecast responses. This response header applies at the Flask API layer and does not disable or alter Cloudflare Worker caching.

## 8. API versioning

The release v1 contract uses this unversioned path:

```text
/api/breezehunt/forecast
```

Keep its response stable: adding optional fields may be compatible, but renaming/removing fields, changing types, changing timestamp meaning, or altering the null policy should be treated as breaking. If a breaking contract change becomes necessary, introduce a versioned endpoint such as `/api/v1/breezehunt/forecast` and preserve the existing route for existing clients during migration.

“v1” is the contract release version, not a URL segment. The web page remains at `/breezehunt` and continues to return HTML.

## Reused Python functions and processing changes

The route reuses:

- The upstream retrieval and `build_forecasts()` processing to combine marine and weather forecasts after API-specific structure validation.
- `build_daily_summary(forecasts)` to create the daily summaries.
- Indirectly, `build_forecasts()` joins values by timestamp, and `classify_swell()` supplies the existing level scoring.

API-specific timestamp ordering and narrow upstream structure validation do not change the shared `build_daily_summary()` behavior or the existing `/breezehunt` HTML route and CLI behavior. API errors use the JSON contract and remain separate from the page’s HTML error rendering.
