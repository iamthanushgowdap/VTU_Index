"""Plugin registry mapping adapter names to BaseSourceAdapter classes."""

from app.sources.base import BaseSourceAdapter
from app.sources.generic import GenericSourceAdapter
from app.sources.adapters.vtu_sources import (
    TakeItEasyEngineersAdapter,
    VTUAddaAdapter,
    VTUCircleAdapter,
    VTUGOAdapter,
    VTUNotesForAllAdapter,
    VTUSyncAdapter,
)

_ADAPTERS: dict[str, type[BaseSourceAdapter]] = {
    "generic": GenericSourceAdapter,
    "vtucircle": VTUCircleAdapter,
    "vtusync": VTUSyncAdapter,
    "vtugo": VTUGOAdapter,
    "vtuadda": VTUAddaAdapter,
    "takeiteasyengineers": TakeItEasyEngineersAdapter,
    "vtunotesforall": VTUNotesForAllAdapter,
}


def register_adapter(name: str, adapter_cls: type[BaseSourceAdapter]) -> None:
    _ADAPTERS[name] = adapter_cls


def list_adapters() -> list[str]:
    return sorted(_ADAPTERS.keys())


def get_adapter(name: str, base_url: str, config: dict | None = None) -> BaseSourceAdapter:
    cls = _ADAPTERS.get(name, GenericSourceAdapter)
    return cls(base_url=base_url, config=config)
