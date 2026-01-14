"""
Test configuration and fixtures.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock


@pytest.fixture
def mock_settings():
    """Mock settings for testing."""
    from config.settings import Settings

    return Settings(
        openai_api_key="test_key",
        neo4j_password="test_password",
        postgres_password="test_password",
    )


@pytest.fixture
def sample_parsed_resume():
    """Sample parsed resume for testing."""
    from models.schemas import ParsedResume, Skill, Experience, Project, Education

    return ParsedResume(
        session_id="test-session-123",
        raw_text="Sample resume text...",
        skills=[
            Skill(name="Python", category="programming_language", confidence=0.9),
            Skill(name="Docker", category="framework_tool", confidence=0.85),
        ],
        experience=[
            Experience(
                company="Tech Corp",
                role="Senior Engineer",
                duration="2020-2023",
                responsibilities=["Built microservices", "Led team of 5"],
                achievements=[],
                skills_used=["Python", "Docker"],
            )
        ],
        projects=[
            Project(
                name="Payment System",
                description="Built scalable payment processing system",
                technologies=["Python", "PostgreSQL"],
                outcomes=["Processed $1M+ transactions"],
            )
        ],
        education=[
            Education(
                institution="State University",
                degree="B.S. Computer Science",
                graduation_year=2018,
            )
        ],
    )


@pytest.fixture
def sample_interview_session():
    """Sample interview session for testing."""
    from models.schemas import InterviewSession, InterviewStatus

    return InterviewSession(
        session_id="test-session-123",
        status=InterviewStatus.IN_PROGRESS,
        turns=[],
    )
