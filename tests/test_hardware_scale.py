"""Tests for digital weighing scale protocols (RS232/USB), stable detection, tare/net, and manual fallback."""

from __future__ import annotations

from decimal import Decimal
import pytest
from rest_framework.test import APIClient

from apps.catalog.models import UnitOfMeasure
from apps.catalog.services import ensure_default_units
from apps.hardware.scale import ScaleReadError, evaluate_frames_with_tare, parse_scale_frame


def test_scale_frame_parsing_units_overload_and_tare_stability():
    # Stable kg frame
    f1 = parse_scale_frame("ST,GS,+001.250kg", protocol="toledo_8217", target_unit="kg")
    assert f1["stable"] is True
    assert f1["weight"] == Decimal("1.2500")

    # Gram frame normalized to kg
    f2 = parse_scale_frame("ST,NT,+500 g", protocol="essae_ds", target_unit="kg")
    assert f2["weight"] == Decimal("0.5000")

    # Overload & negative weight rejection
    with pytest.raises(ScaleReadError):
        parse_scale_frame("OL,GS,+999.999kg")
    with pytest.raises(ScaleReadError):
        parse_scale_frame("ST,GS,-000.100kg")

    # Consecutive reading stability & Tare subtraction
    res = evaluate_frames_with_tare(
        ["US,GS,+001.520kg", "ST,GS,+001.520kg", "ST,GS,+001.520kg"],
        tare_weight="0.0200",
        stable_required=2,
    )
    assert res["connected"] is True
    assert res["stable"] is True
    assert Decimal(res["gross_weight"]) == Decimal("1.5200")
    assert Decimal(res["net_weight"]) == Decimal("1.5000")


@pytest.mark.django_db
def test_scale_hardware_api_fallback_and_plu_sync(isolated_data_dir):
    client = APIClient()
    client.post("/api/core/setup/", {
        "username": "admin",
        "password": "Password123!",
        "business_name": "Scale Mart",
        "business_mode": "grocery",
    }, format="json")
    ensure_default_units()
    kg = UnitOfMeasure.objects.get(code="kg")

    client.post("/api/catalog/products/", {
        "name": "Tomatoes",
        "sku": "TOM-1",
        "plu_code": "00012",
        "product_type": "weighted",
        "base_unit": str(kg.id),
        "retail_price": "38.00",
        "stock_qty": "40.0000",
    }, format="json")

    # Disconnected non-existent COM port falls back gracefully without crashing
    client.patch("/api/hardware/scale/", {"connection_mode": "serial_rs232", "port_name": "/dev/nonexistent_scale_99"}, format="json")
    rd = client.post("/api/hardware/scale/read/", {"tare_weight": "0.050"}, format="json")
    assert rd.status_code == 200
    assert rd.json()["connected"] is False
    assert rd.json()["manual_fallback"] is True

    # Simulated / live hardware frame read works cleanly with tare
    sim = client.post("/api/hardware/scale/read/", {
        "tare_weight": "0.050",
        "simulated_frames": ["US,GS,+002.050kg", "ST,GS,+002.050kg", "ST,GS,+002.050kg"],
    }, format="json")
    assert sim.status_code == 200
    assert sim.json()["connected"] is True
    assert Decimal(sim.json()["net_weight"]) == Decimal("2.0000")

    # PLU CSV sync payload includes Tomato PLU
    sync = client.post("/api/hardware/scale/plu-sync/", {}, format="json")
    assert sync.status_code == 200
    assert sync.json()["count"] == 1
    assert "00012" in sync.json()["csv_payload"]
