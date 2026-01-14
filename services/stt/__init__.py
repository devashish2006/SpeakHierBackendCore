"""
Speech-to-Text (STT) services.

This module provides provider-abstracted STT capabilities.
"""

from .whisper import WhisperSTTService

__all__ = ["WhisperSTTService"]
