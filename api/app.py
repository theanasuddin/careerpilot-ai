"""Entrypoint that Vercel detects. Local development runs careerpilot.main:app directly."""

from careerpilot.main import app

__all__ = ["app"]
