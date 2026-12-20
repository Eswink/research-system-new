"""adapters/research_tools 包：真实学术研究工具 adapter。"""

from adapters.research_tools.arxiv import ARXIV_BASE_URL, ArxivConfig, ArxivProvider
from adapters.research_tools.europe_pmc import (
    EUROPE_PMC_BASE_URL,
    EuropePmcConfig,
    EuropePmcProvider,
)
from adapters.research_tools.ncbi import NcbiEutilsConfig, NcbiEutilsProvider
from adapters.research_tools.openalex import (
    OPENALEX_BASE_URL,
    OpenAlexConfig,
    OpenAlexProvider,
)

__all__ = [
    "ARXIV_BASE_URL",
    "OPENALEX_BASE_URL",
    "ArxivConfig",
    "ArxivProvider",
    "EUROPE_PMC_BASE_URL",
    "EuropePmcConfig",
    "EuropePmcProvider",
    "NcbiEutilsConfig",
    "NcbiEutilsProvider",
    "OpenAlexConfig",
    "OpenAlexProvider",
]
