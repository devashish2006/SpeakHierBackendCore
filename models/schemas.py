"""
Core data models for the SpeakHier platform.

These Pydantic models define the contract between modules
and ensure type safety throughout the system.
"""

from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, validator


# ============================================================================
# ENUMS
# ============================================================================


class InterviewStatus(str, Enum):
    """Interview session status."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class RecommendationType(str, Enum):
    """Final hiring recommendation."""

    STRONG_HIRE = "Strong Hire"
    HIRE = "Hire"
    MAYBE = "Maybe"
    NO_HIRE = "No Hire"
    STRONG_NO_HIRE = "Strong No Hire"


class QuestionDifficulty(str, Enum):
    """Question difficulty levels."""

    BASIC = "basic"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"
    EXPERT = "expert"


class AudioFormat(str, Enum):
    """Supported audio formats."""

    WAV = "wav"
    MP3 = "mp3"
    WEBM = "webm"
    OGG = "ogg"


class VoiceEventType(str, Enum):
    """WebSocket voice event types."""

    AUDIO_CHUNK = "audio_chunk"
    TRANSCRIPTION = "transcription"
    TTS_AUDIO = "tts_audio"
    ERROR = "error"
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"


# ============================================================================
# RESUME MODELS
# ============================================================================


class ResumeSection(BaseModel):
    """Base model for resume sections."""

    content: str = Field(..., description="Section content")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Extraction confidence")
    source_page: Optional[int] = Field(default=None, description="Source page number")


class Skill(BaseModel):
    """Individual skill extracted from resume."""

    name: str = Field(..., description="Skill name")
    category: Optional[str] = Field(default=None, description="Skill category (e.g., programming, soft)")
    proficiency: Optional[str] = Field(default=None, description="Claimed proficiency level")
    years_experience: Optional[float] = Field(default=None, ge=0, description="Years of experience")


class Experience(BaseModel):
    """Work experience entry."""

    company: str = Field(..., description="Company name")
    role: str = Field(..., description="Job role/title")
    duration: str = Field(..., description="Duration (e.g., 'Jan 2020 - Dec 2022')")
    responsibilities: List[str] = Field(default_factory=list, description="Key responsibilities")
    achievements: List[str] = Field(default_factory=list, description="Notable achievements")
    skills_used: List[str] = Field(default_factory=list, description="Skills utilized")


class Project(BaseModel):
    """Project entry from resume."""

    name: str = Field(..., description="Project name")
    description: str = Field(..., description="Project description")
    technologies: List[str] = Field(default_factory=list, description="Technologies used")
    role: Optional[str] = Field(default=None, description="Candidate's role")
    outcomes: List[str] = Field(default_factory=list, description="Project outcomes/impact")


class Education(BaseModel):
    """Education entry."""

    institution: str = Field(..., description="Institution name")
    degree: str = Field(..., description="Degree/qualification")
    field: Optional[str] = Field(default=None, description="Field of study")
    graduation_year: Optional[int] = Field(default=None, description="Graduation year")
    gpa: Optional[float] = Field(default=None, ge=0.0, le=4.0, description="GPA if mentioned")


class ParsedResume(BaseModel):
    """Complete parsed resume structure."""

    session_id: str = Field(..., description="Unique session identifier")
    raw_text: str = Field(..., description="Full extracted text")
    skills: List[Skill] = Field(default_factory=list, description="Extracted skills")
    experience: List[Experience] = Field(default_factory=list, description="Work experience")
    projects: List[Project] = Field(default_factory=list, description="Projects")
    education: List[Education] = Field(default_factory=list, description="Education")
    metadata: Dict[str, any] = Field(default_factory=dict, description="Additional metadata")
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ============================================================================
# INTERVIEW MODELS
# ============================================================================


class InterviewQuestion(BaseModel):
    """Single interview question."""

    question_id: str = Field(..., description="Unique question identifier")
    question_text: str = Field(..., description="The question asked")
    difficulty: QuestionDifficulty = Field(..., description="Question difficulty")
    category: str = Field(..., description="Question category (technical/behavioral/communication)")
    context_used: List[str] = Field(
        default_factory=list, description="Context sources used for this question"
    )
    rationale: str = Field(..., description="Why this question was asked")


class InterviewAnswer(BaseModel):
    """Candidate's answer to a question."""

    question_id: str = Field(..., description="Reference to question")
    answer_text: str = Field(..., description="Candidate's response")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    response_time_seconds: Optional[float] = Field(
        default=None, description="Time taken to respond"
    )
    follow_up_triggered: bool = Field(default=False, description="Whether follow-up was needed")


class InterviewTurn(BaseModel):
    """Single question-answer turn in the interview."""

    turn_number: int = Field(..., ge=1, description="Turn sequence number")
    question: InterviewQuestion
    answer: Optional[InterviewAnswer] = None
    evaluation_notes: Optional[str] = Field(
        default=None, description="Real-time evaluation notes"
    )


class InterviewSession(BaseModel):
    """Complete interview session."""

    session_id: str = Field(..., description="Unique session identifier")
    candidate_id: Optional[str] = Field(default=None, description="Candidate identifier")
    status: InterviewStatus = Field(default=InterviewStatus.PENDING)
    turns: List[InterviewTurn] = Field(default_factory=list, description="Interview turns")
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    metadata: Dict[str, any] = Field(default_factory=dict)


# ============================================================================
# SCORING MODELS
# ============================================================================


class DimensionScore(BaseModel):
    """Score for a single dimension."""

    score: float = Field(..., ge=0.0, le=100.0, description="Normalized score (0-100)")
    confidence: float = Field(
        default=1.0, ge=0.0, le=1.0, description="Confidence in this score"
    )
    evidence: List[str] = Field(default_factory=list, description="Supporting evidence")
    penalties: List[str] = Field(default_factory=list, description="Applied penalties")


class TechnicalScore(BaseModel):
    """Technical dimension breakdown."""

    correctness: float = Field(..., ge=0.0, le=100.0, description="Answer correctness")
    depth: float = Field(..., ge=0.0, le=100.0, description="Technical depth")
    reasoning: float = Field(..., ge=0.0, le=100.0, description="Reasoning quality")
    consistency: float = Field(..., ge=0.0, le=100.0, description="Cross-answer consistency")
    overall: float = Field(..., ge=0.0, le=100.0, description="Weighted average")


class BehavioralScore(BaseModel):
    """Behavioral dimension breakdown."""

    ownership: float = Field(..., ge=0.0, le=100.0, description="Takes ownership")
    decision_making: float = Field(..., ge=0.0, le=100.0, description="Decision quality")
    accountability: float = Field(..., ge=0.0, le=100.0, description="Accountability shown")
    learning_mindset: float = Field(..., ge=0.0, le=100.0, description="Growth mindset")
    overall: float = Field(..., ge=0.0, le=100.0, description="Weighted average")


class CommunicationScore(BaseModel):
    """Communication dimension breakdown."""

    clarity: float = Field(..., ge=0.0, le=100.0, description="Communication clarity")
    structure: float = Field(..., ge=0.0, le=100.0, description="Answer structure")
    responsiveness: float = Field(..., ge=0.0, le=100.0, description="Responsiveness")
    stability: float = Field(..., ge=0.0, le=100.0, description="Consistency in communication")
    overall: float = Field(..., ge=0.0, le=100.0, description="Weighted average")


class FinalScore(BaseModel):
    """Complete scoring output."""

    session_id: str = Field(..., description="Reference to interview session")
    technical: TechnicalScore
    behavioral: BehavioralScore
    communication: CommunicationScore
    final_score: float = Field(..., ge=0.0, le=100.0, description="Weighted final score")
    recommendation: RecommendationType
    reasoning: List[str] = Field(..., description="Detailed reasoning for recommendation")
    contradictions_detected: List[str] = Field(
        default_factory=list, description="Detected contradictions"
    )
    red_flags: List[str] = Field(default_factory=list, description="Identified red flags")
    strengths: List[str] = Field(default_factory=list, description="Candidate strengths")
    areas_of_concern: List[str] = Field(default_factory=list, description="Areas needing attention")
    confidence: float = Field(
        default=1.0, ge=0.0, le=1.0, description="Overall confidence in assessment"
    )
    created_at: datetime = Field(default_factory=datetime.utcnow)

    @validator("final_score")
    def validate_final_score(cls, v, values):
        """Ensure final score is reasonable given component scores."""
        # Basic sanity check
        if v < 0 or v > 100:
            raise ValueError("Final score must be between 0 and 100")
        return v


# ============================================================================
# CONTEXT MODELS
# ============================================================================


class ContextSource(BaseModel):
    """Single context source for LLM."""

    source_type: str = Field(..., description="Type: vector, graph, memory, resume")
    content: str = Field(..., description="Context content")
    relevance_score: float = Field(default=1.0, ge=0.0, le=1.0, description="Relevance score")
    metadata: Dict[str, any] = Field(default_factory=dict, description="Source metadata")


class InterviewContext(BaseModel):
    """Aggregated context for interview question generation."""

    session_id: str = Field(..., description="Session reference")
    turn_number: int = Field(..., ge=0, description="Current turn number")
    vector_contexts: List[ContextSource] = Field(
        default_factory=list, description="Vector DB retrievals"
    )
    graph_contexts: List[ContextSource] = Field(
        default_factory=list, description="Graph DB retrievals"
    )
    memory_contexts: List[ContextSource] = Field(
        default_factory=list, description="Memory layer insights"
    )
    resume_snippet: Optional[str] = Field(default=None, description="Relevant resume section")
    constraints: List[str] = Field(
        default_factory=list, description="Constraints for question generation"
    )


# ============================================================================
# API MODELS
# ============================================================================


class ResumeUploadRequest(BaseModel):
    """Request model for resume upload."""

    candidate_id: Optional[str] = Field(default=None, description="Optional candidate identifier")
    metadata: Dict[str, any] = Field(default_factory=dict, description="Additional metadata")


class InterviewStartRequest(BaseModel):
    """Request to start an interview."""

    session_id: str = Field(..., description="Session ID from resume parsing")
    interview_type: Optional[str] = Field(
        default="standard", description="Interview type configuration"
    )


class AnswerSubmitRequest(BaseModel):
    """Request to submit an answer."""

    session_id: str = Field(..., description="Session ID")
    question_id: str = Field(..., description="Question ID being answered")
    answer_text: str = Field(..., description="Candidate's answer")


class InterviewCompleteResponse(BaseModel):
    """Response when interview completes."""

    session_id: str
    status: InterviewStatus
    final_score: FinalScore
    interview_summary: Dict[str, any]


# ============================================================================
# VOICE MODELS
# ============================================================================


class AudioChunk(BaseModel):
    """Audio chunk for streaming."""

    data: bytes = Field(..., description="Raw audio bytes")
    format: AudioFormat = AudioFormat.WEBM
    sample_rate: int = Field(default=16000, description="Audio sample rate in Hz")
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        arbitrary_types_allowed = True


class TranscriptionSegment(BaseModel):
    """Transcription result with timing."""

    text: str = Field(..., description="Transcribed text")
    start_time: float = Field(..., description="Start time in seconds")
    end_time: float = Field(..., description="End time in seconds")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    language: Optional[str] = Field(default="en", description="Detected language")


class VoiceMessage(BaseModel):
    """WebSocket message for voice communication."""

    event_type: VoiceEventType
    session_id: str
    data: Optional[Dict] = Field(default=None, description="Event-specific data")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    error: Optional[str] = Field(default=None, description="Error message if event_type is ERROR")


class TTSRequest(BaseModel):
    """Request for text-to-speech conversion."""

    text: str = Field(..., min_length=1, max_length=5000)
    voice_id: Optional[str] = Field(default=None, description="ElevenLabs voice ID")
    stability: float = Field(default=0.5, ge=0.0, le=1.0, description="Voice stability")
    similarity_boost: float = Field(default=0.75, ge=0.0, le=1.0, description="Voice clarity")
    style: float = Field(default=0.0, ge=0.0, le=1.0, description="Voice style exaggeration")


class TTSResponse(BaseModel):
    """Response from text-to-speech conversion."""

    audio_data: bytes = Field(..., description="Generated audio bytes")
    format: AudioFormat = AudioFormat.MP3
    duration_seconds: Optional[float] = None
    character_count: int
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        arbitrary_types_allowed = True


class VoiceSessionConfig(BaseModel):
    """Configuration for voice-enabled interview session."""

    session_id: str
    enable_stt: bool = Field(default=True, description="Enable speech-to-text")
    enable_tts: bool = Field(default=True, description="Enable text-to-speech")
    voice_id: Optional[str] = Field(default=None, description="Preferred TTS voice")
    language: str = Field(default="en", description="Expected audio language")
    auto_punctuation: bool = Field(default=True, description="Enable auto punctuation in STT")
