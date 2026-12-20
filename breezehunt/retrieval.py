import math
import re
from datetime import date, datetime

import requests

from breezehunt.forecast import (
    FORECAST_DAYS,
    LATITUDE,
    LONGITUDE,
    MARINE_API_URL,
    TIMEZONE,
)

MARINE_ANALYSIS_FIELDS = (
    "swell_wave_height",
    "swell_wave_period",
    "swell_wave_peak_period",
    "swell_wave_direction",
)
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
TIMESTAMP_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}\Z")


class AnalysisDateRangeError(ValueError):
    """Raised when an analysis range is malformed or unavailable."""


class AnalysisDataError(ValueError):
    """Raised when the marine forecast response is malformed."""


def parse_date_range(start_date, end_date):
    dates = []
    for value in (start_date, end_date):
        if not isinstance(value, str) or not DATE_PATTERN.fullmatch(value):
            raise AnalysisDateRangeError("Dates must use YYYY-MM-DD format.")
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise AnalysisDateRangeError(
                "The requested date range contains an invalid date."
            ) from exc
        if parsed.isoformat() != value:
            raise AnalysisDateRangeError(
                "Dates must use YYYY-MM-DD format."
            )
        dates.append(parsed)

    start, end = dates
    if end < start:
        raise AnalysisDateRangeError(
            "The end date must be on or after the start date."
        )
    if (end - start).days >= FORECAST_DAYS:
        raise AnalysisDateRangeError(
            f"The selected range cannot exceed {FORECAST_DAYS} calendar days."
        )
    return start, end


def _validate_hourly_payload(payload):
    if not isinstance(payload, dict):
        raise AnalysisDataError("Marine response must be an object.")

    hourly = payload.get("hourly")
    if not isinstance(hourly, dict):
        raise AnalysisDataError("Marine hourly data must be an object.")

    timestamps = hourly.get("time")
    if not isinstance(timestamps, list):
        raise AnalysisDataError("Marine timestamps must be a list.")

    parsed_timestamps = []
    seen_timestamps = set()
    for timestamp in timestamps:
        if (
            not isinstance(timestamp, str)
            or not TIMESTAMP_PATTERN.fullmatch(timestamp)
        ):
            raise AnalysisDataError("Marine data contains an invalid timestamp.")
        try:
            parsed = datetime.strptime(timestamp, "%Y-%m-%dT%H:%M")
        except ValueError as exc:
            raise AnalysisDataError(
                "Marine data contains an invalid timestamp."
            ) from exc
        if parsed.strftime("%Y-%m-%dT%H:%M") != timestamp:
            raise AnalysisDataError("Marine data contains an invalid timestamp.")
        if timestamp in seen_timestamps:
            raise AnalysisDataError("Marine data contains duplicate timestamps.")
        seen_timestamps.add(timestamp)
        parsed_timestamps.append(parsed)

    for field in MARINE_ANALYSIS_FIELDS:
        values = hourly.get(field)
        if values is not None and not isinstance(values, list):
            raise AnalysisDataError(
                f"Marine measurement {field} must be a list or null."
            )
        if values is None:
            continue
        for value in values:
            if value is None:
                continue
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or (isinstance(value, float) and not math.isfinite(value))
            ):
                raise AnalysisDataError(
                    f"Marine measurement {field} must contain numbers or null."
                )

    return hourly, parsed_timestamps


def fetch_marine_analysis(start_date, end_date):
    """Fetch the configured forecast and retain records within the range."""
    start, end = parse_date_range(start_date, end_date)
    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "hourly": ",".join(MARINE_ANALYSIS_FIELDS),
        "forecast_days": FORECAST_DAYS,
        "timezone": TIMEZONE,
        "length_unit": "metric",
    }
    response = requests.get(MARINE_API_URL, params=params, timeout=30)
    response.raise_for_status()

    hourly, parsed_timestamps = _validate_hourly_payload(response.json())
    if not parsed_timestamps:
        raise AnalysisDataError("Marine forecast returned no hourly timestamps.")

    available_start = min(timestamp.date() for timestamp in parsed_timestamps)
    available_end = max(timestamp.date() for timestamp in parsed_timestamps)
    if start < available_start or end > available_end:
        raise AnalysisDateRangeError(
            "Select dates within the forecast window returned by the provider "
            f"({available_start.isoformat()} through {available_end.isoformat()})."
        )

    records = []
    for index, parsed_timestamp in enumerate(parsed_timestamps):
        if not start <= parsed_timestamp.date() <= end:
            continue
        timestamp = parsed_timestamp.strftime("%Y-%m-%dT%H:%M")
        record = {"time": timestamp}
        for field in MARINE_ANALYSIS_FIELDS:
            values = hourly.get(field)
            record[field] = (
                values[index]
                if values is not None and index < len(values)
                else None
            )
        records.append(record)

    return {
        "available_window": {
            "start": available_start.isoformat(),
            "end": available_end.isoformat(),
        },
        "records": records,
    }
