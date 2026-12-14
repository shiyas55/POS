"""Tests for all 10 industry presets, non-destructive mode switching, and localization."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from apps.catalog.models import Product, UnitOfMeasure
from apps.catalog.services import ensure_default_units
from apps.core.i18n import get_translations
from apps.core.presets import BUSINESS_MODES
from apps.core.services import apply_business_mode


@pytest.mark.django_db
def test_all_business_modes_switch_without_deleting_data(isolated_data_dir):
    assert len(BUSINESS_MODES) == 10
    client = APIClient()
    client.post("/api/core/setup/", {
        "username": "admin",
        "password": "Password123!",
        "business_name": "Universal Store",
        "business_mode": "grocery",
    }, format="json")

    ensure_default_units()
    kg = UnitOfMeasure.objects.get(code="kg")
    Product.objects.create(
        name="Basmati Rice",
        sku="RICE-1",
        base_unit=kg,
        product_type="loose",
        retail_price="120.00",
        stock_qty="50.0000",
    )

    for mode_id in BUSINESS_MODES:
        profile = apply_business_mode(mode_id)
        assert profile.business_mode == mode_id
        assert len(profile.enabled_features["menus"]) >= 5
        assert Product.objects.filter(sku="RICE-1").exists()


def test_malayalam_and_english_translations():
    en = get_translations("en")
    ml = get_translations("ml")
    assert en["nav.products"] == "Products"
    assert ml["nav.products"] != en["nav.products"]
    assert "ഉൽപ്പന്ന" in ml["nav.products"]
