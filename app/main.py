"""
SpeakHier FastAPI Application

Main API layer for the AI Interview Platform.

Endpoints:
- POST /api/v1/resume/upload - Upload and parse resume
- POST /api/v1/interview/start - Start interview session
- POST /api/v1/interview/answer - Submit answer and get next question
- POST /api/v1/interview/complete - Complete interview and get score
- GET /api/v1/interview/{session_id} - Get interview status
- GET /api/v1/score/{session_id} - Get final score
"""

import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config.settings import get_settings
from models.schemas import (
    AnswerSubmitRequest,
    AudioChunk,
    AudioFormat,
    InterviewCompleteResponse,
    InterviewStartRequest,
    ResumeUploadRequest,
    VoiceEventType,
    VoiceMessage,
    VoiceSessionConfig,
)
from services.orchestrator import InterviewOrchestrator, get_orchestrator
from services.stt.whisper import create_whisper_stt_service
from services.tts.elevenlabs import create_elevenlabs_tts_service
from services.voice.voice_pipeline import VoicePipeline, create_voice_pipeline

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Global orchestrator instance
orchestrator: Optional[InterviewOrchestrator] = None
voice_pipeline: Optional[VoicePipeline] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager - handles startup and shutdown."""
    global orchestrator, voice_pipeline

    logger.info("Starting SpeakHier API...")

    # Initialize settings
    settings = get_settings()

    # Initialize orchestrator
    orchestrator = await get_orchestrator()

    # Initialize voice services
    stt_service = create_whisper_stt_service(settings)
    tts_service = create_elevenlabs_tts_service(settings)
    voice_pipeline = create_voice_pipeline(
        settings=settings,
        orchestrator=orchestrator,
        stt_service=stt_service,
        tts_service=tts_service
    )

    logger.info("SpeakHier API started successfully (voice-enabled)")

    yield

    # Cleanup
    logger.info("Shutting down SpeakHier API...")

    if voice_pipeline:
        await voice_pipeline.close()

    if orchestrator:
        await orchestrator.cleanup()

    logger.info("SpeakHier API shut down")


# Initialize FastAPI app
settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="AI-Powered Interview Platform for Enterprise Hiring",
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================================
# HEALTH CHECK
# ============================================================================


@app.get("/health", tags=["System"])
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "app": settings.app_name,
        "version": settings.app_version,
    }


# ============================================================================
# RESUME ENDPOINTS
# ============================================================================


@app.post("/api/v1/resume/upload", tags=["Resume"])
async def upload_resume(
    file: UploadFile = File(...),
    candidate_id: Optional[str] = None,
):
    """
    Upload and parse candidate resume.
    
    Accepts: PDF, DOC, DOCX files
    
    Returns:
    - session_id: Unique session identifier
    - parsed_data: Structured resume data
    - stats: Processing statistics
    """
    try:
        # Validate file type
        allowed_types = ["application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/msword"]

        if file.content_type not in allowed_types:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid file type. Allowed: PDF, DOC, DOCX. Got: {file.content_type}",
            )

        # Read file content
        file_content = await file.read()

        if len(file_content) > 10 * 1024 * 1024:  # 10MB limit
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="File too large. Maximum size: 10MB",
            )

        # Process resume
        result = await orchestrator.process_resume(
            file_content=file_content,
            filename=file.filename,
            candidate_id=candidate_id,
        )

        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content=result,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Resume upload failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Resume processing failed: {str(e)}",
        )


# ============================================================================
# INTERVIEW ENDPOINTS
# ============================================================================


@app.post("/api/v1/interview/start", tags=["Interview"])
async def start_interview(request: InterviewStartRequest):
    """
    Start an interview session.
    
    Returns the first interview question.
    """
    try:
        result = await orchestrator.start_interview(
            session_id=request.session_id,
            interview_type=request.interview_type,
        )

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=result,
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Interview start failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start interview: {str(e)}",
        )


@app.post("/api/v1/interview/answer", tags=["Interview"])
async def submit_answer(request: AnswerSubmitRequest):
    """
    Submit answer to current question and get next question.
    
    Returns:
    - next_question: Next interview question (if interview continues)
    - interview_complete: Boolean indicating if interview is done
    - turn_number: Current turn number
    """
    try:
        result = await orchestrator.submit_answer(
            session_id=request.session_id,
            question_id=request.question_id,
            answer_text=request.answer_text,
        )

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=result,
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Answer submission failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process answer: {str(e)}",
        )


@app.post("/api/v1/interview/complete", tags=["Interview"])
async def complete_interview(session_id: str):
    """
    Complete interview and generate final score.
    
    Returns comprehensive scoring and recommendation.
    """
    try:
        result = await orchestrator.complete_interview(session_id)

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=result,
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Interview completion failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to complete interview: {str(e)}",
        )


@app.get("/api/v1/interview/{session_id}", tags=["Interview"])
async def get_interview_status(session_id: str):
    """Get current interview status and progress."""
    try:
        result = await orchestrator.get_interview_status(session_id)

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=result,
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Status retrieval failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get status: {str(e)}",
        )


# ============================================================================
# SCORING ENDPOINTS
# ============================================================================


@app.get("/api/v1/score/{session_id}", tags=["Scoring"])
async def get_final_score(session_id: str):
    """
    Get final score for completed interview.
    
    Returns comprehensive scoring breakdown and recommendation.
    """
    try:
        result = await orchestrator.get_final_score(session_id)

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content=result,
        )

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )

    except Exception as e:
        logger.error(f"Error retrieving score: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve score",
        )


# ============================================================================
# WEBSOCKET ENDPOINTS - VOICE INTERVIEW
# ============================================================================


@app.websocket("/ws/voice/{session_id}")
async def voice_interview_websocket(websocket: WebSocket, session_id: str):
    """
    WebSocket endpoint for voice-enabled interviews.
    
    Flow:
    1. Client connects and sends audio chunks
    2. Server transcribes via Whisper STT
    3. Server processes answer through interview engine
    4. Server generates TTS response via ElevenLabs
    5. Server streams audio back to client
    
    Message Format:
    - Client → Server: Binary audio chunks (WebM/WAV)
    - Server → Client: JSON VoiceMessage events
    
    Args:
        websocket: WebSocket connection
        session_id: Interview session ID
    """
    await websocket.accept()
    logger.info(f"Voice WebSocket connected: {session_id}")
    
    if not voice_pipeline:
        await websocket.send_json({
            "event_type": "error",
            "error": "Voice pipeline not initialized"
        })
        await websocket.close()
        return
    
    try:
        # Initialize voice session
        config = VoiceSessionConfig(session_id=session_id)
        init_message = await voice_pipeline.start_voice_session(session_id, config)
        await websocket.send_json(init_message.dict())
        
        # Create async generator for incoming audio
        async def audio_generator():
            try:
                while True:
                    # Receive binary audio data
                    data = await websocket.receive_bytes()
                    
                    # Create audio chunk
                    chunk = AudioChunk(
                        data=data,
                        format=AudioFormat.WEBM,  # Assume WebM; adjust as needed
                        sample_rate=settings.voice_audio_sample_rate
                    )
                    
                    yield chunk
                    
            except WebSocketDisconnect:
                logger.info(f"WebSocket disconnected: {session_id}")
            except Exception as e:
                logger.error(f"Error in audio generator: {e}")
                raise
        
        # Process audio stream through pipeline
        async for voice_message in voice_pipeline.process_audio_stream(
            session_id=session_id,
            audio_stream=audio_generator()
        ):
            # Send voice events to client
            await websocket.send_json(voice_message.dict())
    
    except WebSocketDisconnect:
        logger.info(f"Client disconnected: {session_id}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        try:
            error_message = VoiceMessage(
                event_type=VoiceEventType.ERROR,
                session_id=session_id,
                error=str(e)
            )
            await websocket.send_json(error_message.dict())
        except:
            pass
    finally:
        # Clean up
        await voice_pipeline.end_voice_session(session_id)
        await websocket.close()
        logger.info(f"Voice session closed: {session_id}")


@app.post("/api/v1/voice/synthesize", tags=["Voice"])
async def synthesize_question_audio(
    session_id: str,
    question_text: str
):
    """
    Generate audio for a question (for initial question delivery).
    
    This endpoint is used when starting a voice interview to convert
    the first question to audio before WebSocket streaming begins.
    
    Args:
        session_id: Interview session ID
        question_text: Question to convert to speech
    
    Returns:
        Audio data in MP3 format
    """
    if not voice_pipeline:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Voice pipeline not available"
        )
    
    try:
        # Collect all audio chunks
        audio_chunks = []
        async for chunk in voice_pipeline.synthesize_question(session_id, question_text):
            audio_chunks.append(chunk)
        
        audio_data = b"".join(audio_chunks)
        
        # Return as binary response
        from fastapi.responses import Response
        return Response(
            content=audio_data,
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": f"attachment; filename=question_{session_id}.mp3"
            }
        )
    
    except Exception as e:
        logger.error(f"Error synthesizing question audio: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate audio: {str(e)}"
        )


# ============================================================================
# EXCEPTION HANDLERS
# ============================================================================


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler for unhandled errors."""
    logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": "An unexpected error occurred. Please try again later.",
            "error_type": type(exc).__name__,
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )
