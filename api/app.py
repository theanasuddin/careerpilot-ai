"""Entrypoint that Vercel detects. Local development runs landswell.main:app directly."""

from landswell.main import app

__all__ = ["app"]
