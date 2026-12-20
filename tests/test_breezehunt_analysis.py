import pytest

from breezehunt.analysis import AnalysisCalculationError, analyze_periods


def test_analyze_periods_calculates_statistics_thresholds_and_daily_rows():
    records = [
        {
            "time": "2026-12-20T08:00",
            "swell_wave_height": 5,
            "swell_wave_period": 11,
            "swell_wave_peak_period": 13,
            "swell_wave_direction": 300,
        },
        {
            "time": "2026-12-20T09:00",
            "swell_wave_height": None,
            "swell_wave_period": 12,
            "swell_wave_peak_period": None,
            "swell_wave_direction": 310,
        },
        {
            "time": "2026-12-22T10:00",
            "swell_wave_height": 7,
            "swell_wave_period": 16,
            "swell_wave_peak_period": 18,
            "swell_wave_direction": 320,
        },
    ]

    result = analyze_periods(records, "2026-12-20", "2026-12-22")

    assert [row["time"] for row in result["hourly"]] == [
        "2026-12-20T08:00",
        "2026-12-20T09:00",
        "2026-12-22T10:00",
    ]
    assert [row["period_difference"] for row in result["hourly"]] == [
        2,
        None,
        2,
    ]
    regular = result["summary"]["swell_wave_period"]
    assert regular == {
        "valid_count": 3,
        "min": 11,
        "max": 16,
        "mean": 13,
        "thresholds": {
            "12": {"count": 2, "percentage": pytest.approx(200 / 3)},
            "14": {"count": 1, "percentage": pytest.approx(100 / 3)},
            "16": {"count": 1, "percentage": pytest.approx(100 / 3)},
        },
    }
    peak = result["summary"]["swell_wave_peak_period"]
    assert peak["valid_count"] == 2
    assert peak["min"] == 13
    assert peak["max"] == 18
    assert peak["mean"] == 15.5
    assert result["summary"]["paired_difference"]["valid_count"] == 2
    assert result["summary"]["paired_difference"]["mean"] == 2
    assert [day["date"] for day in result["daily"]] == [
        "2026-12-20",
        "2026-12-21",
        "2026-12-22",
    ]
    assert result["daily"][1]["record_count"] == 0
    assert result["daily"][1]["swell_wave_period"]["mean"] is None
    assert (
        result["daily"][1]["swell_wave_period"]["thresholds"]["12"]["percentage"]
        is None
    )


def test_analyze_periods_preserves_nulls_and_returns_empty_statistics():
    result = analyze_periods(
        [
            {
                "time": "2026-12-20T08:00",
                "swell_wave_height": None,
                "swell_wave_period": None,
                "swell_wave_peak_period": None,
                "swell_wave_direction": None,
            },
        ],
        "2026-12-20",
        "2026-12-20",
    )

    assert result["hourly"][0]["swell_wave_period"] is None
    assert result["hourly"][0]["period_difference"] is None
    stats = result["summary"]["swell_wave_period"]
    assert stats["valid_count"] == 0
    assert stats["min"] is None
    assert stats["max"] is None
    assert stats["mean"] is None
    assert stats["thresholds"]["12"] == {"count": 0, "percentage": None}


@pytest.mark.parametrize(
    "field,value",
    [
        ("swell_wave_height", "5"),
        ("swell_wave_period", True),
        ("swell_wave_peak_period", float("nan")),
        ("swell_wave_direction", float("inf")),
    ],
)
def test_analyze_periods_rejects_invalid_measurements(field, value):
    record = {
        "time": "2026-12-20T08:00",
        "swell_wave_height": 5,
        "swell_wave_period": 12,
        "swell_wave_peak_period": 14,
        "swell_wave_direction": 300,
    }
    record[field] = value

    with pytest.raises(AnalysisCalculationError):
        analyze_periods([record], "2026-12-20", "2026-12-20")


@pytest.mark.parametrize(
    "start_date,end_date",
    [
        ("2026-2-01", "2026-02-02"),
        ("2026-02-30", "2026-03-01"),
        ("2026-02-02", "2026-02-01"),
    ],
)
def test_analyze_periods_rejects_invalid_date_ranges(start_date, end_date):
    with pytest.raises(AnalysisCalculationError):
        analyze_periods([], start_date, end_date)


def test_analyze_periods_rejects_records_outside_requested_range():
    record = {
        "time": "2026-12-21T08:00",
        "swell_wave_height": 5,
        "swell_wave_period": 12,
        "swell_wave_peak_period": 14,
        "swell_wave_direction": 300,
    }

    with pytest.raises(AnalysisCalculationError, match="within"):
        analyze_periods([record], "2026-12-20", "2026-12-20")
