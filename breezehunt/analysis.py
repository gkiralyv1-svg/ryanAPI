import math
from datetime import date, datetime, timedelta

ANALYSIS_FIELDS = (
    "swell_wave_height",
    "swell_wave_period",
    "swell_wave_peak_period",
    "swell_wave_direction",
)
THRESHOLDS = (12, 14, 16)
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M"


class AnalysisCalculationError(ValueError):
    """Raised when analysis input does not match the marine record contract."""


def _validated_records(records):
    if not isinstance(records, list):
        raise AnalysisCalculationError("Analysis records must be a list.")

    validated = []
    for record in records:
        if not isinstance(record, dict):
            raise AnalysisCalculationError("Each analysis record must be an object.")
        timestamp = record.get("time")
        if not isinstance(timestamp, str):
            raise AnalysisCalculationError("Each record must have a timestamp.")
        try:
            parsed = datetime.strptime(timestamp, TIMESTAMP_FORMAT)
        except ValueError as exc:
            raise AnalysisCalculationError(
                "Each record must have a valid hourly timestamp."
            ) from exc
        if parsed.strftime(TIMESTAMP_FORMAT) != timestamp:
            raise AnalysisCalculationError(
                "Each record must have a valid hourly timestamp."
            )

        normalized = {"time": timestamp}
        for field in ANALYSIS_FIELDS:
            value = record.get(field)
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or (isinstance(value, float) and not math.isfinite(value))
            ):
                raise AnalysisCalculationError(
                    f"{field} must be a finite number or null."
                )
            normalized[field] = value
        validated.append(normalized)
    return validated


def _statistics(values, include_thresholds=False):
    valid_values = [value for value in values if value is not None]
    stats = {
        "valid_count": len(valid_values),
        "min": min(valid_values) if valid_values else None,
        "max": max(valid_values) if valid_values else None,
        "mean": (
            sum(valid_values) / len(valid_values)
            if valid_values else None
        ),
    }
    if include_thresholds:
        stats["thresholds"] = {
            str(threshold): {
                "count": sum(value >= threshold for value in valid_values),
                "percentage": (
                    100
                    * sum(value >= threshold for value in valid_values)
                    / len(valid_values)
                    if valid_values
                    else None
                ),
            }
            for threshold in THRESHOLDS
        }
    return stats


def _summarize_records(records):
    regular_periods = [row["swell_wave_period"] for row in records]
    peak_periods = [row["swell_wave_peak_period"] for row in records]
    differences = [
        row["swell_wave_peak_period"] - row["swell_wave_period"]
        for row in records
        if (
            row["swell_wave_peak_period"] is not None
            and row["swell_wave_period"] is not None
        )
    ]
    return {
        "record_count": len(records),
        "swell_wave_height": _statistics(
            [row["swell_wave_height"] for row in records]
        ),
        "swell_wave_period": _statistics(
            regular_periods,
            include_thresholds=True,
        ),
        "swell_wave_peak_period": _statistics(
            peak_periods,
            include_thresholds=True,
        ),
        "paired_difference": _statistics(differences),
    }


def analyze_periods(records, start_date, end_date):
    """Compute period metrics, paired differences, and per-day summaries."""
    rows = _validated_records(records)
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except (TypeError, ValueError) as exc:
        raise AnalysisCalculationError(
            "Analysis dates must use YYYY-MM-DD format."
        ) from exc
    if start.isoformat() != start_date or end.isoformat() != end_date or end < start:
        raise AnalysisCalculationError("Analysis date range is invalid.")

    rows.sort(key=lambda row: row["time"])
    for row in rows:
        row_date = date.fromisoformat(row["time"][:10])
        if not start <= row_date <= end:
            raise AnalysisCalculationError(
                "Analysis records must fall within the requested date range."
            )
        row["period_difference"] = (
            row["swell_wave_peak_period"] - row["swell_wave_period"]
            if (
                row["swell_wave_peak_period"] is not None
                and row["swell_wave_period"] is not None
            )
            else None
        )

    daily = []
    current_day = start
    while current_day <= end:
        day = current_day.isoformat()
        day_records = [row for row in rows if row["time"][:10] == day]
        daily.append({"date": day, **_summarize_records(day_records)})
        current_day += timedelta(days=1)

    return {
        "hourly": rows,
        "summary": _summarize_records(rows),
        "daily": daily,
    }
