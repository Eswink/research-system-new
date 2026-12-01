"""M15 PricingTable:版本化定价快照(纯 Domain-adjacent 应用层类型)。

- 厂商价格永远不进入 Domain、不硬编码进仓库(BUDGET_QUOTA.md);
- `pricing_digest()` 对内容确定性(canonical JSON),价格表任何变更产生新
  digest → 投影历史不可被后续改价改写;
- `unpriced` 构造:零价格条目 → 每个维度 MONETARY_UNAVAILABLE(默认姿态)。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Any

from packages.domain.serialization import canonical_json_bytes


class PriceDimension(StrEnum):
    MODEL = "model"
    TOOL = "tool"
    EXPERIMENT = "experiment"
    EVALUATION = "evaluation"


CALCULATION_METHOD = "unit_price_minor_per_unit"


@dataclass(frozen=True, slots=True)
class PriceEntry:
    """dimension+resource_key → 每 unit 的 minor 单位单价(整数,无浮点)。

    GOAL-20261201-120 EC-05：`unit_scale` 是**十进制缩放指数**——实际单价 =
    `unit_price_minor / 10**unit_scale` 个 minor 单位。整数 minor-per-token 表示不了
    0.15 USD/M（按整 token 计价会取整成 0），而 0.15 USD/M = 15 minor /
    1_000_000 tokens ⇒ `unit_price_minor=15, unit_scale=6`。
    缺省 `0` ⇒ 既有「minor per 一个 unit」语义逐字不变。
    """

    dimension: PriceDimension
    resource_key: str
    unit: str
    unit_price_minor: int
    unit_scale: int = 0

    def __post_init__(self) -> None:
        if not self.resource_key:
            raise ValueError("price resource_key must not be empty")
        if not self.unit:
            raise ValueError("price unit must not be empty")
        if self.unit_price_minor < 0:
            raise ValueError("unit_price_minor must be non-negative")
        if self.unit_scale < 0:
            raise ValueError("unit_scale must be non-negative")


@dataclass(frozen=True, slots=True)
class PricingTable:
    """一次定价快照;digest 参与投影盖章(version + digest 一起)。"""

    version: str
    currency: str
    effective_from: str
    calculation_method: str = CALCULATION_METHOD
    prices: tuple[PriceEntry, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.version:
            raise ValueError("pricing version must not be empty")
        if len(self.currency) != 3 or not self.currency.isupper() or not self.currency.isalpha():
            raise ValueError("pricing currency must be an ISO-4217 alpha-3 code")
        if self.calculation_method != CALCULATION_METHOD:
            raise ValueError(f"unsupported calculation_method: {self.calculation_method}")
        seen: set[tuple[PriceDimension, str, str]] = set()
        for entry in self.prices:
            # 同一 resource 可以分别配置 token / request 等不同计量单位；
            # 复审发现旧的 (dimension, resource_key) 唯一性使模型 token
            # 与 call 两条 ledger entry 结构上必有一条 MONETARY_UNAVAILABLE。
            key = (entry.dimension, entry.resource_key, entry.unit)
            if key in seen:
                raise ValueError(f"duplicate price entry for {key}")
            seen.add(key)

    def pricing_digest(self) -> str:
        """确定性内容摘要(canonical JSON over prices + metadata)。"""
        payload = {
            "version": self.version,
            "currency": self.currency,
            "effective_from": self.effective_from,
            "calculation_method": self.calculation_method,
            "prices": [
                {
                    "dimension": entry.dimension.value,
                    "resource_key": entry.resource_key,
                    "unit": entry.unit,
                    "unit_price_minor": entry.unit_price_minor,
                    "unit_scale": entry.unit_scale,
                }
                for entry in self.prices
            ],
        }
        return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()

    def price_for(
        self,
        dimension: PriceDimension,
        resource_key: str,
        unit: str | None = None,
    ) -> PriceEntry | None:
        """按 dimension/resource/unit 寻找价格。

        `unit=None` 仅为读取端兼容：键无歧义时返回唯一条目；同资源存在
        多单位价格时拒绝猜测（None）。投影必须传入实际 ledger unit。
        """
        matches = [
            entry
            for entry in self.prices
            if entry.dimension is dimension
            and entry.resource_key == resource_key
            and (unit is None or entry.unit == unit)
        ]
        return matches[0] if len(matches) == 1 else None

    def unit_ratio(self, entry: PriceEntry) -> Decimal:
        return Decimal(entry.unit_price_minor)


def unpriced_table() -> PricingTable:
    """出厂默认:零价格条目(unpriced_v1)。"""
    return PricingTable(
        version="unpriced_v1",
        currency="USD",
        effective_from="1970-01-01",
        prices=(),
    )


def pricing_table_from_dict(data: dict[str, Any]) -> PricingTable:
    """schema 校验后的 dict → PricingTable(loader 调用;格式错误抛 ValueError)。"""
    prices = tuple(
        PriceEntry(
            dimension=PriceDimension(item["dimension"]),
            resource_key=item["resource_key"],
            unit=item["unit"],
            unit_price_minor=item["unit_price_minor"],
            unit_scale=int(item.get("unit_scale", 0)),
        )
        for item in data.get("prices", [])
    )
    return PricingTable(
        version=str(data["version"]),
        currency=str(data["currency"]),
        effective_from=str(data["effective_from"]),
        calculation_method=str(data.get("calculation_method", CALCULATION_METHOD)),
        prices=prices,
    )


__all__ = [
    "CALCULATION_METHOD",
    "PriceDimension",
    "PriceEntry",
    "PricingTable",
    "pricing_table_from_dict",
    "unpriced_table",
]
