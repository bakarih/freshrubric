"""Ashby job board API: client, wire models and normalizer."""

from freshrubric.sources.ashby.client import fetch
from freshrubric.sources.ashby.normalize import normalize

__all__ = ["fetch", "normalize"]
