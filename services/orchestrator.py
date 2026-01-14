"""
Interview Orchestrator

Coordinates all services to conduct end-to-end interviews.
This is the "glue" that connects:
- Resume parsing
- Vector storage
- Knowledge graph
- Context building
- Interview engine
- Memory layer
- Scoring engine

Design Philosophy:
- Single source of truth for interview state
- Manages service lifecycle
- Handles error recovery
- Ensures data consistency across systems
"""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from models.schemas import (
    InterviewAnswer,
    InterviewSession,
    InterviewStatus,
    InterviewTurn,
    ParsedResume,
)
from services.context_builder import ContextBuilder, get_context_builder
from services.interview_engine import AIInterviewEngine, get_interview_engine
from services.knowledge_graph import KnowledgeGraphService, get_graph_service
from services.memory_layer import MemoryService, get_memory_service
from services.resume_parser import ResumeParser, get_resume_parser
from services.scoring_engine import ScoringEngine, get_scoring_engine
from services.vector_store import VectorEmbeddingService, get_vector_service


class OrchestratorError(Exception):
    """Custom exception for orchestrator operations."""

    pass


class InterviewOrchestrator:
    """
    Orchestrates the complete interview workflow.
    
    Responsibilities:
    1. Initialize and manage all service dependencies
    2. Maintain interview session state
    3. Coordinate data flow between services
    4. Handle error recovery
    5. Ensure atomic operations where needed
    """

    def __init__(
        self,
        resume_parser: ResumeParser,
        vector_service: VectorEmbeddingService,
        graph_service: KnowledgeGraphService,
        memory_service: MemoryService,
        context_builder: ContextBuilder,
        interview_engine: AIInterviewEngine,
        scoring_engine: ScoringEngine,
    ):
        """Initialize orchestrator with all service dependencies."""
        self.resume_parser = resume_parser
        self.vector_service = vector_service
        self.graph_service = graph_service
        self.memory_service = memory_service
        self.context_builder = context_builder
        self.interview_engine = interview_engine
        self.scoring_engine = scoring_engine

        # In-memory storage for active sessions
        # Production would use Redis or similar
        self._sessions: Dict[str, InterviewSession] = {}
        self._parsed_resumes: Dict[str, ParsedResume] = {}
        self._final_scores: Dict[str, Any] = {}

    async def process_resume(
        self,
        file_content: bytes,
        filename: str,
        candidate_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Process uploaded resume through complete pipeline.
        
        Steps:
        1. Parse resume into structured data
        2. Store in vector database (chunk-level embeddings)
        3. Build knowledge graph
        4. Return session ID and summary
        
        Returns:
            Dictionary with session_id and processing stats
        """
        try:
            # Generate session ID
            session_id = str(uuid.uuid4())

            # Step 1: Parse resume
            parsed_resume = await self.resume_parser.parse_resume(
                file_content=file_content,
                filename=filename,
                session_id=session_id,
            )

            # Store parsed resume
            self._parsed_resumes[session_id] = parsed_resume

            # Step 2: Create vector embeddings and store
            vector_stats = await self.vector_service.embed_and_store_resume(parsed_resume)

            # Step 3: Build knowledge graph
            graph_stats = await self.graph_service.build_resume_graph(parsed_resume)

            # Return summary
            return {
                "session_id": session_id,
                "status": "success",
                "candidate_id": candidate_id,
                "stats": {
                    "skills_extracted": len(parsed_resume.skills),
                    "experience_entries": len(parsed_resume.experience),
                    "projects_extracted": len(parsed_resume.projects),
                    "education_entries": len(parsed_resume.education),
                    "vector_chunks_stored": sum(vector_stats.values()),
                    "graph_nodes_created": graph_stats["nodes_created"],
                    "graph_relationships_created": graph_stats["relationships_created"],
                },
                "parsed_data": {
                    "skills": [s.dict() for s in parsed_resume.skills[:10]],  # Sample
                    "experience_count": len(parsed_resume.experience),
                    "projects_count": len(parsed_resume.projects),
                },
            }

        except Exception as e:
            raise OrchestratorError(f"Resume processing failed: {str(e)}") from e

    async def start_interview(
        self,
        session_id: str,
        interview_type: str = "standard",
    ) -> Dict[str, Any]:
        """
        Start interview session and generate first question.
        
        Args:
            session_id: Session ID from resume processing
            interview_type: Type of interview (future: technical-only, behavioral-focus, etc.)
            
        Returns:
            First question and session info
        """
        try:
            # Validate session exists
            if session_id not in self._parsed_resumes:
                raise ValueError(f"Invalid session_id: {session_id}. Upload resume first.")

            # Create interview session
            session = InterviewSession(
                session_id=session_id,
                status=InterviewStatus.IN_PROGRESS,
                turns=[],
                started_at=datetime.utcnow(),
            )

            self._sessions[session_id] = session

            # Generate first question (technical)
            first_question = await self.interview_engine.generate_next_question(
                session_id=session_id,
                turn_number=1,
                category="technical",  # Start with technical
            )

            # Create first turn
            first_turn = InterviewTurn(
                turn_number=1,
                question=first_question,
                answer=None,
            )

            session.turns.append(first_turn)

            return {
                "session_id": session_id,
                "status": "started",
                "question": first_question.dict(),
                "turn_number": 1,
                "max_questions": 15,  # From config
            }

        except Exception as e:
            raise OrchestratorError(f"Failed to start interview: {str(e)}") from e

    async def submit_answer(
        self,
        session_id: str,
        question_id: str,
        answer_text: str,
    ) -> Dict[str, Any]:
        """
        Submit answer and get next question.
        
        Workflow:
        1. Validate session and question
        2. Store answer
        3. Analyze answer (quality, contradictions)
        4. Update memory with insights
        5. Determine if follow-up needed or new question
        6. Generate next question
        7. Return next question or completion signal
        """
        try:
            # Validate session
            if session_id not in self._sessions:
                raise ValueError(f"Invalid session_id: {session_id}")

            session = self._sessions[session_id]

            # Find the turn for this question
            current_turn = None
            for turn in session.turns:
                if turn.question.question_id == question_id:
                    current_turn = turn
                    break

            if not current_turn:
                raise ValueError(f"Invalid question_id: {question_id}")

            # Create answer
            answer = InterviewAnswer(
                question_id=question_id,
                answer_text=answer_text,
                timestamp=datetime.utcnow(),
            )

            current_turn.answer = answer

            # Analyze answer
            analysis = await self.interview_engine.analyze_answer(
                session_id=session_id,
                question=current_turn.question,
                answer=answer,
            )

            # Check if interview should continue
            turn_count = len(session.turns)
            max_questions = 15  # From config

            if turn_count >= max_questions:
                # Interview complete
                session.status = InterviewStatus.COMPLETED
                session.completed_at = datetime.utcnow()

                return {
                    "session_id": session_id,
                    "interview_complete": True,
                    "total_questions": turn_count,
                    "message": "Interview completed. Call /interview/complete to get final score.",
                }

            # Determine next question category
            next_category = self._determine_next_category(session.turns)

            # Generate next question
            next_question = await self.interview_engine.generate_next_question(
                session_id=session_id,
                turn_number=turn_count + 1,
                category=next_category,
                previous_answer=answer if analysis.get("needs_followup") else None,
            )

            # Create next turn
            next_turn = InterviewTurn(
                turn_number=turn_count + 1,
                question=next_question,
                answer=None,
            )

            session.turns.append(next_turn)

            return {
                "session_id": session_id,
                "interview_complete": False,
                "question": next_question.dict(),
                "turn_number": turn_count + 1,
                "remaining_questions": max_questions - (turn_count + 1),
            }

        except Exception as e:
            raise OrchestratorError(f"Failed to submit answer: {str(e)}") from e

    def _determine_next_category(self, turns: List[InterviewTurn]) -> str:
        """
        Determine next question category based on interview balance.
        
        Strategy:
        - Alternate between technical, behavioral, and communication
        - Ensure balanced coverage
        """
        # Count categories so far
        category_counts = {"technical": 0, "behavioral": 0, "communication": 0}

        for turn in turns:
            category = turn.question.category
            category_counts[category] = category_counts.get(category, 0) + 1

        # Find least covered category
        min_category = min(category_counts, key=category_counts.get)

        return min_category

    async def complete_interview(self, session_id: str) -> Dict[str, Any]:
        """
        Complete interview and generate final score.
        
        Returns comprehensive scoring and recommendation.
        """
        try:
            # Validate session
            if session_id not in self._sessions:
                raise ValueError(f"Invalid session_id: {session_id}")

            session = self._sessions[session_id]

            # Mark as completed
            if session.status != InterviewStatus.COMPLETED:
                session.status = InterviewStatus.COMPLETED
                session.completed_at = datetime.utcnow()

            # Generate final score
            final_score = await self.scoring_engine.score_interview(session)

            # Store score
            self._final_scores[session_id] = final_score

            return {
                "session_id": session_id,
                "status": "completed",
                "final_score": final_score.dict(),
                "interview_summary": {
                    "total_questions": len(session.turns),
                    "duration_minutes": (
                        (session.completed_at - session.started_at).total_seconds() / 60
                        if session.completed_at and session.started_at
                        else 0
                    ),
                },
            }

        except Exception as e:
            raise OrchestratorError(f"Failed to complete interview: {str(e)}") from e

    async def get_interview_status(self, session_id: str) -> Dict[str, Any]:
        """Get current interview status and progress."""
        if session_id not in self._sessions:
            raise ValueError(f"Invalid session_id: {session_id}")

        session = self._sessions[session_id]

        return {
            "session_id": session_id,
            "status": session.status.value,
            "turns_completed": len([t for t in session.turns if t.answer is not None]),
            "total_turns": len(session.turns),
            "started_at": session.started_at.isoformat() if session.started_at else None,
            "completed_at": session.completed_at.isoformat() if session.completed_at else None,
        }

    async def get_final_score(self, session_id: str) -> Dict[str, Any]:
        """Get final score (must be completed first)."""
        if session_id not in self._final_scores:
            raise ValueError(f"No score available for session {session_id}. Complete interview first.")

        return self._final_scores[session_id].dict()

    async def cleanup(self):
        """Cleanup resources on shutdown."""
        # Close graph database connection
        await self.graph_service.close()


# ============================================================================
# FACTORY FUNCTION
# ============================================================================


async def get_orchestrator() -> InterviewOrchestrator:
    """
    Factory function to initialize orchestrator with all dependencies.
    
    This function handles:
    1. Service initialization
    2. Dependency injection
    3. Resource setup (DB connections, etc.)
    """
    # Initialize services
    resume_parser = get_resume_parser()
    vector_service = await get_vector_service()
    graph_service = await get_graph_service()
    memory_service = get_memory_service()

    # Initialize context builder with dependencies
    context_builder = get_context_builder(
        vector_service=vector_service,
        graph_service=graph_service,
        memory_service=memory_service,
    )

    # Initialize interview engine
    interview_engine = get_interview_engine(
        context_builder=context_builder,
        memory_service=memory_service,
    )

    # Initialize scoring engine
    scoring_engine = get_scoring_engine(memory_service=memory_service)

    # Create orchestrator
    orchestrator = InterviewOrchestrator(
        resume_parser=resume_parser,
        vector_service=vector_service,
        graph_service=graph_service,
        memory_service=memory_service,
        context_builder=context_builder,
        interview_engine=interview_engine,
        scoring_engine=scoring_engine,
    )

    return orchestrator
