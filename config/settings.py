"""
Central configuration management for SpeakHier platform.

This module uses pydantic-settings for type-safe configuration management
with environment variable support.
"""

from functools import lru_cache
from typing import Optional

from pydantic import Field, validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings with environment variable support."""

    # Application
    app_name: str = Field(default="SpeakHier", env="APP_NAME")
    app_version: str = Field(default="1.0.0", env="APP_VERSION")
    debug: bool = Field(default=False, env="DEBUG")
    log_level: str = Field(default="INFO", env="LOG_LEVEL")

    # OpenAI
    openai_api_key: str = Field(..., env="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4-turbo-preview", env="OPENAI_MODEL")
    openai_embedding_model: str = Field(
        default="text-embedding-3-large", env="OPENAI_EMBEDDING_MODEL"
    )

    # Qdrant Vector Database
    qdrant_host: str = Field(default="localhost", env="QDRANT_HOST")
    qdrant_port: int = Field(default=6333, env="QDRANT_PORT")
    qdrant_api_key: Optional[str] = Field(default=None, env="QDRANT_API_KEY")
    qdrant_collection_name: str = Field(
        default="speakhier_resumes", env="QDRANT_COLLECTION_NAME"
    )

    # Neo4j Graph Database
    neo4j_uri: str = Field(default="bolt://localhost:7687", env="NEO4J_URI")
    neo4j_user: str = Field(default="neo4j", env="NEO4J_USER")
    neo4j_password: str = Field(..., env="NEO4J_PASSWORD")

    # Mem0 Memory Layer
    mem0_api_key: Optional[str] = Field(default=None, env="MEM0_API_KEY")

    # Voice Services
    # Whisper STT
    whisper_model: str = Field(default="whisper-1", env="WHISPER_MODEL")
    whisper_language: str = Field(default="en", env="WHISPER_LANGUAGE")
    whisper_chunk_duration: int = Field(default=5, env="WHISPER_CHUNK_DURATION")  # seconds

    # ElevenLabs TTS
    elevenlabs_api_key: str = Field(..., env="ELEVENLABS_API_KEY")
    elevenlabs_voice_id: str = Field(
        default="21m00Tcm4TlvDq8ikWAM",  # Default: Rachel voice (neutral)
        env="ELEVENLABS_VOICE_ID"
    )
    elevenlabs_model: str = Field(
        default="eleven_turbo_v2",  # Fast, low-latency model
        env="ELEVENLABS_MODEL"
    )
    elevenlabs_stability: float = Field(default=0.5, env="ELEVENLABS_STABILITY")
    elevenlabs_similarity_boost: float = Field(default=0.75, env="ELEVENLABS_SIMILARITY_BOOST")
    elevenlabs_style: float = Field(default=0.0, env="ELEVENLABS_STYLE")
    elevenlabs_optimize_streaming_latency: int = Field(
        default=3,  # 0-4, higher = lower latency
        env="ELEVENLABS_OPTIMIZE_STREAMING_LATENCY"
    )

    # Voice Pipeline
    voice_enable_stt: bool = Field(default=True, env="VOICE_ENABLE_STT")
    voice_enable_tts: bool = Field(default=True, env="VOICE_ENABLE_TTS")
    voice_audio_sample_rate: int = Field(default=16000, env="VOICE_AUDIO_SAMPLE_RATE")
    voice_buffer_size: int = Field(default=4096, env="VOICE_BUFFER_SIZE")

    # PostgreSQL
    postgres_host: str = Field(default="localhost", env="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, env="POSTGRES_PORT")
    postgres_db: str = Field(default="speakhier", env="POSTGRES_DB")
    postgres_user: str = Field(default="postgres", env="POSTGRES_USER")
    postgres_password: str = Field(..., env="POSTGRES_PASSWORD")

    # Scoring Weights
    score_weight_technical: float = Field(default=0.40, env="SCORE_WEIGHT_TECHNICAL")
    score_weight_behavioral: float = Field(default=0.35, env="SCORE_WEIGHT_BEHAVIORAL")
    score_weight_communication: float = Field(default=0.25, env="SCORE_WEIGHT_COMMUNICATION")

    # Interview Configuration
    max_interview_questions: int = Field(default=15, env="MAX_INTERVIEW_QUESTIONS")
    question_difficulty_adaptation: bool = Field(
        default=True, env="QUESTION_DIFFICULTY_ADAPTATION"
    )
    enable_contradiction_detection: bool = Field(
        default=True, env="ENABLE_CONTRADICTION_DETECTION"
    )

    @validator("score_weight_technical", "score_weight_behavioral", "score_weight_communication")
    def validate_weight(cls, v):
        """Ensure weights are between 0 and 1."""
        if not 0 <= v <= 1:
            raise ValueError("Score weights must be between 0 and 1")
        return v

    @property
    def database_url(self) -> str:
        """Construct PostgreSQL database URL."""
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def weights_sum_valid(self) -> bool:
        """Check if scoring weights sum to approximately 1.0."""
        total = (
            self.score_weight_technical
            + self.score_weight_behavioral
            + self.score_weight_communication
        )
        return abs(total - 1.0) < 0.01

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """
    Cached settings instance.
    
    Using lru_cache ensures settings are loaded once and reused,
    improving performance and consistency across the application.
    """
    return Settings()
