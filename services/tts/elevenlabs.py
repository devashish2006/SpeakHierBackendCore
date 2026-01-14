"""
ElevenLabs Text-to-Speech (TTS) Service.

This module provides high-quality text-to-speech conversion using ElevenLabs API.
Optimized for streaming audio to WebSocket clients with minimal latency.

Key Features:
- Streaming audio generation
- Multiple voice support with stability/similarity controls
- Async/non-blocking implementation
- Neutral interviewer voice by default
- Low-latency turbo model
"""

import asyncio
import logging
from typing import AsyncGenerator, Optional

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import Settings
from models.schemas import AudioFormat, TTSRequest, TTSResponse

logger = logging.getLogger(__name__)


class ElevenLabsTTSService:
    """
    ElevenLabs-based Text-to-Speech service.
    
    Converts text responses to natural-sounding speech for interview delivery.
    Uses streaming API for low-latency audio generation.
    """

    BASE_URL = "https://api.elevenlabs.io/v1"

    def __init__(self, settings: Settings):
        """
        Initialize ElevenLabs TTS service.

        Args:
            settings: Application settings with ElevenLabs configuration
        """
        self.settings = settings
        self.api_key = settings.elevenlabs_api_key
        self.voice_id = settings.elevenlabs_voice_id
        self.model = settings.elevenlabs_model
        self.stability = settings.elevenlabs_stability
        self.similarity_boost = settings.elevenlabs_similarity_boost
        self.style = settings.elevenlabs_style
        self.optimize_streaming_latency = settings.elevenlabs_optimize_streaming_latency
        
        # HTTP client for API calls
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, connect=10.0),
            headers={
                "xi-api-key": self.api_key,
                "Content-Type": "application/json"
            }
        )
        
        logger.info(
            f"ElevenLabsTTSService initialized: model={self.model}, "
            f"voice={self.voice_id}, latency_optimization={self.optimize_streaming_latency}"
        )

    async def synthesize(
        self,
        text: str,
        voice_id: Optional[str] = None,
        stream: bool = True
    ) -> TTSResponse:
        """
        Convert text to speech.

        Args:
            text: Text to convert to speech (max 5000 chars)
            voice_id: Optional voice ID (uses default if not provided)
            stream: Whether to stream audio (True) or get full response (False)

        Returns:
            TTSResponse with audio data and metadata

        Raises:
            httpx.HTTPError: If API call fails
        """
        if not text or len(text.strip()) == 0:
            raise ValueError("Text cannot be empty")
        
        if len(text) > 5000:
            raise ValueError("Text exceeds maximum length of 5000 characters")
        
        voice = voice_id or self.voice_id
        
        try:
            if stream:
                # Use streaming endpoint for lower latency
                audio_data = await self._synthesize_streaming(text, voice)
            else:
                # Use non-streaming endpoint
                audio_data = await self._synthesize_non_streaming(text, voice)
            
            return TTSResponse(
                audio_data=audio_data,
                format=AudioFormat.MP3,
                character_count=len(text),
                duration_seconds=None  # ElevenLabs doesn't provide duration in response
            )

        except Exception as e:
            logger.error(f"Error synthesizing speech: {e}")
            raise

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True
    )
    async def _synthesize_streaming(self, text: str, voice_id: str) -> bytes:
        """
        Synthesize speech using streaming endpoint.

        Args:
            text: Text to convert
            voice_id: ElevenLabs voice ID

        Returns:
            Complete audio data as bytes
        """
        url = f"{self.BASE_URL}/text-to-speech/{voice_id}/stream"
        
        payload = {
            "text": text,
            "model_id": self.model,
            "voice_settings": {
                "stability": self.stability,
                "similarity_boost": self.similarity_boost,
                "style": self.style,
                "use_speaker_boost": True
            }
        }
        
        # Add latency optimization if supported
        if self.optimize_streaming_latency > 0:
            payload["optimize_streaming_latency"] = self.optimize_streaming_latency
        
        logger.debug(f"Calling ElevenLabs streaming API: {len(text)} chars")
        
        # Stream response
        audio_chunks = []
        async with self.client.stream("POST", url, json=payload) as response:
            response.raise_for_status()
            
            async for chunk in response.aiter_bytes():
                audio_chunks.append(chunk)
        
        audio_data = b"".join(audio_chunks)
        logger.info(f"Generated {len(audio_data)} bytes of audio for {len(text)} chars")
        
        return audio_data

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True
    )
    async def _synthesize_non_streaming(self, text: str, voice_id: str) -> bytes:
        """
        Synthesize speech using non-streaming endpoint.

        Args:
            text: Text to convert
            voice_id: ElevenLabs voice ID

        Returns:
            Complete audio data as bytes
        """
        url = f"{self.BASE_URL}/text-to-speech/{voice_id}"
        
        payload = {
            "text": text,
            "model_id": self.model,
            "voice_settings": {
                "stability": self.stability,
                "similarity_boost": self.similarity_boost,
                "style": self.style,
                "use_speaker_boost": True
            }
        }
        
        logger.debug(f"Calling ElevenLabs API: {len(text)} chars")
        
        response = await self.client.post(url, json=payload)
        response.raise_for_status()
        
        audio_data = response.content
        logger.info(f"Generated {len(audio_data)} bytes of audio for {len(text)} chars")
        
        return audio_data

    async def synthesize_streaming(
        self,
        text: str,
        voice_id: Optional[str] = None
    ) -> AsyncGenerator[bytes, None]:
        """
        Stream audio generation in chunks for real-time playback.

        Args:
            text: Text to convert to speech
            voice_id: Optional voice ID (uses default if not provided)

        Yields:
            Audio chunks as they're generated
        """
        voice = voice_id or self.voice_id
        url = f"{self.BASE_URL}/text-to-speech/{voice}/stream"
        
        payload = {
            "text": text,
            "model_id": self.model,
            "voice_settings": {
                "stability": self.stability,
                "similarity_boost": self.similarity_boost,
                "style": self.style,
                "use_speaker_boost": True
            }
        }
        
        if self.optimize_streaming_latency > 0:
            payload["optimize_streaming_latency"] = self.optimize_streaming_latency
        
        try:
            logger.debug(f"Starting streaming synthesis: {len(text)} chars")
            
            async with self.client.stream("POST", url, json=payload) as response:
                response.raise_for_status()
                
                chunk_count = 0
                async for chunk in response.aiter_bytes():
                    if chunk:
                        chunk_count += 1
                        yield chunk
                
                logger.info(f"Streamed {chunk_count} audio chunks")

        except httpx.HTTPError as e:
            logger.error(f"HTTP error during streaming synthesis: {e}")
            raise
        except Exception as e:
            logger.error(f"Error during streaming synthesis: {e}")
            raise

    async def get_available_voices(self) -> list[dict]:
        """
        Get list of available voices from ElevenLabs.

        Returns:
            List of voice metadata dictionaries
        """
        try:
            url = f"{self.BASE_URL}/voices"
            response = await self.client.get(url)
            response.raise_for_status()
            
            data = response.json()
            voices = data.get("voices", [])
            
            logger.info(f"Retrieved {len(voices)} available voices")
            return voices

        except Exception as e:
            logger.error(f"Error fetching voices: {e}")
            return []

    async def get_voice_settings(self, voice_id: Optional[str] = None) -> dict:
        """
        Get settings for a specific voice.

        Args:
            voice_id: Voice ID (uses default if not provided)

        Returns:
            Voice settings dictionary
        """
        voice = voice_id or self.voice_id
        
        try:
            url = f"{self.BASE_URL}/voices/{voice}/settings"
            response = await self.client.get(url)
            response.raise_for_status()
            
            settings = response.json()
            logger.debug(f"Retrieved settings for voice {voice}")
            return settings

        except Exception as e:
            logger.error(f"Error fetching voice settings: {e}")
            return {}

    async def close(self) -> None:
        """Clean up resources."""
        await self.client.aclose()
        logger.info("ElevenLabsTTSService closed")


# Factory function for dependency injection
def create_elevenlabs_tts_service(settings: Settings) -> ElevenLabsTTSService:
    """
    Create ElevenLabsTTSService instance.

    Args:
        settings: Application settings

    Returns:
        Configured ElevenLabsTTSService
    """
    return ElevenLabsTTSService(settings=settings)
