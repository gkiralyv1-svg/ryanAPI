import pytest

from breezehunt import forecast
from breezehunt.forecast import build_daily_summary, build_forecasts


def test_upstream_requests_use_explicit_units(monkeypatch):
    calls = []

    class FakeResponse:
        status_code = 200
        text = ""

        def raise_for_status(self):
            pass

        def json(self):
            return {}

    def fake_get(url, params, timeout):
        calls.append((url, params, timeout))
        return FakeResponse()

    monkeypatch.setattr(forecast.requests, "get", fake_get)

    forecast.get_marine_forecast()
    forecast.get_weather_forecast()

    marine_call, weather_call = calls
    assert marine_call[1]["length_unit"] == "metric"
    assert weather_call[1]["wind_speed_unit"] == "kmh"
    assert marine_call[1]["timezone"] == forecast.TIMEZONE
    assert weather_call[1]["timezone"] == forecast.TIMEZONE
    assert marine_call[2] == weather_call[2] == 30


def test_build_forecasts():
    marine_data = {
        "hourly": {
            "time": [
                "2026-11-02T10:00",
                "2026-11-02T11:00",
            ],
            "swell_wave_height": [3.5, 6.2],
            "swell_wave_period": [13, 15],
            "swell_wave_direction": [290, 300],
        }
    }

    weather_data = {
        "hourly": {
            "time": [
                "2026-11-02T10:00",
                "2026-11-02T11:00",
            ],
            "wind_speed_10m": [12, 15],
            "wind_direction_10m": [250, 270],
        }
    }

    forecasts = build_forecasts(marine_data, weather_data)

    assert len(forecasts) == 2

    assert forecasts[0]["swell_height"] == 3.5
    assert forecasts[0]["wind_speed"] == 12
    assert forecasts[0]["level"] == 1

    assert forecasts[1]["swell_height"] == 6.2
    assert forecasts[1]["wind_speed"] == 15
    assert forecasts[1]["level"] == 3


def test_missing_weather_timestamp():
    marine_data = {
        "hourly": {
            "time": [
                "2026-11-02T10:00",
                "2026-11-02T11:00",
            ],
            "swell_wave_height": [3.5, 4.5],
            "swell_wave_period": [13, 14],
            "swell_wave_direction": [290, 300],
        }
    }

    weather_data = {
        "hourly": {
            "time": ["2026-11-02T10:00"],
            "wind_speed_10m": [12],
            "wind_direction_10m": [250],
        }
    }

    forecasts = build_forecasts(marine_data, weather_data)

    assert len(forecasts) == 2

    assert forecasts[0]["wind_speed"] == 12
    assert forecasts[0]["wind_direction"] == 250

    assert forecasts[1]["wind_speed"] is None
    assert forecasts[1]["wind_direction"] is None

    assert forecasts[1]["swell_height"] == 4.5
    assert forecasts[1]["level"] == 2


def test_api_forecasts_preserve_missing_and_short_measurement_arrays(monkeypatch):
    marine_data = {
        "hourly": {
            "time": ["2026-11-02T10:00", "2026-11-02T11:00"],
            "swell_wave_height": None,
            "swell_wave_period": [13],
            "swell_wave_direction": [290],
        },
    }
    weather_data = {
        "hourly": {
            "time": ["2026-11-02T10:00", "2026-11-02T11:00"],
            "wind_speed_10m": [12],
            "wind_direction_10m": None,
        },
    }
    monkeypatch.setattr(
        forecast,
        "get_marine_forecast",
        lambda: marine_data,
    )
    monkeypatch.setattr(
        forecast,
        "get_weather_forecast",
        lambda: weather_data,
    )

    forecasts = forecast.get_api_forecasts()

    assert forecasts[0]["swell_height"] is None
    assert forecasts[0]["wind_speed"] == 12
    assert forecasts[0]["wind_direction"] is None
    assert forecasts[1]["swell_period"] is None
    assert forecasts[1]["wind_speed"] is None


def test_validate_forecast_data_accepts_numeric_and_null_measurements():
    forecast.validate_forecast_data(
        {
            "hourly": {
                "time": ["2026-11-02T10:00", "2026-11-02T11:00"],
                "swell_wave_height": [3, 4.5],
                "swell_wave_period": [None, 13],
                "swell_wave_direction": [290.0, None],
            },
        },
        "marine",
    )
    forecast.validate_forecast_data(
        {
            "hourly": {
                "time": ["2026-11-02T10:00", "2026-11-02T11:00"],
                "wind_speed_10m": [12, None],
                "wind_direction_10m": [None, 250.0],
            },
        },
        "weather",
    )


@pytest.mark.parametrize(
    "invalid_value",
    [
        "12",
        True,
        {"value": 12},
    ],
)
@pytest.mark.parametrize(
    "source,field",
    [
        ("marine", "swell_wave_height"),
        ("marine", "swell_wave_period"),
        ("marine", "swell_wave_direction"),
        ("weather", "wind_speed_10m"),
        ("weather", "wind_direction_10m"),
    ],
)
def test_validate_forecast_data_rejects_invalid_measurement_elements(
    source,
    field,
    invalid_value,
):
    with pytest.raises(forecast.ForecastDataError):
        forecast.validate_forecast_data(
            {
                "hourly": {
                    "time": ["2026-11-02T10:00"],
                    field: [invalid_value],
                },
            },
            source,
        )


@pytest.mark.parametrize(
    "data,source",
    [
        ([], "marine"),
        ({"hourly": []}, "marine"),
        ({"hourly": {"time": "2026-11-02T10:00"}}, "marine"),
        ({"hourly": {"time": ["2026-11-02 10:00"]}}, "marine"),
        ({"hourly": {"time": ["2026-02-30T10:00"]}}, "marine"),
        (
            {
                "hourly": {
                    "time": ["2026-11-02T10:00"],
                    "swell_wave_height": 3.5,
                },
            },
            "marine",
        ),
    ],
)
def test_validate_forecast_data_rejects_malformed_structures(data, source):
    with pytest.raises(forecast.ForecastDataError):
        forecast.validate_forecast_data(data, source)


def test_build_daily_summary_keeps_first_input_on_ties():
    forecasts = [
        {
            "time": "2026-11-03T12:00",
            "swell_height": 6,
            "swell_period": 15,
            "level": 3,
        },
        {
            "time": "2026-11-03T10:00",
            "swell_height": 6,
            "swell_period": 15,
            "level": 3,
        },
        {
            "time": "2026-11-02T10:00",
            "swell_height": 6,
            "swell_period": 15,
            "level": 3,
        },
    ]

    daily = build_daily_summary(forecasts)

    assert daily[0]["date"] == "2026-11-03"
    assert daily[0]["peak_time"] == "2026-11-03T12:00"
    assert daily[0]["is_best_day"] is True
    assert daily[1]["is_best_day"] is False