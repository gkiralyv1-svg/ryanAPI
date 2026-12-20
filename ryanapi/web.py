import os
from datetime import date
from decimal import Decimal
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for
from requests.exceptions import HTTPError, RequestException, Timeout
from .cli import get_airports, get_destinations_for_origin, get_ryanair_fares
from .config import HOME_CITY
from .translations import TRANSLATIONS
from breezehunt.analysis import AnalysisCalculationError, analyze_periods
from breezehunt.forecast import (
    LATITUDE,
    LONGITUDE,
    TIMEZONE,
    ForecastDataError,
    build_daily_summary,
    get_api_forecasts,
    get_forecasts,
)
from breezehunt.retrieval import (
    AnalysisDataError,
    AnalysisDateRangeError,
    fetch_marine_analysis,
    parse_date_range,
)





app = Flask(
    __name__,
    template_folder="../templates",
    static_folder="../static",
)
app.config["SECRET_KEY"] = os.environ.get(
    "FLASK_SECRET_KEY",
    "ryanapi-development-secret-key",
)


def get_month_options(selected_month=""):
    today = date.today()
    options = []

    for offset in range(24):
        month_index = today.year * 12 + today.month - 1 + offset
        year, zero_based_month = divmod(month_index, 12)
        month_number = zero_based_month + 1
        options.append({
            "value": f"{year:04d}-{month_number:02d}",
            "year": year,
            "month": month_number,
        })

    option_values = {option["value"] for option in options}
    if selected_month and selected_month not in option_values:
        parts = selected_month.split("-")
        if (
            len(parts) == 2
            and all(part.isascii() and part.isdecimal() for part in parts)
            and 1 <= int(parts[1]) <= 12
        ):
            options.append({
                "value": selected_month,
                "year": int(parts[0]),
                "month": int(parts[1]),
            })

    return options


def current_language():
    language = session.get("language", "hu")
    return language if language in TRANSLATIONS else "hu"


@app.context_processor
def inject_translations():
    language = current_language()
    return {"language": language, "t": TRANSLATIONS[language]}


@app.route("/language/<language>")
def set_language(language):
    if language not in TRANSLATIONS:
        abort(404)

    session["language"] = language
    next_path = request.args.get("next")
    if next_path in {
        url_for("projects"),
        url_for("breezehunt"),
        url_for("index"),
    }:
        return redirect(next_path)

    referrer = request.referrer
    if referrer:
        parsed_referrer = urlparse(referrer)
        if (
            parsed_referrer.netloc == request.host
            and parsed_referrer.path != url_for("search")
        ):
            return redirect(referrer)

    return redirect(url_for("index"))


@app.route("/destinations/<origin>")
def destinations(origin):
    try:
        return jsonify(get_destinations_for_origin(origin))
    except ValueError:
        return jsonify({"error": "Unknown origin city"}), 404
    except RequestException:
        return jsonify({"error": "Route lookup unavailable"}), 502


def _breezehunt_api_error(status, code, message, retry_after=None):
    response = jsonify({
        "error": {
            "code": code,
            "message": message,
        },
    })
    response.status_code = status
    response.headers["Cache-Control"] = "no-store"
    if retry_after is not None:
        response.headers["Retry-After"] = retry_after
    return response


def _reliable_retry_after(response):
    if response is None:
        return None

    value = response.headers.get("Retry-After", "").strip()
    if value.isascii() and value.isdecimal():
        return value

    if value:
        try:
            parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
        return value

    return None


@app.route("/api/breezehunt/forecast")
def breezehunt_forecast_api():
    try:
        forecasts = sorted(
            get_api_forecasts(),
            key=lambda forecast: forecast["time"],
        )
        daily_summary = sorted(
            build_daily_summary(forecasts),
            key=lambda day: day["date"],
        )

        response = jsonify({
            "location": {
                "name": "Nazaré",
                "latitude": LATITUDE,
                "longitude": LONGITUDE,
            },
            "timezone": TIMEZONE,
            "units": {
                "swell_height": "m",
                "swell_period": "s",
                "swell_direction": "degrees",
                "wind_speed": "km/h",
                "wind_direction": "degrees",
            },
            "hourly": forecasts,
            "daily": daily_summary,
        })
        response.headers["Cache-Control"] = "no-store"
        return response
    except Timeout:
        return _breezehunt_api_error(
            504,
            "upstream_timeout",
            "The forecast provider did not respond in time.",
        )
    except HTTPError as exc:
        response = exc.response
        status = response.status_code if response is not None else None
        if status == 429:
            return _breezehunt_api_error(
                503,
                "upstream_rate_limited",
                "The forecast provider is temporarily rate-limited.",
                _reliable_retry_after(response),
            )
        return _breezehunt_api_error(
            502,
            "upstream_error",
            "The forecast provider returned an unsuccessful response.",
        )
    except (ForecastDataError, RequestException):
        return _breezehunt_api_error(
            502,
            "upstream_error",
            "The forecast provider returned an invalid response.",
        )
    except Exception:
        app.logger.exception("Breezehunt API forecast processing failed")
        return _breezehunt_api_error(
            500,
            "internal_server_error",
            "An unexpected server error occurred.",
        )


@app.route("/breezehunt")
def breezehunt():
    try:
        forecasts = get_forecasts()
        daily_summary = build_daily_summary(forecasts)
        error = None
    except RequestException as exc:
        app.logger.exception("Breezehunt forecast request failed")
        forecasts = []
        daily_summary = []
        error = "Unable to retrieve the latest forecast."

    return render_template(
        "breezehunt.html",
        forecasts=forecasts,
        daily_summary=daily_summary,
        error=error,
    )


@app.route("/breezehunt/analysis")
def breezehunt_period_analysis():
    return render_template("period_analysis.html")


@app.route("/api/breezehunt/analysis")
def breezehunt_period_analysis_api():
    try:
        start_date, end_date = parse_date_range(
            request.args.get("start_date"),
            request.args.get("end_date"),
        )
        start_text = start_date.isoformat()
        end_text = end_date.isoformat()
        retrieved = fetch_marine_analysis(start_text, end_text)
        analysis = analyze_periods(
            retrieved["records"],
            start_text,
            end_text,
        )

        response = jsonify({
            "location": {
                "name": "Nazaré",
                "latitude": LATITUDE,
                "longitude": LONGITUDE,
            },
            "timezone": TIMEZONE,
            "source": {
                "type": "forecast",
                "label": (
                    "Forecast data, not verified historical observations."
                ),
            },
            "requested_range": {
                "start": start_text,
                "end": end_text,
            },
            "available_forecast_window": retrieved["available_window"],
            "units": {
                "swell_wave_height": "m",
                "swell_wave_period": "s",
                "swell_wave_peak_period": "s",
                "swell_wave_direction": "degrees",
                "period_difference": "s",
            },
            **analysis,
        })
        response.headers["Cache-Control"] = "no-store"
        return response
    except AnalysisDateRangeError as exc:
        return _breezehunt_api_error(
            400,
            "invalid_date_range",
            str(exc),
        )
    except Timeout:
        return _breezehunt_api_error(
            504,
            "upstream_timeout",
            "The forecast provider did not respond in time.",
        )
    except HTTPError as exc:
        upstream_response = exc.response
        if (
            upstream_response is not None
            and upstream_response.status_code == 429
        ):
            return _breezehunt_api_error(
                503,
                "upstream_rate_limited",
                "The forecast provider is temporarily rate-limited.",
                _reliable_retry_after(upstream_response),
            )
        return _breezehunt_api_error(
            502,
            "upstream_error",
            "The forecast provider returned an unsuccessful response.",
        )
    except (AnalysisCalculationError, AnalysisDataError, RequestException):
        return _breezehunt_api_error(
            502,
            "upstream_error",
            "The forecast provider returned invalid analysis data.",
        )
    except Exception:
        app.logger.exception("Breezehunt period analysis failed")
        return _breezehunt_api_error(
            500,
            "internal_server_error",
            "An unexpected server error occurred.",
        )


@app.route("/")
def projects():
    return render_template("landing.html")


@app.route("/ryanair")
def index():
    airports = get_airports()
    cities = sorted(airports.keys())

    return render_template(
        "index.html",
        cities=cities,
        home_city=HOME_CITY,
        selected_month=date.today().strftime("%Y-%m"),
        month_options=get_month_options(date.today().strftime("%Y-%m")),
        selected_currency="EUR",
        selected_max_price="",
    )


@app.route("/search", methods=["POST"])
def search():
    origin = request.form["origin"]
    destination = request.form["destination"]
    month = request.form.get("month", "").strip()
    currency = request.form.get("currency", "EUR").strip().upper()
    max_price_text = request.form.get("max_price", "").strip()

    airports = get_airports()

    error = None
    fare_directions = []
    max_price = None
    t = TRANSLATIONS[current_language()]
    if currency not in {"EUR", "HUF"}:
        error = t["error_currency"]
    elif max_price_text and not (max_price_text.isascii() and max_price_text.isdecimal()):
        error = t["error_max_price"]
    elif not month:
        error = t["error_month"]
    else:
        if max_price_text:
            max_price = int(max_price_text)

        for direction_origin, direction_destination in (
            (origin, destination),
            (destination, origin),
        ):
            try:
                data = get_ryanair_fares(
                    origin=airports[direction_origin][0],
                    destination=airports[direction_destination][0],
                    month=month + "-01",
                    currency=currency,
                )
                fares = data.get("outbound", {}).get("fares", [])
                if max_price is not None:
                    fares = [
                        fare
                        for fare in fares
                        if fare.get("unavailable")
                        or Decimal(str(fare["price"]["value"])) <= max_price
                    ]
                if fares:
                    fare_directions.append({
                        "origin": direction_origin,
                        "destination": direction_destination,
                        "fares": fares,
                    })
            except HTTPError as exc:
                response = exc.response
                status = response.status_code if response is not None else "unknown"
                details = response.text.strip()[:300] if response is not None else str(exc)
                error = t["error_api"].format(status=status, details=details)

    return render_template(
        "index.html",
        cities=sorted(airports.keys()),
        fare_directions=fare_directions,
        selected_origin=origin,
        selected_destination=destination,
        selected_month=month,
        month_options=get_month_options(month),
        home_city=HOME_CITY,
        selected_currency=currency,
        selected_max_price=max_price_text,
        error=error,
    )

    

if __name__ == "__main__":
    app.run(debug=True)