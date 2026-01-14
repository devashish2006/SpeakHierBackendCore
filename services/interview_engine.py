"""
MODULE 5: AI Interview Engine

Responsibilities:
- Generate adaptive interview questions
- Conduct real-time interview with follow-ups
- Cross-check resume claims
- Maintain interview flow and context

Design Philosophy:
- No generic questions - all questions grounded in resume
- Dynamic difficulty adaptation
- Follow-ups reference candidate's own answers
- LLM is guide, not decision-maker
"""

import uuid
from typing import Any, Dict, List, Optional, Tuple

from langchain.chains import LLMChain
from langchain.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from config.settings import get_settings
from models.schemas import (
    InterviewAnswer,
    InterviewContext,
    InterviewQuestion,
    QuestionDifficulty,
)
from services.context_builder import ContextBuilder
from services.memory_layer import MemoryService


class InterviewEngineError(Exception):
    """Custom exception for interview engine operations."""

    pass


class AIInterviewEngine:
    """
    Conducts adaptive AI-powered interviews.
    
    Key Design Decisions:
    1. Context-driven: Questions always reference resume context
    2. Adaptive difficulty: Adjusts based on candidate responses
    3. Follow-up capable: Can drill deeper when needed
    4. Explainable: Every question includes rationale
    """

    # Question templates by category
    QUESTION_TEMPLATES = {
        "technical": """
Based on the candidate's resume showing:
{context}

Generate a {difficulty} technical question that:
1. Directly references their claimed experience
2. Tests depth of understanding, not memorization
3. Can be answered in 2-3 minutes
4. Enables follow-up questions

Constraints:
{constraints}

Return ONLY the question text, no preamble.
""",
        "behavioral": """
Based on the candidate's resume showing:
{context}

Generate a {difficulty} behavioral question using STAR framework that:
1. References a specific project or experience from their resume
2. Explores decision-making and ownership
3. Can reveal accountability and learning mindset
4. Enables follow-up on specifics

Constraints:
{constraints}

Return ONLY the question text, no preamble.
""",
        "communication": """
Based on the candidate's resume showing:
{context}

Generate a question that tests communication skills by:
1. Asking them to explain a complex topic from their experience
2. Requiring clear structure in their answer
3. Testing ability to adapt explanation for different audiences

Constraints:
{constraints}

Return ONLY the question text, no preamble.
""",
    }

    def __init__(
        self,
        context_builder: ContextBuilder,
        memory_service: MemoryService,
    ):
        """Initialize interview engine with dependencies."""
        self.settings = get_settings()
        self.context_builder = context_builder
        self.memory_service = memory_service

        # Initialize LLM
        self.llm = ChatOpenAI(
            model=self.settings.openai_model,
            temperature=0.7,  # Some creativity for diverse questions
            openai_api_key=self.settings.openai_api_key,
        )

    async def generate_next_question(
        self,
        session_id: str,
        turn_number: int,
        category: str,
        previous_answer: Optional[InterviewAnswer] = None,
    ) -> InterviewQuestion:
        """
        Generate the next interview question.
        
        Args:
            session_id: Interview session
            turn_number: Current turn number
            category: Question category (technical/behavioral/communication)
            previous_answer: Previous answer if this is a follow-up
            
        Returns:
            InterviewQuestion with context and rationale
        """
        try:
            # Determine difficulty based on turn number and settings
            difficulty = self._determine_difficulty(turn_number)

            # Build question intent
            question_intent = self._build_question_intent(
                category, turn_number, previous_answer
            )

            # Build context from multiple sources
            context = await self.context_builder.build_context_for_question(
                session_id=session_id,
                turn_number=turn_number,
                question_intent=question_intent,
            )

            # Generate question using LLM
            question_text = await self._generate_question_with_llm(
                category=category,
                difficulty=difficulty,
                context=context,
            )

            # Build rationale
            rationale = self._build_question_rationale(
                category, difficulty, context, previous_answer
            )

            # Record in memory that this topic is being covered
            await self._record_question_in_memory(session_id, category, question_text)

            return InterviewQuestion(
                question_id=str(uuid.uuid4()),
                question_text=question_text,
                difficulty=difficulty,
                category=category,
                context_used=[ctx.source_type for ctx in context.vector_contexts[:3]],
                rationale=rationale,
            )

        except Exception as e:
            raise InterviewEngineError(f"Failed to generate question: {str(e)}") from e

    def _determine_difficulty(self, turn_number: int) -> QuestionDifficulty:
        """
        Determine question difficulty based on interview progress.
        
        Strategy:
        - Turns 1-3: Basic (establish baseline)
        - Turns 4-8: Intermediate (core competency)
        - Turns 9-12: Advanced (depth testing)
        - Turns 13+: Expert (edge cases, architecture)
        """
        if not self.settings.question_difficulty_adaptation:
            return QuestionDifficulty.INTERMEDIATE

        if turn_number <= 3:
            return QuestionDifficulty.BASIC
        elif turn_number <= 8:
            return QuestionDifficulty.INTERMEDIATE
        elif turn_number <= 12:
            return QuestionDifficulty.ADVANCED
        else:
            return QuestionDifficulty.EXPERT

    def _build_question_intent(
        self,
        category: str,
        turn_number: int,
        previous_answer: Optional[InterviewAnswer],
    ) -> str:
        """Build the intent/focus for the question."""
        if previous_answer and turn_number > 1:
            # Follow-up question
            return f"Follow-up on previous {category} question to explore depth"
        else:
            # New question
            return f"Explore candidate's {category} capabilities"

    async def _generate_question_with_llm(
        self,
        category: str,
        difficulty: QuestionDifficulty,
        context: InterviewContext,
    ) -> str:
        """
        Use LLM to generate question based on context.
        
        This is where the "magic" happens - but it's constrained by:
        1. Explicit templates
        2. Resume context
        3. Constraints from memory
        """
        # Format context for prompt
        context_text = self._format_context_for_prompt(context)
        constraints_text = "\n".join([f"- {c}" for c in context.constraints])

        # Get template
        template = self.QUESTION_TEMPLATES.get(category, self.QUESTION_TEMPLATES["technical"])

        # Fill template
        prompt = template.format(
            context=context_text,
            difficulty=difficulty.value,
            constraints=constraints_text or "None",
        )

        # Generate question
        response = await self.llm.ainvoke(prompt)

        question_text = response.content.strip()

        # Validate question is not generic
        if self._is_generic_question(question_text):
            # Retry with stronger constraint
            prompt += "\n\nIMPORTANT: Question must reference specific items from the resume context above."
            response = await self.llm.ainvoke(prompt)
            question_text = response.content.strip()

        return question_text

    def _format_context_for_prompt(self, context: InterviewContext) -> str:
        """Format context sources into readable text for LLM."""
        context_parts = []

        # Vector contexts (resume chunks)
        if context.vector_contexts:
            context_parts.append("Resume Content:")
            for ctx in context.vector_contexts[:3]:  # Top 3
                context_parts.append(f"- {ctx.content}")

        # Graph contexts (relationships)
        if context.graph_contexts:
            context_parts.append("\nRelated Information:")
            for ctx in context.graph_contexts:
                context_parts.append(f"- {ctx.content}")

        # Memory contexts (patterns detected)
        if context.memory_contexts:
            context_parts.append("\nInterview Insights:")
            for ctx in context.memory_contexts[:2]:  # Top 2
                context_parts.append(f"- {ctx.content}")

        return "\n".join(context_parts) if context_parts else "No specific context available"

    def _is_generic_question(self, question: str) -> bool:
        """
        Check if question is too generic (doesn't reference resume).
        
        Generic patterns to avoid:
        - "Tell me about yourself"
        - "What are your strengths?"
        - "Where do you see yourself in 5 years?"
        """
        generic_patterns = [
            "tell me about yourself",
            "what are your strengths",
            "what are your weaknesses",
            "where do you see yourself",
            "why should we hire you",
            "what is your greatest",
        ]

        question_lower = question.lower()
        return any(pattern in question_lower for pattern in generic_patterns)

    def _build_question_rationale(
        self,
        category: str,
        difficulty: QuestionDifficulty,
        context: InterviewContext,
        previous_answer: Optional[InterviewAnswer],
    ) -> str:
        """
        Build explanation for why this question was asked.
        
        Rationale is critical for explainability and auditability.
        """
        rationale_parts = [
            f"Category: {category}",
            f"Difficulty: {difficulty.value}",
        ]

        if previous_answer:
            rationale_parts.append("Follow-up to explore depth of previous answer")

        if context.vector_contexts:
            rationale_parts.append(
                f"Based on resume content from: {context.vector_contexts[0].metadata.get('section_type', 'resume')}"
            )

        if context.graph_contexts:
            rationale_parts.append("Leverages knowledge graph relationships")

        if context.memory_contexts:
            rationale_parts.append("Informed by previous interview patterns")

        return "; ".join(rationale_parts)

    async def _record_question_in_memory(
        self, session_id: str, category: str, question_text: str
    ) -> None:
        """Record that a topic/category was covered."""
        await self.memory_service.store_insight(
            session_id=session_id,
            insight_type="topic_covered",
            content=f"Asked {category} question: {question_text[:50]}...",
            metadata={"topic": category, "question_preview": question_text[:100]},
        )

    async def analyze_answer(
        self,
        session_id: str,
        question: InterviewQuestion,
        answer: InterviewAnswer,
    ) -> Dict[str, Any]:
        """
        Analyze candidate's answer for insights.
        
        Extracts:
        - Quality indicators (clarity, depth, confidence)
        - Potential contradictions
        - Areas needing follow-up
        
        Returns analysis that feeds into memory and scoring.
        """
        try:
            # Use LLM to analyze answer quality
            analysis_prompt = f"""
Analyze this interview answer for quality and insights:

Question: {question.question_text}
Category: {question.category}
Difficulty: {question.difficulty.value}

Answer: {answer.answer_text}

Provide analysis on:
1. Clarity (1-10)
2. Depth (1-10)
3. Confidence level (high/medium/low)
4. Contradictions detected (if any)
5. Suggests follow-up (yes/no with reason)

Return as structured text.
"""

            response = await self.llm.ainvoke(analysis_prompt)
            analysis_text = response.content

            # Parse analysis (simplified - production would use structured output)
            analysis = {
                "raw_analysis": analysis_text,
                "needs_followup": "yes" in analysis_text.lower() and "follow" in analysis_text.lower(),
                "quality_indicators": self._extract_quality_scores(analysis_text),
            }

            # Store insights in memory
            await self._store_answer_insights(session_id, question, answer, analysis)

            return analysis

        except Exception as e:
            # Analysis failure shouldn't block interview
            return {"error": str(e), "needs_followup": False}

    def _extract_quality_scores(self, analysis_text: str) -> Dict[str, Any]:
        """Extract quality scores from LLM analysis."""
        # Simplified extraction - production would use structured output
        return {
            "clarity_estimated": 7.0,  # Would parse from analysis
            "depth_estimated": 7.0,
            "confidence": "medium",
        }

    async def _store_answer_insights(
        self,
        session_id: str,
        question: InterviewQuestion,
        answer: InterviewAnswer,
        analysis: Dict[str, Any],
    ) -> None:
        """Store answer analysis insights in memory."""
        # Store quality insight
        quality = analysis.get("quality_indicators", {})
        await self.memory_service.store_insight(
            session_id=session_id,
            insight_type="answer_quality",
            content=f"{question.category} answer quality: clarity={quality.get('clarity_estimated', 0)}, depth={quality.get('depth_estimated', 0)}",
            metadata={
                "question_id": question.question_id,
                "category": question.category,
                "quality": quality,
            },
        )

        # Detect hesitation (simple heuristic)
        if len(answer.answer_text) < 100 or "I don't" in answer.answer_text:
            await self.memory_service.store_insight(
                session_id=session_id,
                insight_type="hesitation",
                content=f"Possible hesitation on {question.category} question",
                metadata={"question_id": question.question_id, "category": question.category},
            )


# ============================================================================
# FACTORY FUNCTION
# ============================================================================


def get_interview_engine(
    context_builder: ContextBuilder,
    memory_service: MemoryService,
) -> AIInterviewEngine:
    """Factory function to get interview engine with dependencies."""
    return AIInterviewEngine(
        context_builder=context_builder,
        memory_service=memory_service,
    )
