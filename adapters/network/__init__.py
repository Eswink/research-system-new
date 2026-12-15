"""进程内出网白名单（GOAL-20261215-126 EC-07）。"""

from adapters.network.egress import (
    EgressGuard,
    EgressRefusedError,
    assert_url_declared,
    egress_async_client,
    egress_client,
    guard_for_urls,
)

__all__ = [
    "EgressGuard",
    "EgressRefusedError",
    "assert_url_declared",
    "egress_async_client",
    "egress_client",
    "guard_for_urls",
]
