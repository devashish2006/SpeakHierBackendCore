"""
OpenAI Whisper Speech-to-Text (STT) Service.

This module provides real-time speech-to-text transcription using OpenAI's Whisper API.
Optimized for streaming audio from WebSocket connections.

Key Features:
- Chunk-based processing (no raw audio storage)
- Async/non-blocking implementation
- Automatic language detection
- Timestamp-accurate transcriptions
- Error recovery and retry logic
"""

import asyncio
import io
import logging
from typing import AsyncGenerator, Optional

import openai
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import Settings
from models.schemas import AudioChunk, AudioFormat, TranscriptionSegment

logger = logging.getLogger(__name__)


class WhisperSTTService:
    """
    OpenAI Whisper-based Speech-to-Text service.
    
    Handles streaming audio input and produces timestamped transcriptions.
    Does NOT store raw audio - processes chunks in memory only.
    """

    def __init__(self, settings: Settings):
        """
        Initialize Whisper STT service.

        Args:
            settings: Application settings with OpenAI configuration
        """
        self.settings = settings
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.whisper_model
        self.language = settings.whisper_language
        self.chunk_duration = settings.whisper_chunk_duration
        
        # Buffer for accumulating audio chunks
        self._audio_buffers: dict[str, bytearray] = {}
        
        logger.info(
            f"WhisperSTTService initialized: model={self.model}, "
            f"language={self.language}, chunk_duration={self.chunk_duration}s"
        )

    async def transcribe_chunk(
        self,
        audio_chunk: AudioChunk,
        session_id: str,
        prompt: Optional[str] = None
    ) -> Optional[TranscriptionSegment]:
        """
        Transcribe a single audio chunk.

        Args:
            audio_chunk: Audio data to transcribe
            session_id: Session identifier for buffer management
            prompt: Optional context from previous transcription (improves accuracy)

        Returns:
            TranscriptionSegment with text and timing, or None if chunk too small
        """
        try:
            # Accumulate audio in buffer
            if session_id not in self._audio_buffers:
                self._audio_buffers[session_id] = bytearray()
            
            self._audio_buffers[session_id].extend(audio_chunk.data)
            
            # Check if we have enough audio to transcribe
            # Approximate: 16000 samples/sec * 2 bytes/sample * duration
            min_size = audio_chunk.sample_rate * 2 * self.chunk_duration
            
            if len(self._audio_buffers[session_id]) < min_size:
                logger.debug(
                    f"Buffer size {len(self._audio_buffers[session_id])} < {min_size}, "
                    "waiting for more audio"
                )
                return None
            
            # Process accumulated buffer
            audio_data = bytes(self._audio_buffers[session_id])
            self._audio_buffers[session_id].clear()
            
            # Transcribe using Whisper API
            segment = await self._call_whisper_api(
                audio_data=audio_data,
                audio_format=audio_chunk.format,
                prompt=prompt
            )
            
            return segment

        except Exception as e:
            logger.error(f"Error transcribing chunk for session {session_id}: {e}")
            # Clear buffer on error to avoid accumulating bad data
            if session_id in self._audio_buffers:
                self._audio_buffers[session_id].clear()
            return None

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True
    )
    async def _call_whisper_api(
        self,
        audio_data: bytes,
        audio_format: AudioFormat,
        prompt: Optional[str] = None
    ) -> TranscriptionSegment:
        """
        Call OpenAI Whisper API with retry logic.

        Args:
            audio_data: Raw audio bytes
            audio_format: Format of audio (webm, wav, mp3, etc.)
            prompt: Optional prompt for better accuracy

        Returns:
            TranscriptionSegment with text and metadata

        Raises:
            openai.APIError: If API call fails after retries
        """
        try:
            # Create file-like object from bytes
            audio_file = io.BytesIO(audio_data)
            audio_file.name = f"audio.{audio_format.value}"
            
            # Prepare API parameters
            params = {
                "model": self.model,
                "file": audio_file,
                "response_format": "verbose_json",  # Includes timestamps
                "language": self.language if self.language != "auto" else None,
            }
            
            if prompt:
                params["prompt"] = prompt
            
            # Call Whisper API
            logger.debug(f"Calling Whisper API with {len(audio_data)} bytes")
            response = await self.client.audio.transcriptions.create(**params)
            
            # Extract transcription
            text = response.text.strip()
            
            # Get timing information (if available)
            segments = getattr(response, "segments", [])
            if segments:
                first_segment = segments[0]
                last_segment = segments[-1]
                start_time = first_segment.get("start", 0.0)
                end_time = last_segment.get("end", 0.0)
            else:
                start_time = 0.0
                end_time = 0.0
            
            # Detect language
            language = getattr(response, "language", self.language)
            
            logger.info(f"Transcription: '{text}' ({len(text)} chars)")
            
            return TranscriptionSegment(
                text=text,
                start_time=start_time,
                end_time=end_time,
                confidence=1.0,  # Whisper doesn't provide confidence scores
                language=language
            )

        except openai.APIError as e:
            logger.error(f"Whisper API error: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error in Whisper API call: {e}")
            raise

    async def transcribe_stream(
        self,
        audio_stream: AsyncGenerator[AudioChunk, None],
        session_id: str
    ) -> AsyncGenerator[TranscriptionSegment, None]:
        """
        Transcribe a stream of audio chunks in real-time.

        Args:
            audio_stream: Async generator yielding audio chunks
            session_id: Session identifier

        Yields:
            TranscriptionSegment for each successfully transcribed chunk
        """
        prompt = None  # Track previous transcription for context
        
        try:
            async for audio_chunk in audio_stream:
                segment = await self.transcribe_chunk(
                    audio_chunk=audio_chunk,
                    session_id=session_id,
                    prompt=prompt
                )
                
                if segment and segment.text:
                    # Use this transcription as context for next chunk
                    prompt = segment.text[-200:]  # Last 200 chars as context
                    yield segment
                    
        except asyncio.CancelledError:
            logger.info(f"Transcription stream cancelled for session {session_id}")
            raise
        except Exception as e:
            logger.error(f"Error in transcription stream: {e}")
            raise
        finally:
            # Clean up buffer
            if session_id in self._audio_buffers:
                del self._audio_buffers[session_id]
                logger.debug(f"Cleaned up audio buffer for session {session_id}")

    def clear_buffer(self, session_id: str) -> None:
        """
        Clear audio buffer for a session.

        Args:
            session_id: Session to clear buffer for
        """
        if session_id in self._audio_buffers:
            del self._audio_buffers[session_id]
            logger.debug(f"Cleared audio buffer for session {session_id}")

    async def close(self) -> None:
        """Clean up resources."""
        await self.client.close()
        self._audio_buffers.clear()
        logger.info("WhisperSTTService closed")


# Factory function for dependency injection
def create_whisper_stt_service(settings: Settings) -> WhisperSTTService:
    """
    Create WhisperSTTService instance.

    Args:
        settings: Application settings

    Returns:
        Configured WhisperSTTService
    """
    return WhisperSTTService(settings=settings)
