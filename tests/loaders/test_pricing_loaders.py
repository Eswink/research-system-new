"""PricingTable loader + pricing digest 测试(M15 WP2)。"""

from __future__ import annotations

import pytest

from adapters.contracts.pricing_loaders import load_pricing_table
from packages.application.cost.pricing import (
    PriceDimension,
    PriceEntry,
    PricingTable,
    pricing_table_from_dict,
    unpriced_table,
)


def test_the_shipped_pricing_yaml_prices_the_current_tier() -> None:
    """GOAL-120 EC-05：出厂价目不再是 `unpriced_v1` 空表 —— 当前 tier 可计价。

    零价是**登记过的事实**（free 两族），未定价仍会投影成 `MONETARY_UNAVAILABLE`。
    """
    table = load_pricing_table("examples/config/pricing.yaml")
    assert table.version == "tier-20261201-v1"
    assert table.currency == "USD"
    assert table.effective_from == "2026-12-01"
    assert len(table.prices) == 18, len(table.prices)
    assert all(entry.dimension is PriceDimension.MODEL for entry in table.prices)
    # 四个底层模型的价（按 ModelDefinition.id 登记；金额与日期逐字来自 GOAL 授权）。
    expected = {
        "agnes_flash": (15, 60),
        "research_alpha": (15, 60),
        "coding_beta": (15, 60),
        "scientific_editor_model": (15, 60),
        "novelty_author_model": (10, 20),
        "reviewer_independent": (0, 0),
        "novelty_review_model": (0, 0),
        "reviewer_gamma": (0, 0),
        "kimi_k2_6": (0, 0),
    }
    for model_id, (input_minor, output_minor) in expected.items():
        input_price = table.price_for(PriceDimension.MODEL, model_id, "input-tokens")
        output_price = table.price_for(PriceDimension.MODEL, model_id, "output-tokens")
        assert input_price is not None and output_price is not None, model_id
        assert (input_price.unit_price_minor, output_price.unit_price_minor) == (
            input_minor,
            output_minor,
        ), model_id
    # 0.15 USD / 1M tokens 用 unit_scale 表达，不是被取整成 0。
    flash = table.price_for(PriceDimension.MODEL, "agnes_flash", "input-tokens")
    assert flash is not None and (flash.unit_price_minor, flash.unit_scale) == (15, 6)


def test_every_model_in_the_catalog_has_a_price_or_is_registered_unpriced() -> None:
    """新模型进目录而不进价目 ⇒ 成本读面会静默变 UNKNOWN；这里要求显式分类。

    **GOAL-20261217-128 EC-02 登记**：`commandcode_*` 五个模型只挂在本地代理目录面
    （不绑 agent / profile / fallback），价表冻结在 `tier-20261201-v1`（18 行）不动
    ⇒ 按本判据的显式分类登记为 `unpriced_by_design`；若将来被绑定，未定价仍投影
    `MONETARY_UNAVAILABLE`（不报 0）。
    """
    from adapters.contracts import load_models

    unpriced_by_design: set[str] = {
        "commandcode_flint_v1_1",
        "commandcode_beam_contributor",
        "commandcode_glyph_cluster",
        "commandcode_crux_alpha",
        "commandcode_subq_savant_1_4",
    }
    table = load_pricing_table("examples/config/pricing.yaml")
    missing = sorted(
        model_id
        for model_id in load_models("examples/config/models.yaml")
        if model_id not in unpriced_by_design
        and table.price_for(PriceDimension.MODEL, model_id, "input-tokens") is None
    )
    assert missing == [], (
        "这些 ModelDefinition.id 没有价目（填入 pricing.yaml 或登记为 unpriced_by_design）",
        missing,
    )


def test_unpriced_table_every_dimension_has_no_price() -> None:
    table = unpriced_table()
    for dimension in PriceDimension:
        assert table.price_for(dimension, "anything") is None


def test_pricing_digest_is_deterministic_and_content_sensitive() -> None:
    empty = unpriced_table()
    assert empty.pricing_digest() == unpriced_table().pricing_digest()
    priced = pricing_table_from_dict({
        "version": "v2",
        "currency": "USD",
        "effective_from": "2026-08-29",
        "prices": [
            {
                "dimension": "model",
                "resource_key": "relay-model",
                "unit": "tokens",
                "unit_price_minor": 3,
            }
        ],
    })
    assert priced.pricing_digest() != empty.pricing_digest()
    again = pricing_table_from_dict({
        "version": "v2",
        "currency": "USD",
        "effective_from": "2026-08-29",
        "prices": [
            {
                "dimension": "model",
                "resource_key": "relay-model",
                "unit": "tokens",
                "unit_price_minor": 3,
            }
        ],
    })
    assert priced.pricing_digest() == again.pricing_digest()
    assert priced.price_for(PriceDimension.MODEL, "relay-model") is not None


def test_pricing_supports_distinct_units_for_the_same_model() -> None:
    table = PricingTable(
        version="v3",
        currency="USD",
        effective_from="2026-08-30",
        prices=(
            PriceEntry(PriceDimension.MODEL, "relay-model", "tokens", 3),
            PriceEntry(PriceDimension.MODEL, "relay-model", "calls", 11),
        ),
    )
    tokens_price = table.price_for(PriceDimension.MODEL, "relay-model", "tokens")
    calls_price = table.price_for(PriceDimension.MODEL, "relay-model", "calls")
    assert tokens_price is not None and tokens_price.unit_price_minor == 3
    assert calls_price is not None and calls_price.unit_price_minor == 11
    assert table.price_for(PriceDimension.MODEL, "relay-model") is None


def test_duplicate_price_entries_rejected() -> None:
    with pytest.raises(ValueError, match="duplicate price entry"):
        PricingTable(
            version="v2",
            currency="USD",
            effective_from="2026-08-29",
            prices=(
                _entry("model", "m", 3),
                _entry("model", "m", 5),
            ),
        )


def test_invalid_currency_rejected() -> None:
    with pytest.raises(ValueError, match="currency"):
        PricingTable(version="v2", currency="usd", effective_from="2026-08-29")


def _entry(dimension: str, key: str, minor: int) -> PriceEntry:
    return PriceEntry(
        dimension=PriceDimension(dimension), resource_key=key, unit="tokens", unit_price_minor=minor
    )
