"""GOAL-20261125-117 EC-06：**许可与对外信誉面的结构判据**。

**它补哪一格**：仓库此前公开但**没有 LICENSE、没有 description、没有声称边界**。本判据把
三件事变成机械事实：

1. 根 `LICENSE` **就是** AGPL-3.0 全文（不是 MIT / Apache / 自定义短文本）；
2. `README.md` 顶部有「定位 / 许可 / 边界」一节，且**点名 AGPL §13 的网络服务化后果**
   —— 许可的后果必须写进给人看的地方，不能只放一个文本文件；
3. 该节的边界摘要条数与 `docs/product/PRD.md` §8 的条数**相等**（摘要漂移即红：
   PRD 增删一条边界，README 必须同步，否则两处说的不是同一件事）。

**为什么钉 digest 而不是只钉标题**：AGPL-3.0 的正文自 2007 起未变，官方发布件
（`https://www.gnu.org/licenses/agpl-3.0.txt`，2026-11-25 取得）的 sha256 是
`0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0`。只钉标题会让
「AGPL 标题 + 随便改过的条款」通过；只钉 digest 又会在换行风格不同时假红 —— 因此
**按 `\\n` 归一化后**再比 digest，并保留标题与关键条款的逐字断言作为可读的失败信息。

**反证边界**：本判据只读仓库里的三个文件，**不**判「AGPL 是不是好选择」，也**不**访问网络。
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LICENSE = ROOT / "LICENSE"
README = ROOT / "README.md"
PRD = ROOT / "docs" / "product" / "PRD.md"

#: 官方 agpl-3.0.txt（2026-11-25 取得）的 sha256，按 `\n` 归一化后计算。
AGPL_SHA256 = "0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0"

_TITLE = "GNU AFFERO GENERAL PUBLIC LICENSE"
_VERSION_LINE = "Version 3, 19 November 2007"
#: §13 的标题与它要求的动作（网络交互 ⇒ 提供 Corresponding Source）。
_SECTION_13 = "13. Remote Network Interaction"
_SECTION_13_CLAUSE = "Corresponding Source"

_NUMBERED_ITEM = re.compile(r"^\s{0,3}(\d+)\.\s+\S", re.MULTILINE)


def _normalized(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")


def test_license_is_the_agpl_full_text() -> None:
    """正向：根 LICENSE 逐字就是 AGPL-3.0 全文。"""
    assert LICENSE.is_file(), "根目录没有 LICENSE"
    text = _normalized(LICENSE)
    assert _TITLE in text, "LICENSE 里没有 AGPL 的标题行"
    assert _VERSION_LINE in text, "LICENSE 不是 AGPL 第 3 版（2007-11-19）"
    assert _SECTION_13 in text, "LICENSE 缺少 §13（Remote Network Interaction）"
    assert _SECTION_13_CLAUSE in text, "LICENSE 缺少 §13 要求的 Corresponding Source 条款"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert digest == AGPL_SHA256, (
        "LICENSE 与官方 agpl-3.0.txt 不是同一份文本：",
        f"expected {AGPL_SHA256}, got {digest}",
    )


def test_license_is_not_a_permissive_license() -> None:
    """反证：换成宽松许可（MIT / Apache-2.0 / BSD）必须判红。"""
    text = _normalized(LICENSE)
    permissive_markers = (
        "Permission is hereby granted, free of charge, to any person obtaining a copy",
        "Apache License\n                                 Version 2.0",
        "Redistribution and use in source and binary forms",
    )
    hits = [marker for marker in permissive_markers if marker in text]
    assert hits == [], f"LICENSE 里出现宽松许可的正文：{hits}"


def _readme_section() -> str:
    text = _normalized(README)
    marker = "## 定位 / 许可 / 边界"
    assert marker in text, "README 顶部没有「定位 / 许可 / 边界」一节"
    start = text.index(marker)
    end = text.find("\n## ", start + len(marker))
    return text[start:] if end == -1 else text[start:end]


def test_readme_states_the_agpl_network_consequence() -> None:
    """许可的**后果**必须写在 README 里（不只是一个 LICENSE 文件）。"""
    section = _readme_section()
    assert "AGPL-3.0" in section, "README 该节没有点名 AGPL-3.0"
    assert "§13" in section or "13" in section, "README 该节没有点名 AGPL 的 §13"
    assert "网络服务" in section, "README 该节没有写网络服务化的后果"
    assert "LICENSE" in section, "README 该节没有指向根 LICENSE"


def test_readme_boundary_count_matches_prd_section_8() -> None:
    """边界摘要与 PRD §8 的**条数**相等（摘要漂移即红）。"""
    section = _readme_section()
    boundary_start = section.index("**边界**")
    boundary_end = section.index("另外两条本仓一贯的口径", boundary_start)
    summary = section[boundary_start:boundary_end]
    summary_items = [m.group(1) for m in _NUMBERED_ITEM.finditer(summary)]

    prd = _normalized(PRD)
    heading = "## 8. 声称边界"
    assert heading in prd, "PRD 里找不到 §8（声称边界）"
    start = prd.index(heading) + len(heading)
    end = prd.find("\n## ", start)
    prd_items = [m.group(1) for m in _NUMBERED_ITEM.finditer(prd[start:end])]

    assert len(prd_items) >= 9, f"PRD §8 的边界条目异常：{prd_items}"
    assert summary_items == prd_items, (
        "README 的边界摘要与 PRD §8 的编号不一致（增删一条边界必须同步两处）：",
        summary_items,
        prd_items,
    )


def test_readme_carries_the_repository_description() -> None:
    """仓库 description 文本落在 README，并注明它是 GitHub 设置项。"""
    section = _readme_section()
    assert "仓库 description" in section, "README 该节没有落仓库 description 文本"
    assert "GitHub" in section, "README 该节没有注明 description 需要去 GitHub 设置"
    lower = section.lower()
    assert lower.count("description") >= 2, "README 该节只有标题、没有 description 正文"
