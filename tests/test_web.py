import pytest
import requests

from ryanapi import web
from breezehunt import forecast as forecast_module
from breezehunt.forecast import ForecastDataError


def test_projects_landing_page_links_to_both_applications(monkeypatch):
    def unexpected_airport_lookup():
        raise AssertionError("The projects landing page needs no flight data")

    monkeypatch.setattr(web, "get_airports", unexpected_airport_lookup)

    response = web.app.test_client().get("/")
    page = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Alkalmazások" in page
    assert "Ötletekből alkalmazások." in page
    assert "Válassz alkalmazást a kezdéshez!" in page
    assert 'href="/breezehunt"' in page
    assert 'href="/ryanair"' in page
    assert "Nagyhullám-előrejelzés és utazástervezés Nazaréba." in page
    assert "Repülőjáratok keresése és úti célok felfedezése" in page
    assert "BreezeHunt megnyitása" in page
    assert "Ryanair Finder megnyitása" in page
    assert 'aria-label="Nyelv"' in page
    assert page.count('class="active" aria-current="true"') == 2


@pytest.mark.parametrize(
    "language,expected_texts",
    [
        (
            "hu",
            (
                "Alkalmazások",
                "Válassz alkalmazást a kezdéshez!",
                "Nagyhullám-előrejelzés és utazástervezés Nazaréba.",
                "BreezeHunt megnyitása",
                "Repülőjáratok keresése és úti célok felfedezése.",
                "Ryanair Finder megnyitása",
            ),
        ),
        (
            "en",
            (
                "Projects",
                "Choose an application to get started.",
                "Big wave forecasts and travel planning for Nazaré.",
                "Explore BreezeHunt",
                "Search flights and discover destinations.",
                "Open Ryanair Finder",
            ),
        ),
    ],
)
def test_language_selection_from_either_card_updates_shared_landing_language(
    language,
    expected_texts,
):
    client = web.app.test_client()

    response = client.get(f"/language/{language}?next=/")
    assert response.status_code == 302
    assert response.headers["Location"] == "/"

    page_response = client.get("/")
    page = page_response.get_data(as_text=True)
    assert page_response.status_code == 200
    for text in expected_texts:
        assert text in page
    assert page.count('class="active" aria-current="true"') == 2
    assert 'href="/breezehunt"' in page
    assert 'href="/ryanair"' in page


def test_landing_language_links_return_to_projects_and_stop_card_clicks():
    client = web.app.test_client()
    page_response = client.get("/")
    page = page_response.get_data(as_text=True)

    assert page.count('href="/language/hu?next=/"') == 2
    assert page.count('href="/language/en?next=/"') == 2
    assert "event.stopPropagation()" in client.get(
        "/static/projects.js"
    ).get_data(as_text=True)


def test_projects_navigation_preserves_language_in_both_applications(
    monkeypatch,
):
    monkeypatch.setattr(web, "get_forecasts", lambda: [])
    monkeypatch.setattr(
        web,
        "get_airports",
        lambda: {"budapest": ["BUD"], "porto": ["OPO"]},
    )
    client = web.app.test_client()
    client.get("/language/en?next=/")

    ryanair_page = client.get("/ryanair").get_data(as_text=True)
    breezehunt_page = client.get("/breezehunt").get_data(as_text=True)

    assert 'class="active" aria-current="page">EN</a>' in ryanair_page
    assert 'class="active">EN</a>' in breezehunt_page


def test_landing_card_links_still_open_the_correct_application():
    page = web.app.test_client().get("/").get_data(as_text=True)

    assert 'href="/breezehunt"' in page
    assert 'href="/ryanair"' in page


def test_language_selection_rejects_external_next_destination():
    response = web.app.test_client().get(
        "/language/en?next=https://example.com"
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/ryanair"


def test_ryanair_finder_is_available_at_ryanair_and_keeps_index_endpoint(
    monkeypatch,
):
    monkeypatch.setattr(
        web,
        "get_airports",
        lambda: {"budapest": ["BUD"], "porto": ["OPO"]},
    )

    response = web.app.test_client().get("/ryanair")

    assert response.status_code == 200
    assert "Ryanair Finder" in response.get_data(as_text=True)
    assert 'action="/search"' in response.get_data(as_text=True)
    with web.app.test_request_context():
        assert web.url_for("index") == "/ryanair"


def test_language_fallback_redirects_to_ryanair_finder():
    response = web.app.test_client().get("/language/en")

    assert response.status_code == 302
    assert response.headers["Location"] == "/ryanair"


def test_destinations_route_still_returns_destinations(monkeypatch):
    monkeypatch.setattr(
        web,
        "get_destinations_for_origin",
        lambda origin: [f"{origin}-destination"],
    )

    response = web.app.test_client().get("/destinations/budapest")

    assert response.status_code == 200
    assert response.get_json() == ["budapest-destination"]


def forecast_record(timestamp):
    return {
        "time": timestamp,
        "swell_height": 6,
        "swell_period": 15,
        "swell_direction": 290,
        "wind_speed": 12,
        "wind_direction": 250,
        "level": 3,
    }


def test_breezehunt_forecast_api_sorts_and_serializes_ties(monkeypatch):
    monkeypatch.setattr(
        web,
        "get_api_forecasts",
        lambda: [
            forecast_record("2026-11-03T10:00"),
            forecast_record("2026-11-02T11:00"),
            forecast_record("2026-11-02T10:00"),
        ],
    )

    response = web.app.test_client().get("/api/breezehunt/forecast")
    data = response.get_json()

    assert response.status_code == 200
    assert response.content_type == "application/json"
    assert response.headers["Cache-Control"] == "no-store"
    assert data["location"] == {
        "name": "Nazaré",
        "latitude": 39.6115,
        "longitude": -9.0841,
    }
    assert data["timezone"] == "Europe/Lisbon"
    assert data["units"] == {
        "swell_height": "m",
        "swell_period": "s",
        "swell_direction": "degrees",
        "wind_speed": "km/h",
        "wind_direction": "degrees",
    }
    assert [record["time"] for record in data["hourly"]] == [
        "2026-11-02T10:00",
        "2026-11-02T11:00",
        "2026-11-03T10:00",
    ]
    assert [day["date"] for day in data["daily"]] == [
        "2026-11-02",
        "2026-11-03",
    ]
    assert data["daily"][0]["peak_time"] == "2026-11-02T10:00"
    assert data["daily"][0]["is_best_day"] is True
    assert data["daily"][1]["is_best_day"] is False


def test_breezehunt_forecast_api_returns_empty_arrays(monkeypatch):
    monkeypatch.setattr(web, "get_api_forecasts", lambda: [])

    response = web.app.test_client().get("/api/breezehunt/forecast")

    assert response.status_code == 200
    assert response.get_json()["hourly"] == []
    assert response.get_json()["daily"] == []
    assert response.headers["Cache-Control"] == "no-store"


def test_breezehunt_forecast_api_serializes_unavailable_values_as_null(
    monkeypatch,
):
    unavailable = forecast_record("2026-11-02T10:00")
    unavailable.update({
        "swell_height": None,
        "swell_period": None,
        "swell_direction": None,
        "wind_speed": None,
        "wind_direction": None,
        "level": None,
    })
    monkeypatch.setattr(
        web,
        "get_api_forecasts",
        lambda: [unavailable],
    )

    response = web.app.test_client().get("/api/breezehunt/forecast")
    data = response.get_json()

    assert data["hourly"][0] == unavailable
    assert data["daily"][0]["max_level"] is None
    assert data["daily"][0]["peak_time"] is None
    assert data["daily"][0]["is_best_day"] is False


@pytest.mark.parametrize(
    "error,status,code,retry_after",
    [
        (
            requests.exceptions.Timeout("secret timeout detail"),
            504,
            "upstream_timeout",
            None,
        ),
        (
            requests.exceptions.HTTPError(
                "secret rate-limit detail",
                response=requests.Response(),
            ),
            503,
            "upstream_rate_limited",
            "30",
        ),
        (
            requests.exceptions.HTTPError(
                "secret upstream detail",
                response=requests.Response(),
            ),
            502,
            "upstream_error",
            None,
        ),
        (
            requests.exceptions.ConnectionError("secret connection detail"),
            502,
            "upstream_error",
            None,
        ),
        (
            ForecastDataError("secret malformed-data detail"),
            502,
            "upstream_error",
            None,
        ),
        (
            RuntimeError("secret internal detail"),
            500,
            "internal_server_error",
            None,
        ),
    ],
)
def test_breezehunt_forecast_api_maps_errors_without_leaking_details(
    monkeypatch,
    error,
    status,
    code,
    retry_after,
):
    if isinstance(error, requests.exceptions.HTTPError):
        error.response.status_code = 429 if status == 503 else 502
        if retry_after:
            error.response.headers["Retry-After"] = retry_after

    def raise_error():
        raise error

    monkeypatch.setattr(web, "get_api_forecasts", raise_error)

    response = web.app.test_client().get("/api/breezehunt/forecast")
    data = response.get_json()

    assert response.status_code == status
    assert data["error"]["code"] == code
    assert "secret" not in response.get_data(as_text=True)
    assert response.headers["Cache-Control"] == "no-store"
    if retry_after:
        assert response.headers["Retry-After"] == retry_after
    else:
        assert "Retry-After" not in response.headers


def test_breezehunt_forecast_api_ignores_invalid_retry_after(monkeypatch):
    error_response = requests.Response()
    error_response.status_code = 429
    error_response.headers["Retry-After"] = "not-a-date"

    def raise_rate_limit():
        raise requests.exceptions.HTTPError(response=error_response)

    monkeypatch.setattr(web, "get_api_forecasts", raise_rate_limit)

    response = web.app.test_client().get("/api/breezehunt/forecast")

    assert response.status_code == 503
    assert "Retry-After" not in response.headers


def test_breezehunt_forecast_api_maps_invalid_swell_to_upstream_error(
    monkeypatch,
):
    monkeypatch.setattr(
        forecast_module,
        "get_marine_forecast",
        lambda: {
            "hourly": {
                "time": ["2026-11-02T10:00"],
                "swell_wave_height": ["6"],
                "swell_wave_period": [15],
                "swell_wave_direction": [290],
            },
        },
    )
    monkeypatch.setattr(
        forecast_module,
        "get_weather_forecast",
        lambda: {
            "hourly": {
                "time": ["2026-11-02T10:00"],
                "wind_speed_10m": [12],
                "wind_direction_10m": [250],
            },
        },
    )

    response = web.app.test_client().get("/api/breezehunt/forecast")

    assert response.status_code == 502
    assert response.get_json()["error"]["code"] == "upstream_error"
    assert response.headers["Cache-Control"] == "no-store"


def test_breezehunt_html_route_remains_html_on_request_failure(monkeypatch):
    def raise_request_error():
        raise requests.exceptions.ConnectionError("private upstream detail")

    monkeypatch.setattr(web, "get_forecasts", raise_request_error)

    response = web.app.test_client().get("/breezehunt")

    assert response.status_code == 200
    assert response.content_type.startswith("text/html")
    assert "Unable to retrieve the latest forecast." in response.get_data(
        as_text=True,
    )
    assert "private upstream detail" not in response.get_data(as_text=True)


def test_destinations_error_response_is_unchanged(monkeypatch):
    def raise_request_error(origin):
        raise requests.exceptions.ConnectionError("private upstream detail")

    monkeypatch.setattr(web, "get_destinations_for_origin", raise_request_error)

    response = web.app.test_client().get("/destinations/BUD")

    assert response.status_code == 502
    assert response.get_json() == {"error": "Route lookup unavailable"}


def test_search_displays_fares_for_both_directions(monkeypatch):
    airports = {
        "budapest": ["BUD"],
        "barcelona": ["BCN"],
    }
    calls = []

    def fake_get_ryanair_fares(origin, destination, month, currency):
        calls.append((origin, destination, month, currency))
        price = 42 if origin == "BUD" else 57
        return {
            "outbound": {
                "fares": [{
                    "day": "2026-11-10",
                    "departureDate": "2026-11-10T08:00:00",
                    "arrivalDate": "2026-11-10T11:00:00",
                    "price": {"value": price, "currencyCode": currency},
                }],
            },
        }

    monkeypatch.setattr(web, "get_airports", lambda: airports)
    monkeypatch.setattr(web, "get_ryanair_fares", fake_get_ryanair_fares)

    response = web.app.test_client().post(
        "/search",
        data={
            "origin": "budapest",
            "destination": "barcelona",
            "month": "2026-11",
            "currency": "EUR",
        },
    )

    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Budapest → Barcelona" in page
    assert "Barcelona → Budapest" in page
    assert "42.00" in page
    assert "57.00" in page
    assert calls == [
        ("BUD", "BCN", "2026-11-01", "EUR"),
        ("BCN", "BUD", "2026-11-01", "EUR"),
    ]


def test_breezehunt_period_analysis_page_and_navigation_link(monkeypatch):
    monkeypatch.setattr(web, "get_forecasts", lambda: [])
    client = web.app.test_client()

    page = client.get("/breezehunt/analysis")
    forecast_page = client.get("/breezehunt")

    assert page.status_code == 200
    assert "Forecast data only" in page.get_data(as_text=True)
    assert "period-analysis.js" in page.get_data(as_text=True)
    assert "/breezehunt/analysis" in forecast_page.get_data(as_text=True)


def test_breezehunt_period_analysis_api_returns_analysis(monkeypatch):
    records = [
        {
            "time": "2026-12-20T08:00",
            "swell_wave_height": 6,
            "swell_wave_period": 13,
            "swell_wave_peak_period": 16,
            "swell_wave_direction": 310,
        },
        {
            "time": "2026-12-20T09:00",
            "swell_wave_height": None,
            "swell_wave_period": None,
            "swell_wave_peak_period": 15,
            "swell_wave_direction": None,
        },
    ]
    monkeypatch.setattr(
        web,
        "fetch_marine_analysis",
        lambda start, end: {
            "available_window": {
                "start": "2026-12-20",
                "end": "2026-12-26",
            },
            "records": records,
        },
    )

    response = web.app.test_client().get(
        "/api/breezehunt/analysis"
        "?start_date=2026-12-20&end_date=2026-12-20"
    )
    data = response.get_json()

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert data["source"]["type"] == "forecast"
    assert data["timezone"] == "Europe/Lisbon"
    assert data["requested_range"] == {
        "start": "2026-12-20",
        "end": "2026-12-20",
    }
    assert data["hourly"][0]["time"] == "2026-12-20T08:00"
    assert data["hourly"][0]["period_difference"] == 3
    assert data["hourly"][1]["period_difference"] is None
    assert data["summary"]["swell_wave_period"]["valid_count"] == 1
    assert data["daily"][0]["record_count"] == 2


def test_breezehunt_period_analysis_api_validates_range_before_fetching(
    monkeypatch,
):
    def unexpected_fetch(*args):
        raise AssertionError("Invalid date range must not trigger retrieval")

    monkeypatch.setattr(web, "fetch_marine_analysis", unexpected_fetch)

    response = web.app.test_client().get(
        "/api/breezehunt/analysis"
        "?start_date=2026-12-30&end_date=2026-12-20"
    )
    data = response.get_json()

    assert response.status_code == 400
    assert data["error"]["code"] == "invalid_date_range"
    assert response.headers["Cache-Control"] == "no-store"
