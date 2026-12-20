from ryanapi import cli, web
from ryanapi.translations import TRANSLATIONS


def test_get_airports_groups_records_by_lowercase_city_code(monkeypatch):
    records = [
        {"cityCode": "BUD", "iataCode": "BUD"},
        {"cityCode": "BUD", "iataCode": "FRA"},
        {"cityCode": "OPO", "iataCode": "OPO"},
        {"cityCode": "", "iataCode": "XXX"},
        {"cityCode": "MAD", "iataCode": ""},
        {"iataCode": "YYY"},
    ]
    calls = []

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return records

    def fake_get(url, timeout):
        calls.append((url, timeout))
        return FakeResponse()

    monkeypatch.setattr(cli.requests, "get", fake_get)

    airports = cli.get_airports()

    assert airports == {
        "bud": ["BUD", "FRA"],
        "opo": ["OPO"],
    }
    assert calls == [
        (
            "https://www.ryanair.com/api/views/locate/3/airports/en/active",
            30,
        ),
    ]


def test_search_filters_fares_by_max_price_and_hides_unavailable(
    monkeypatch,
):
    airports = {
        "budapest": ["BUD"],
        "barcelona": ["BCN"],
    }
    calls = []
    fares = [
        {
            "unavailable": True,
            "day": "2026-10-03",
            "price": {"value": 15, "currencyCode": "EUR"},
        },
        {
            "day": "2026-10-04",
            "departureDate": "2026-10-04T08:00:00",
            "arrivalDate": "2026-10-04T11:00:00",
            "price": {"value": 19.99, "currencyCode": "EUR"},
        },
        {
            "day": "2026-10-05",
            "departureDate": "2026-10-05T08:00:00",
            "arrivalDate": "2026-10-05T11:00:00",
            "price": {"value": 40.0, "currencyCode": "EUR"},
        },
    ]

    def fake_get_ryanair_fares(origin, destination, month, currency):
        calls.append((origin, destination, month, currency))
        return {"outbound": {"fares": fares}}

    monkeypatch.setattr(web, "get_airports", lambda: airports)
    monkeypatch.setattr(web, "get_ryanair_fares", fake_get_ryanair_fares)

    response = web.app.test_client().post(
        "/search",
        data={
            "origin": "budapest",
            "destination": "barcelona",
            "month": "2026-10",
            "currency": "EUR",
            "max_price": "30",
        },
    )

    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "2026-10-04" in page
    assert "19.99" in page
    assert "2026-10-03" not in page
    assert "2026-10-05" not in page
    assert calls == [
        ("BUD", "BCN", "2026-10-01", "EUR"),
        ("BCN", "BUD", "2026-10-01", "EUR"),
    ]


def test_search_accepts_only_eur_and_huf_currency(monkeypatch):
    airports = {
        "budapest": ["BUD"],
        "barcelona": ["BCN"],
    }
    calls = []

    def fake_get_ryanair_fares(origin, destination, month, currency):
        calls.append((origin, destination, month, currency))
        return {"outbound": {"fares": []}}

    monkeypatch.setattr(web, "get_airports", lambda: airports)
    monkeypatch.setattr(web, "get_ryanair_fares", fake_get_ryanair_fares)

    client = web.app.test_client()
    for currency in ("EUR", "HUF"):
        response = client.post(
            "/search",
            data={
                "origin": "budapest",
                "destination": "barcelona",
                "month": "2026-10",
                "currency": currency,
            },
        )
        assert response.status_code == 200
        assert TRANSLATIONS["hu"]["error_currency"] not in (
            response.get_data(as_text=True)
        )

    assert calls == [
        ("BUD", "BCN", "2026-10-01", "EUR"),
        ("BCN", "BUD", "2026-10-01", "EUR"),
        ("BUD", "BCN", "2026-10-01", "HUF"),
        ("BCN", "BUD", "2026-10-01", "HUF"),
    ]

    response = client.post(
        "/search",
        data={
            "origin": "budapest",
            "destination": "barcelona",
            "month": "2026-10",
            "currency": "USD",
        },
    )

    assert response.status_code == 200
    assert TRANSLATIONS["hu"]["error_currency"] in response.get_data(
        as_text=True,
    )
    assert len(calls) == 4


def test_translation_keys_exist():
    required = {
        "subtitle",
        "origin",
        "destination",
        "month",
        "currency",
        "max_price",
        "search",
        "new_search",
        "results",
        "set_home_city",
        "swap_cities",
    }
    assert required.issubset(TRANSLATIONS["hu"])
    assert required.issubset(TRANSLATIONS["en"])


def test_get_destinations_for_origin_uses_nested_arrival_airport_code(
    monkeypatch,
):
    airports = {
        "bud": ["BUD", "BUD2"],
        "opo": ["OPO"],
        "mxp": ["MXP"],
    }
    requested_urls = []

    class FakeResponse:
        def __init__(self, routes):
            self.routes = routes

        def raise_for_status(self):
            pass

        def json(self):
            return self.routes

    def fake_get(url, timeout):
        requested_urls.append((url, timeout))
        if url.endswith("/airport/BUD"):
            return FakeResponse([
                {"arrivalAirport": {"code": "OPO"}},
                {"arrivalAirport": {"code": "MXP"}},
            ])
        return FakeResponse([
            {"arrivalAirport": {"code": "OPO"}},
        ])

    monkeypatch.setattr(cli, "get_airports", lambda: airports)
    monkeypatch.setattr(cli.requests, "get", fake_get)

    destinations = cli.get_destinations_for_origin("BUD")

    assert destinations == ["mxp", "opo"]
    assert requested_urls == [
        (
            "https://www.ryanair.com/api/views/locate/"
            "searchWidget/routes/en/airport/BUD",
            30,
        ),
        (
            "https://www.ryanair.com/api/views/locate/"
            "searchWidget/routes/en/airport/BUD2",
            30,
        ),
    ]
