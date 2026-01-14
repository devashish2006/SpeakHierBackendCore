"""
SpeakHier Voice Interview Example

This example demonstrates how to conduct a voice-enabled interview
using the WebSocket endpoint for real-time audio streaming.

Requirements:
- microphone access
- audio playback capability
- websockets library
"""

import asyncio
import json
import logging
from pathlib import Path

import websockets

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class VoiceInterviewClient:
    """
    Client for voice-enabled interview sessions.
    
    Handles:
    - WebSocket connection
    - Audio streaming (send/receive)
    - Transcription display
    - Audio playback
    """

    def __init__(self, base_url: str = "ws://localhost:8000"):
        self.base_url = base_url

    async def conduct_voice_interview(
        self,
        session_id: str,
        audio_file_path: str = None
    ):
        """
        Conduct a voice interview.

        Args:
            session_id: Interview session ID
            audio_file_path: Optional path to audio file for testing
        """
        uri = f"{self.base_url}/ws/voice/{session_id}"
        logger.info(f"Connecting to voice interview: {uri}")

        try:
            async with websockets.connect(uri) as websocket:
                logger.info("Connected to voice interview WebSocket")

                # Create tasks for sending and receiving
                send_task = asyncio.create_task(
                    self._send_audio(websocket, audio_file_path)
                )
                receive_task = asyncio.create_task(
                    self._receive_messages(websocket)
                )

                # Wait for both tasks
                await asyncio.gather(send_task, receive_task)

        except websockets.exceptions.WebSocketException as e:
            logger.error(f"WebSocket error: {e}")
        except Exception as e:
            logger.error(f"Error during voice interview: {e}")

    async def _send_audio(
        self,
        websocket,
        audio_file_path: str = None
    ):
        """
        Send audio to server.

        Args:
            websocket: WebSocket connection
            audio_file_path: Path to audio file, or None for microphone
        """
        if audio_file_path:
            # Send audio from file (for testing)
            logger.info(f"Sending audio from file: {audio_file_path}")
            
            with open(audio_file_path, "rb") as f:
                while True:
                    chunk = f.read(4096)
                    if not chunk:
                        break
                    
                    await websocket.send(chunk)
                    await asyncio.sleep(0.1)  # Simulate real-time streaming
            
            logger.info("Finished sending audio file")
        else:
            # TODO: Implement microphone capture
            logger.info("Microphone streaming not implemented in this example")
            logger.info("Use audio_file_path parameter to test with audio files")

    async def _receive_messages(self, websocket):
        """
        Receive and process messages from server.

        Args:
            websocket: WebSocket connection
        """
        try:
            async for message in websocket:
                data = json.loads(message)
                event_type = data.get("event_type")

                if event_type == "connected":
                    logger.info(f"✅ {data.get('data', {}).get('message')}")
                
                elif event_type == "transcription":
                    text = data.get("data", {}).get("text", "")
                    confidence = data.get("data", {}).get("confidence", 0)
                    logger.info(f"🎤 YOU: {text} (confidence: {confidence:.2f})")
                
                elif event_type == "tts_audio":
                    audio_hex = data.get("data", {}).get("audio", "")
                    audio_format = data.get("data", {}).get("format", "mp3")
                    
                    # Convert hex to bytes
                    audio_bytes = bytes.fromhex(audio_hex)
                    
                    logger.info(f"🔊 INTERVIEWER: Received {len(audio_bytes)} bytes of audio")
                    
                    # TODO: Play audio through speakers
                    # For now, just save to file
                    output_file = f"interviewer_response_{data.get('timestamp')}.{audio_format}"
                    with open(output_file, "wb") as f:
                        f.write(audio_bytes)
                    logger.info(f"💾 Saved audio to: {output_file}")
                
                elif event_type == "error":
                    error_msg = data.get("error", "Unknown error")
                    logger.error(f"❌ ERROR: {error_msg}")
                    break
                
                elif event_type == "disconnected":
                    logger.info("🔌 Disconnected from server")
                    break

        except websockets.exceptions.ConnectionClosed:
            logger.info("Connection closed by server")
        except Exception as e:
            logger.error(f"Error receiving messages: {e}")


async def main():
    """
    Main example demonstrating voice interview.
    """
    # Initialize client
    client = VoiceInterviewClient(base_url="ws://localhost:8000")

    # Example session ID (replace with actual session ID from resume upload)
    session_id = "your-session-id-here"

    # Example: Test with an audio file
    # audio_file = "path/to/your/audio.webm"
    
    logger.info("=" * 60)
    logger.info("SpeakHier Voice Interview Example")
    logger.info("=" * 60)
    logger.info("")
    logger.info("Prerequisites:")
    logger.info("1. Resume uploaded and session ID obtained")
    logger.info("2. Interview started via REST API")
    logger.info("3. Audio file prepared (WebM/WAV format)")
    logger.info("")
    logger.info("=" * 60)

    # Conduct voice interview
    try:
        await client.conduct_voice_interview(
            session_id=session_id,
            audio_file_path=None  # Set to your audio file path for testing
        )
    except KeyboardInterrupt:
        logger.info("\nInterview interrupted by user")


# ============================================================================
# COMPLETE WORKFLOW EXAMPLE
# ============================================================================

async def complete_voice_interview_workflow():
    """
    Complete workflow: Upload resume → Start interview → Voice interview → Score
    """
    import httpx

    # Configuration
    base_url = "http://localhost:8000"
    resume_path = "path/to/resume.pdf"

    async with httpx.AsyncClient() as http_client:
        # Step 1: Upload resume
        logger.info("Step 1: Uploading resume...")
        
        with open(resume_path, "rb") as f:
            files = {"file": f}
            data = {"candidate_id": "VOICE_TEST_001"}
            response = await http_client.post(
                f"{base_url}/api/v1/resume/upload",
                files=files,
                data=data
            )
        
        upload_result = response.json()
        session_id = upload_result["session_id"]
        logger.info(f"✅ Resume uploaded. Session ID: {session_id}")

        # Step 2: Start interview
        logger.info("\nStep 2: Starting interview...")
        
        response = await http_client.post(
            f"{base_url}/api/v1/interview/start",
            json={"session_id": session_id}
        )
        
        start_result = response.json()
        first_question = start_result["question"]["question_text"]
        logger.info(f"📝 First question: {first_question}")

        # Step 3: Synthesize first question to audio
        logger.info("\nStep 3: Converting first question to audio...")
        
        response = await http_client.post(
            f"{base_url}/api/v1/voice/synthesize",
            params={
                "session_id": session_id,
                "question_text": first_question
            }
        )
        
        # Save audio
        with open("first_question.mp3", "wb") as f:
            f.write(response.content)
        logger.info("💾 First question audio saved to: first_question.mp3")

        # Step 4: Conduct voice interview
        logger.info("\nStep 4: Starting voice interview...")
        logger.info("(Connect via WebSocket and stream audio)")
        
        # Use VoiceInterviewClient here for WebSocket connection
        # client = VoiceInterviewClient(base_url="ws://localhost:8000")
        # await client.conduct_voice_interview(session_id, "your_answer.webm")

        # Step 5: Complete interview and get score
        logger.info("\nStep 5: Completing interview...")
        
        response = await http_client.post(
            f"{base_url}/api/v1/interview/complete",
            params={"session_id": session_id}
        )
        
        score_result = response.json()
        final_score = score_result["final_score"]["final_score"]
        recommendation = score_result["final_score"]["recommendation"]
        
        logger.info(f"🎯 Final Score: {final_score}/100")
        logger.info(f"📊 Recommendation: {recommendation}")


if __name__ == "__main__":
    # Run simple voice interview example
    # asyncio.run(main())
    
    # Or run complete workflow
    # asyncio.run(complete_voice_interview_workflow())
    
    print("=" * 60)
    print("SpeakHier Voice Interview Example")
    print("=" * 60)
    print()
    print("To run examples:")
    print("1. Simple voice interview:")
    print("   asyncio.run(main())")
    print()
    print("2. Complete workflow:")
    print("   asyncio.run(complete_voice_interview_workflow())")
    print()
    print("Note: Update session_id and file paths before running!")
    print("=" * 60)
