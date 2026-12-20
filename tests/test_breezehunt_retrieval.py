from datetime import date

import pytest

from breezehunt import retrieval
from breezehunt.retrieval import (
    AnalysisDataError,
    AnalysisDateRangeError,
    fetch_marine_analysis,
    parse_date_range,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def forecast_payload():
    return {
        "hourly": {
            "time": [
                "2026-12-20T07:00",
                "2026-12-20T08:00",
                "2026-12-21T00:00",
            ],
            "swell_wave_height": [5, None, 6],
            "swell_wave_period": [12, 13],
            "swell_wave_peak_period": [14, None, 16],
            "swell_wave_direction": [300, 310, 320],
        },
    }


def test_parse_date_range_validates_format_and_order():
    assert parse_date_range("2026-12-20", "2026-12-21") == (
        date(2026, 12, 20),
        date(2026, 12, 21),
    )
    with pytest.raises(AnalysisDateRangeError):
        parse_date_range("2026-2-20", "2026-12-21")
    with pytest.raises(AnalysisDateRangeError):
        parse_date_range("2026-12-22", "2026-12-21")
    with pytest.raises(AnalysisDateRangeError):
        parse_date_range("2026-02-30", "2026-03-01")
    with pytest.raises(AnalysisDateRangeError, match="cannot exceed"):
        parse_date_range("2026-12-20", "2026-12-27")


def test_fetch_marine_analysis_requests_configured_forecast_and_preserves_nulls(
    monkeypatch,
):
    calls = []

    def fake_get(url, params, timeout):
        calls.append((url, params, timeout))
        return FakeResponse(forecast_payload())

    monkeypatch.setattr(retrieval.requests, "get", fake_get)

    result = fetch_marine_analysis("2026-12-20", "2026-12-20")

    url, params, timeout = calls[0]
    assert url == retrieval.MARINE_API_URL
    assert params["latitude"] == retrieval.LATITUDE
    assert params["longitude"] == retrieval.LONGITUDE
    assert params["timezone"] == "Europe/Lisbon"
    assert params["forecast_days"] == retrieval.FORECAST_DAYS
    assert params["hourly"].split(",") == list(
        retrieval.MARINE_ANALYSIS_FIELDS
    )
    assert timeout == 30
    assert result["available_window"] == {
        "start": "2026-12-20",
        "end": "2026-12-21",
    }
    assert result["records"] == [
        {
            "time": "2026-12-20T07:00",
            "swell_wave_height": 5,
            "swell_wave_period": 12,
            "swell_wave_peak_period": 14,
            "swell_wave_direction": 300,
        },
        {
            "time": "2026-12-20T08:00",
            "swell_wave_height": None,
            "swell_wave_period": 13,
            "swell_wave_peak_period": None,
            "swell_wave_direction": 310,
        },
    ]


def test_fetch_marine_analysis_rejects_dates_outside_returned_window(
    monkeypatch,
):
    monkeypatch.setattr(
        retrieval.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(forecast_payload()),
    )

    with pytest.raises(AnalysisDateRangeError, match="forecast window"):
        fetch_marine_analysis("2026-12-19", "2026-12-20")


@pytest.mark.parametrize(
    "bad_value",
    ["12", True, float("nan"), {"value": 12}],
)
def test_fetch_marine_analysis_rejects_invalid_measurement_values(
    monkeypatch,
    bad_value,
):
    payload = forecast_payload()
    payload["hourly"]["swell_wave_period"][0] = bad_value
    monkeypatch.setattr(
        retrieval.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(payload),
    )

    with pytest.raises(AnalysisDataError):
        fetch_marine_analysis("2026-12-20", "2026-12-20")


def test_fetch_marine_analysis_rejects_malformed_timestamps(monkeypatch):
    payload = forecast_payload()
    payload["hourly"]["time"][0] = "2026-02-30T07:00"
    monkeypatch.setattr(
        retrieval.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(payload),
    )

    with pytest.raises(AnalysisDataError):
        fetch_marine_analysis("2026-12-20", "2026-12-20")
