# -*- coding: utf-8 -*-
"""LLM adapter package."""

from .client import LLMClient, loads_forgiving, close_truncated_json

__all__ = ["LLMClient", "loads_forgiving", "close_truncated_json"]
