"""Source adapters. Each one turns an external feed into a list of `Item`s.

To add a source (YouTube likes, RSS, WeChat articles...), implement `Source`
and register it in `vaultbeat.pipeline.build_sources`.
"""
from .base import Source

__all__ = ["Source"]
