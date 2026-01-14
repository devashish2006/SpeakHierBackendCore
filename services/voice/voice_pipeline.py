"""
Voice Pipeline - Complete Voice Interview Flow.

This module orchestrates the end-to-end voice interview pipeline:
Mic → WebSocket → Whisper STT → Context Builder → GPT → ElevenLabs TTS → WebSocket → Speaker

Key Features:
- Provider-abstracted design (easy to swap STT/TTS providers)
- Async, non-blocking operation
- Voice is I/O only - scoring uses text signals
- Real-time audio streaming
- Session management with cleanup
"""

import asyncio
import logging
from datetime import datetime
from typing import AsyncGenerator, Optional

from config.settings import Settings
from models.schemas import (
    AudioChunk,
    AudioFormat,
    InterviewAnswer,
    TranscriptionSegment,
    TTSResponse,
    VoiceEventType,
    VoiceMessage,
    VoiceSessionConfig,
)
from services.context_builder import ContextBuilder
from services.interview_engine import AIInterviewEngine
from services.memory_layer import MemoryService
from services.orchestrator import InterviewOrchestrator
from services.stt.whisper import WhisperSTTService
from services.tts.elevenlabs import ElevenLabsTTSService

logger = logging.getLogger(__name__)


class VoicePipeline:
    """
    Complete voice interview pipeline orchestrator.
    
    Manages the flow from audio input through transcription, interview logic,
    and audio output. Maintains session state and coordinates all voice services.
    """

    def __init__(
        self,
        settings: Settings,
        orchestrator: InterviewOrchestrator,
        stt_service: WhisperSTTService,
        tts_service: ElevenLabsTTSService
    ):
        """
        Initialize voice pipeline.

        Args:
            settings: Application settings
            orchestrator: Interview orchestrator for question/answer logic
            stt_service: Speech-to-text service
            tts_service: Text-to-speech service
        """
        self.settings = settings
        self.orchestrator = orchestrator
        self.stt_service = stt_service
        self.tts_service = tts_service
        
        # Session configurations
        self._session_configs: dict[str, VoiceSessionConfig] = {}
        
        # Track active transcriptions for each session
        self._active_transcriptions: dict[str, str] = {}
        
        logger.info("VoicePipeline initialized")

    async def start_voice_session(
        self,
        session_id: str,
        config: Optional[VoiceSessionConfig] = None
    ) -> VoiceMessage:
        """
        Initialize a voice-enabled interview session.

        Args:
            session_id: Interview session ID
            config: Optional voice configuration (uses defaults if not provided)

        Returns:
            VoiceMessage confirming session start
        """
        if config is None:
            config = VoiceSessionConfig(session_id=session_id)
        
        self._session_configs[session_id] = config
        self._active_transcriptions[session_id] = ""
        
        logger.info(
            f"Voice session started: {session_id}, "
            f"STT={config.enable_stt}, TTS={config.enable_tts}"
        )
        
        return VoiceMessage(
            event_type=VoiceEventType.CONNECTED,
            session_id=session_id,
            data={
                "message": "Voice session initialized",
                "stt_enabled": config.enable_stt,
                "tts_enabled": config.enable_tts,
                "voice_id": config.voice_id or self.settings.elevenlabs_voice_id
            }
        )

    async def process_audio_stream(
        self,
        session_id: str,
        audio_stream: AsyncGenerator[AudioChunk, None]
    ) -> AsyncGenerator[VoiceMessage, None]:
        """
        Process incoming audio stream and generate responses.

        This is the core pipeline method that:
        1. Receives audio chunks via WebSocket
        2. Transcribes using STT
        3. Sends transcription to interview engine
        4. Converts response to speech via TTS
        5. Streams audio back to client

        Args:
            session_id: Interview session ID
            audio_stream: Async generator of audio chunks from client

        Yields:
            VoiceMessage events (transcriptions, audio responses, errors)
        """
        config = self._session_configs.get(session_id)
        if not config:
            yield VoiceMessage(
                event_type=VoiceEventType.ERROR,
                session_id=session_id,
                error="Voice session not initialized"
            )
            return
        
        try:
            # Process STT stream
            if config.enable_stt:
                async for transcription in self._process_stt_stream(session_id, audio_stream):
                    # Send transcription event to client
                    yield VoiceMessage(
                        event_type=VoiceEventType.TRANSCRIPTION,
                        session_id=session_id,
                        data={
                            "text": transcription.text,
                            "start_time": transcription.start_time,
                            "end_time": transcription.end_time,
                            "confidence": transcription.confidence
                        }
                    )
                    
                    # Check if transcription represents a complete answer
                    if self._is_complete_answer(transcription.text):
                        # Process answer through interview engine
                        async for response_message in self._process_answer(
                            session_id=session_id,
                            answer_text=transcription.text
                        ):
                            yield response_message
                        
                        # Clear transcription buffer
                        self._active_transcriptions[session_id] = ""

        except asyncio.CancelledError:
            logger.info(f"Audio stream processing cancelled for session {session_id}")
            raise
        except Exception as e:
            logger.error(f"Error processing audio stream: {e}")
            yield VoiceMessage(
                event_type=VoiceEventType.ERROR,
                session_id=session_id,
                error=f"Pipeline error: {str(e)}"
            )

    async def _process_stt_stream(
        self,
        session_id: str,
        audio_stream: AsyncGenerator[AudioChunk, None]
    ) -> AsyncGenerator[TranscriptionSegment, None]:
        """
        Process audio through STT service.

        Args:
            session_id: Session ID
            audio_stream: Audio chunks from client

        Yields:
            TranscriptionSegment objects
        """
        async for segment in self.stt_service.transcribe_stream(audio_stream, session_id):
            # Accumulate transcription
            if session_id in self._active_transcriptions:
                self._active_transcriptions[session_id] += " " + segment.text
            
            yield segment

    def _is_complete_answer(self, text: str) -> bool:
        """
        Determine if transcribed text represents a complete answer.

        Uses heuristics like sentence-ending punctuation and minimum length.

        Args:
            text: Transcribed text

        Returns:
            True if text appears to be a complete answer
        """
        text = text.strip()
        
        # Must have minimum length
        if len(text) < 20:
            return False
        
        # Check for sentence-ending punctuation
        if text.endswith((".", "?", "!")):
            return True
        
        # Check for common answer-ending phrases
        ending_phrases = [
            "that's it",
            "that's all",
            "i think that's",
            "does that answer",
            "hope that helps",
            "thank you"
        ]
        
        text_lower = text.lower()
        for phrase in ending_phrases:
            if phrase in text_lower:
                return True
        
        return False

    async def _process_answer(
        self,
        session_id: str,
        answer_text: str
    ) -> AsyncGenerator[VoiceMessage, None]:
        """
        Process candidate answer through interview engine and generate TTS response.

        Args:
            session_id: Session ID
            answer_text: Transcribed answer text

        Yields:
            VoiceMessage events with audio responses
        """
        try:
            # Get current question from orchestrator
            session = self.orchestrator._sessions.get(session_id)
            if not session or not session.turns:
                logger.warning(f"No active question for session {session_id}")
                return
            
            current_turn = session.turns[-1]
            question_id = current_turn.question.question_id
            
            # Submit answer to orchestrator (this updates text-based scoring signals)
            logger.info(f"Processing answer for question {question_id}: {answer_text[:100]}")
            
            response = await self.orchestrator.submit_answer(
                session_id=session_id,
                question_id=question_id,
                answer_text=answer_text
            )
            
            # Check if interview is complete
            if response.get("status") == "completed":
                completion_message = (
                    "Thank you for completing the interview. "
                    "Your responses have been recorded and will be reviewed shortly."
                )
                
                # Generate TTS for completion message
                async for audio_message in self._generate_tts(session_id, completion_message):
                    yield audio_message
                
                return
            
            # Get next question
            next_question_text = response.get("next_question", {}).get("question", "")
            
            if next_question_text:
                # Generate TTS for next question
                async for audio_message in self._generate_tts(session_id, next_question_text):
                    yield audio_message

        except Exception as e:
            logger.error(f"Error processing answer: {e}")
            yield VoiceMessage(
                event_type=VoiceEventType.ERROR,
                session_id=session_id,
                error=f"Failed to process answer: {str(e)}"
            )

    async def _generate_tts(
        self,
        session_id: str,
        text: str
    ) -> AsyncGenerator[VoiceMessage, None]:
        """
        Generate speech from text and stream audio.

        Args:
            session_id: Session ID
            text: Text to convert to speech

        Yields:
            VoiceMessage events with audio chunks
        """
        config = self._session_configs.get(session_id)
        if not config or not config.enable_tts:
            logger.debug("TTS disabled for session, skipping audio generation")
            return
        
        try:
            logger.info(f"Generating TTS for: {text[:100]}")
            
            # Stream audio chunks
            async for audio_chunk in self.tts_service.synthesize_streaming(
                text=text,
                voice_id=config.voice_id
            ):
                yield VoiceMessage(
                    event_type=VoiceEventType.TTS_AUDIO,
                    session_id=session_id,
                    data={
                        "audio": audio_chunk.hex(),  # Convert bytes to hex string for JSON
                        "format": "mp3"
                    }
                )

        except Exception as e:
            logger.error(f"TTS generation error: {e}")
            yield VoiceMessage(
                event_type=VoiceEventType.ERROR,
                session_id=session_id,
                error=f"TTS error: {str(e)}"
            )

    async def synthesize_question(
        self,
        session_id: str,
        question_text: str
    ) -> AsyncGenerator[bytes, None]:
        """
        Convert question text to audio (for initial question delivery).

        Args:
            session_id: Session ID
            question_text: Question to convert to speech

        Yields:
            Audio chunks as bytes
        """
        config = self._session_configs.get(session_id)
        voice_id = config.voice_id if config else None
        
        async for chunk in self.tts_service.synthesize_streaming(
            text=question_text,
            voice_id=voice_id
        ):
            yield chunk

    async def end_voice_session(self, session_id: str) -> None:
        """
        Clean up voice session resources.

        Args:
            session_id: Session to terminate
        """
        # Clear STT buffer
        self.stt_service.clear_buffer(session_id)
        
        # Remove session config
        if session_id in self._session_configs:
            del self._session_configs[session_id]
        
        # Clear transcription buffer
        if session_id in self._active_transcriptions:
            del self._active_transcriptions[session_id]
        
        logger.info(f"Voice session ended: {session_id}")

    async def close(self) -> None:
        """Clean up all resources."""
        await self.stt_service.close()
        await self.tts_service.close()
        self._session_configs.clear()
        self._active_transcriptions.clear()
        logger.info("VoicePipeline closed")


# Factory function for dependency injection
def create_voice_pipeline(
    settings: Settings,
    orchestrator: InterviewOrchestrator,
    stt_service: WhisperSTTService,
    tts_service: ElevenLabsTTSService
) -> VoicePipeline:
    """
    Create VoicePipeline instance with all dependencies.

    Args:
        settings: Application settings
        orchestrator: Interview orchestrator
        stt_service: Speech-to-text service
        tts_service: Text-to-speech service

    Returns:
        Configured VoicePipeline
    """
    return VoicePipeline(
        settings=settings,
        orchestrator=orchestrator,
        stt_service=stt_service,
        tts_service=tts_service
    )
