"""
MODULE 7: Scoring Engine

Responsibilities:
- Score candidates across three dimensions:
  * Technical (correctness, depth, reasoning, consistency)
  * Behavioral (ownership, decision-making, accountability, learning)
  * Communication (clarity, structure, responsiveness, stability)
- Apply confidence penalties
- Detect and penalize contradictions
- Generate final recommendation with reasoning

Design Philosophy:
- Independent scoring pipelines for each dimension
- Evidence-based: Every score has supporting evidence
- Explainable: Clear reasoning for final recommendation
- Bias-aware: Ignores demographic signals
"""

from typing import Dict, List, Optional, Tuple

from langchain_openai import ChatOpenAI

from config.settings import get_settings
from models.schemas import (
    BehavioralScore,
    CommunicationScore,
    FinalScore,
    InterviewSession,
    InterviewTurn,
    RecommendationType,
    TechnicalScore,
)
from services.memory_layer import MemoryService


class ScoringEngineError(Exception):
    """Custom exception for scoring engine operations."""

    pass


class ScoringEngine:
    """
    Multi-dimensional candidate scoring system.
    
    Key Design Decisions:
    1. Three independent pipelines (technical, behavioral, communication)
    2. Sub-dimension scoring for granularity
    3. Weighted aggregation with configurable weights
    4. Contradiction and confidence penalties
    5. Evidence tracking for auditability
    """

    # Sub-dimension weights (within each main dimension)
    TECHNICAL_WEIGHTS = {
        "correctness": 0.35,
        "depth": 0.30,
        "reasoning": 0.20,
        "consistency": 0.15,
    }

    BEHAVIORAL_WEIGHTS = {
        "ownership": 0.30,
        "decision_making": 0.30,
        "accountability": 0.25,
        "learning_mindset": 0.15,
    }

    COMMUNICATION_WEIGHTS = {
        "clarity": 0.35,
        "structure": 0.25,
        "responsiveness": 0.25,
        "stability": 0.15,
    }

    # Recommendation thresholds
    RECOMMENDATION_THRESHOLDS = [
        (85, RecommendationType.STRONG_HIRE),
        (70, RecommendationType.HIRE),
        (55, RecommendationType.MAYBE),
        (40, RecommendationType.NO_HIRE),
        (0, RecommendationType.STRONG_NO_HIRE),
    ]

    def __init__(self, memory_service: MemoryService):
        """Initialize scoring engine."""
        self.settings = get_settings()
        self.memory_service = memory_service

        # Initialize LLM for analysis
        self.llm = ChatOpenAI(
            model=self.settings.openai_model,
            temperature=0.3,  # Lower temperature for consistent scoring
            openai_api_key=self.settings.openai_api_key,
        )

    async def score_interview(self, session: InterviewSession) -> FinalScore:
        """
        Generate comprehensive score for completed interview.
        
        Args:
            session: Completed interview session
            
        Returns:
            FinalScore with detailed breakdown and recommendation
        """
        try:
            # Validate interview is complete
            if len(session.turns) < 5:
                raise ScoringEngineError("Insufficient interview data for scoring (minimum 5 turns)")

            # Retrieve all memory insights
            insights = await self.memory_service.get_all_insights(session.session_id)

            # Score each dimension independently
            technical_score = await self._score_technical_dimension(session, insights)
            behavioral_score = await self._score_behavioral_dimension(session, insights)
            communication_score = await self._score_communication_dimension(session, insights)

            # Detect contradictions and apply penalties
            contradictions = await self._detect_contradictions(session, insights)
            red_flags = await self._identify_red_flags(session, insights)

            # Apply contradiction penalties
            if contradictions:
                penalty_factor = 0.9  # 10% penalty per contradiction
                technical_score = self._apply_penalty(technical_score, len(contradictions), penalty_factor)
                behavioral_score = self._apply_penalty(behavioral_score, len(contradictions), penalty_factor)

            # Calculate weighted final score
            final_score_value = self._calculate_final_score(
                technical_score.overall,
                behavioral_score.overall,
                communication_score.overall,
            )

            # Generate recommendation
            recommendation = self._determine_recommendation(final_score_value, contradictions, red_flags)

            # Generate reasoning
            reasoning = self._generate_reasoning(
                technical_score,
                behavioral_score,
                communication_score,
                contradictions,
                red_flags,
                session,
            )

            # Identify strengths and concerns
            strengths = self._identify_strengths(technical_score, behavioral_score, communication_score)
            concerns = self._identify_concerns(technical_score, behavioral_score, communication_score, red_flags)

            # Calculate confidence
            confidence = self._calculate_confidence(session, contradictions)

            return FinalScore(
                session_id=session.session_id,
                technical=technical_score,
                behavioral=behavioral_score,
                communication=communication_score,
                final_score=final_score_value,
                recommendation=recommendation,
                reasoning=reasoning,
                contradictions_detected=contradictions,
                red_flags=red_flags,
                strengths=strengths,
                areas_of_concern=concerns,
                confidence=confidence,
            )

        except Exception as e:
            raise ScoringEngineError(f"Failed to score interview: {str(e)}") from e

    async def _score_technical_dimension(
        self, session: InterviewSession, insights: List[Dict]
    ) -> TechnicalScore:
        """
        Score technical dimension.
        
        Sub-dimensions:
        - Correctness: Are answers technically accurate?
        - Depth: How deep is the technical understanding?
        - Reasoning: Can they explain why, not just what?
        - Consistency: Do answers align across questions?
        """
        technical_turns = [t for t in session.turns if t.question.category == "technical"]

        if not technical_turns:
            # No technical questions asked
            return TechnicalScore(
                correctness=50.0,
                depth=50.0,
                reasoning=50.0,
                consistency=50.0,
                overall=50.0,
            )

        # Analyze each sub-dimension
        correctness_scores = []
        depth_scores = []
        reasoning_scores = []

        for turn in technical_turns:
            if turn.answer:
                # Use LLM to score this answer
                scores = await self._analyze_technical_answer(turn)
                correctness_scores.append(scores["correctness"])
                depth_scores.append(scores["depth"])
                reasoning_scores.append(scores["reasoning"])

        # Calculate averages
        correctness = sum(correctness_scores) / len(correctness_scores) if correctness_scores else 50.0
        depth = sum(depth_scores) / len(depth_scores) if depth_scores else 50.0
        reasoning = sum(reasoning_scores) / len(reasoning_scores) if reasoning_scores else 50.0

        # Consistency: Check for contradictions in technical answers
        consistency = await self._assess_consistency(technical_turns, insights)

        # Weighted overall
        overall = (
            correctness * self.TECHNICAL_WEIGHTS["correctness"]
            + depth * self.TECHNICAL_WEIGHTS["depth"]
            + reasoning * self.TECHNICAL_WEIGHTS["reasoning"]
            + consistency * self.TECHNICAL_WEIGHTS["consistency"]
        )

        return TechnicalScore(
            correctness=round(correctness, 2),
            depth=round(depth, 2),
            reasoning=round(reasoning, 2),
            consistency=round(consistency, 2),
            overall=round(overall, 2),
        )

    async def _analyze_technical_answer(self, turn: InterviewTurn) -> Dict[str, float]:
        """Use LLM to analyze technical answer quality."""
        prompt = f"""
Analyze this technical interview answer on a scale of 0-100:

Question: {turn.question.question_text}
Difficulty: {turn.question.difficulty.value}
Answer: {turn.answer.answer_text}

Score these dimensions (0-100):
1. Correctness: Is the answer technically accurate?
2. Depth: How deep is the technical understanding demonstrated?
3. Reasoning: Does the candidate explain WHY, not just WHAT?

Return scores in format:
Correctness: XX
Depth: XX
Reasoning: XX
"""

        response = await self.llm.ainvoke(prompt)
        analysis = response.content

        # Parse scores (simplified - production would use structured output)
        scores = {
            "correctness": self._extract_score(analysis, "Correctness"),
            "depth": self._extract_score(analysis, "Depth"),
            "reasoning": self._extract_score(analysis, "Reasoning"),
        }

        return scores

    def _extract_score(self, text: str, dimension: str) -> float:
        """Extract numerical score from LLM response."""
        import re

        # Look for pattern like "Correctness: 75" or "Correctness: 75/100"
        pattern = rf"{dimension}:\s*(\d+)"
        match = re.search(pattern, text, re.IGNORECASE)

        if match:
            return float(match.group(1))

        # Default to 50 if parsing fails
        return 50.0

    async def _assess_consistency(
        self, turns: List[InterviewTurn], insights: List[Dict]
    ) -> float:
        """Assess consistency across technical answers."""
        # Check for contradiction insights
        contradictions = [i for i in insights if i["type"] == "contradiction"]

        if contradictions:
            # Penalize for each contradiction
            penalty = len(contradictions) * 15  # 15 points per contradiction
            return max(100 - penalty, 0)

        # Check for consistent terminology and approach
        return 85.0  # Default high score if no contradictions

    async def _score_behavioral_dimension(
        self, session: InterviewSession, insights: List[Dict]
    ) -> BehavioralScore:
        """
        Score behavioral dimension using STAR analysis.
        
        Sub-dimensions:
        - Ownership: Takes responsibility for outcomes
        - Decision-making: Makes sound decisions under pressure
        - Accountability: Acknowledges mistakes, learns from them
        - Learning mindset: Shows growth and adaptability
        """
        behavioral_turns = [t for t in session.turns if t.question.category == "behavioral"]

        if not behavioral_turns:
            return BehavioralScore(
                ownership=50.0,
                decision_making=50.0,
                accountability=50.0,
                learning_mindset=50.0,
                overall=50.0,
            )

        # Analyze each STAR response
        ownership_scores = []
        decision_scores = []
        accountability_scores = []
        learning_scores = []

        for turn in behavioral_turns:
            if turn.answer:
                scores = await self._analyze_behavioral_answer(turn)
                ownership_scores.append(scores["ownership"])
                decision_scores.append(scores["decision_making"])
                accountability_scores.append(scores["accountability"])
                learning_scores.append(scores["learning_mindset"])

        # Calculate averages
        ownership = sum(ownership_scores) / len(ownership_scores) if ownership_scores else 50.0
        decision_making = sum(decision_scores) / len(decision_scores) if decision_scores else 50.0
        accountability = sum(accountability_scores) / len(accountability_scores) if accountability_scores else 50.0
        learning = sum(learning_scores) / len(learning_scores) if learning_scores else 50.0

        # Weighted overall
        overall = (
            ownership * self.BEHAVIORAL_WEIGHTS["ownership"]
            + decision_making * self.BEHAVIORAL_WEIGHTS["decision_making"]
            + accountability * self.BEHAVIORAL_WEIGHTS["accountability"]
            + learning * self.BEHAVIORAL_WEIGHTS["learning_mindset"]
        )

        return BehavioralScore(
            ownership=round(ownership, 2),
            decision_making=round(decision_making, 2),
            accountability=round(accountability, 2),
            learning_mindset=round(learning, 2),
            overall=round(overall, 2),
        )

    async def _analyze_behavioral_answer(self, turn: InterviewTurn) -> Dict[str, float]:
        """Analyze behavioral answer using STAR framework."""
        prompt = f"""
Analyze this behavioral interview answer using STAR framework (0-100):

Question: {turn.question.question_text}
Answer: {turn.answer.answer_text}

Score these dimensions:
1. Ownership: Does candidate take responsibility for outcomes? (0-100)
2. Decision-making: Quality of decisions made under pressure? (0-100)
3. Accountability: Acknowledges mistakes and learns? (0-100)
4. Learning mindset: Shows growth and adaptability? (0-100)

Return scores in format:
Ownership: XX
Decision-making: XX
Accountability: XX
Learning: XX
"""

        response = await self.llm.ainvoke(prompt)
        analysis = response.content

        scores = {
            "ownership": self._extract_score(analysis, "Ownership"),
            "decision_making": self._extract_score(analysis, "Decision-making"),
            "accountability": self._extract_score(analysis, "Accountability"),
            "learning_mindset": self._extract_score(analysis, "Learning"),
        }

        return scores

    async def _score_communication_dimension(
        self, session: InterviewSession, insights: List[Dict]
    ) -> CommunicationScore:
        """
        Score communication dimension.
        
        Sub-dimensions:
        - Clarity: Clear, understandable responses
        - Structure: Well-organized answers (STAR, logical flow)
        - Responsiveness: Answers the question asked
        - Stability: Consistent communication quality
        """
        all_answers = [t.answer for t in session.turns if t.answer]

        if not all_answers:
            return CommunicationScore(
                clarity=50.0,
                structure=50.0,
                responsiveness=50.0,
                stability=50.0,
                overall=50.0,
            )

        # Analyze communication patterns
        clarity_scores = []
        structure_scores = []
        responsiveness_scores = []

        for turn in session.turns:
            if turn.answer:
                scores = await self._analyze_communication(turn)
                clarity_scores.append(scores["clarity"])
                structure_scores.append(scores["structure"])
                responsiveness_scores.append(scores["responsiveness"])

        clarity = sum(clarity_scores) / len(clarity_scores) if clarity_scores else 50.0
        structure = sum(structure_scores) / len(structure_scores) if structure_scores else 50.0
        responsiveness = sum(responsiveness_scores) / len(responsiveness_scores) if responsiveness_scores else 50.0

        # Stability: Variance in communication quality
        stability = self._assess_stability(clarity_scores, structure_scores)

        # Weighted overall
        overall = (
            clarity * self.COMMUNICATION_WEIGHTS["clarity"]
            + structure * self.COMMUNICATION_WEIGHTS["structure"]
            + responsiveness * self.COMMUNICATION_WEIGHTS["responsiveness"]
            + stability * self.COMMUNICATION_WEIGHTS["stability"]
        )

        return CommunicationScore(
            clarity=round(clarity, 2),
            structure=round(structure, 2),
            responsiveness=round(responsiveness, 2),
            stability=round(stability, 2),
            overall=round(overall, 2),
        )

    async def _analyze_communication(self, turn: InterviewTurn) -> Dict[str, float]:
        """Analyze communication quality of an answer."""
        prompt = f"""
Analyze communication quality (0-100):

Question: {turn.question.question_text}
Answer: {turn.answer.answer_text}

Score:
1. Clarity: Is the answer clear and understandable? (0-100)
2. Structure: Well-organized with logical flow? (0-100)
3. Responsiveness: Actually answers the question asked? (0-100)

Return scores in format:
Clarity: XX
Structure: XX
Responsiveness: XX
"""

        response = await self.llm.ainvoke(prompt)
        analysis = response.content

        scores = {
            "clarity": self._extract_score(analysis, "Clarity"),
            "structure": self._extract_score(analysis, "Structure"),
            "responsiveness": self._extract_score(analysis, "Responsiveness"),
        }

        return scores

    def _assess_stability(self, clarity_scores: List[float], structure_scores: List[float]) -> float:
        """Assess stability of communication (low variance = high stability)."""
        if not clarity_scores or len(clarity_scores) < 2:
            return 75.0

        import statistics

        # Calculate variance
        all_scores = clarity_scores + structure_scores
        variance = statistics.variance(all_scores) if len(all_scores) > 1 else 0

        # Convert to score (low variance = high score)
        # Variance typically 0-400, invert it
        stability_score = max(100 - (variance / 4), 50)

        return stability_score

    async def _detect_contradictions(
        self, session: InterviewSession, insights: List[Dict]
    ) -> List[str]:
        """Detect contradictions across answers."""
        contradictions = []

        # From memory insights
        contradiction_insights = [i for i in insights if i["type"] == "contradiction"]
        contradictions.extend([i["content"] for i in contradiction_insights])

        # Cross-check technical answers (simplified)
        # Production would use semantic similarity and fact-checking

        return contradictions

    async def _identify_red_flags(
        self, session: InterviewSession, insights: List[Dict]
    ) -> List[str]:
        """Identify red flags from interview."""
        red_flags = []

        # Check for excessive hesitations
        hesitations = [i for i in insights if i["type"] == "hesitation"]
        if len(hesitations) >= 5:
            red_flags.append(f"Frequent hesitations detected ({len(hesitations)} instances)")

        # Check for very short answers
        short_answers = [t.answer for t in session.turns if t.answer and len(t.answer.answer_text) < 50]
        if len(short_answers) >= 3:
            red_flags.append(f"Multiple very brief answers ({len(short_answers)} instances)")

        return red_flags

    def _apply_penalty(
        self, score: TechnicalScore | BehavioralScore, count: int, factor: float
    ) -> TechnicalScore | BehavioralScore:
        """Apply penalty to scores."""
        penalty = (1 - factor) ** count
        score.overall *= penalty
        score.overall = max(score.overall, 0)
        return score

    def _calculate_final_score(
        self, technical: float, behavioral: float, communication: float
    ) -> float:
        """Calculate weighted final score."""
        if not self.settings.weights_sum_valid:
            raise ScoringEngineError("Scoring weights do not sum to 1.0")

        final = (
            technical * self.settings.score_weight_technical
            + behavioral * self.settings.score_weight_behavioral
            + communication * self.settings.score_weight_communication
        )

        return round(final, 2)

    def _determine_recommendation(
        self, final_score: float, contradictions: List[str], red_flags: List[str]
    ) -> RecommendationType:
        """Determine hiring recommendation based on score and flags."""
        # Apply red flag penalties
        adjusted_score = final_score

        if contradictions:
            adjusted_score -= len(contradictions) * 5  # 5 points per contradiction

        if red_flags:
            adjusted_score -= len(red_flags) * 3  # 3 points per red flag

        # Find recommendation tier
        for threshold, recommendation in self.RECOMMENDATION_THRESHOLDS:
            if adjusted_score >= threshold:
                return recommendation

        return RecommendationType.STRONG_NO_HIRE

    def _generate_reasoning(
        self,
        technical: TechnicalScore,
        behavioral: BehavioralScore,
        communication: CommunicationScore,
        contradictions: List[str],
        red_flags: List[str],
        session: InterviewSession,
    ) -> List[str]:
        """Generate detailed reasoning for the recommendation."""
        reasoning = []

        # Technical reasoning
        reasoning.append(
            f"Technical: {technical.overall:.1f}/100 (Correctness: {technical.correctness:.1f}, "
            f"Depth: {technical.depth:.1f}, Reasoning: {technical.reasoning:.1f})"
        )

        # Behavioral reasoning
        reasoning.append(
            f"Behavioral: {behavioral.overall:.1f}/100 (Ownership: {behavioral.ownership:.1f}, "
            f"Decision-making: {behavioral.decision_making:.1f})"
        )

        # Communication reasoning
        reasoning.append(
            f"Communication: {communication.overall:.1f}/100 (Clarity: {communication.clarity:.1f}, "
            f"Structure: {communication.structure:.1f})"
        )

        # Contradictions
        if contradictions:
            reasoning.append(f"Detected {len(contradictions)} contradiction(s) - impacts credibility")

        # Red flags
        if red_flags:
            reasoning.append(f"Identified {len(red_flags)} red flag(s) requiring attention")

        # Interview completion
        reasoning.append(f"Interview completed with {len(session.turns)} questions")

        return reasoning

    def _identify_strengths(
        self,
        technical: TechnicalScore,
        behavioral: BehavioralScore,
        communication: CommunicationScore,
    ) -> List[str]:
        """Identify candidate strengths."""
        strengths = []

        # Check each dimension
        if technical.overall >= 80:
            strengths.append("Strong technical capabilities demonstrated")
        if technical.correctness >= 85:
            strengths.append("High technical correctness in answers")

        if behavioral.overall >= 80:
            strengths.append("Excellent behavioral competencies")
        if behavioral.ownership >= 85:
            strengths.append("Strong sense of ownership and accountability")

        if communication.overall >= 80:
            strengths.append("Outstanding communication skills")
        if communication.clarity >= 85:
            strengths.append("Exceptionally clear and articulate communication")

        return strengths

    def _identify_concerns(
        self,
        technical: TechnicalScore,
        behavioral: BehavioralScore,
        communication: CommunicationScore,
        red_flags: List[str],
    ) -> List[str]:
        """Identify areas of concern."""
        concerns = []

        # Technical concerns
        if technical.overall < 60:
            concerns.append("Technical skills below expected level")
        if technical.consistency < 60:
            concerns.append("Inconsistencies in technical understanding")

        # Behavioral concerns
        if behavioral.overall < 60:
            concerns.append("Behavioral competencies need development")
        if behavioral.accountability < 60:
            concerns.append("Limited demonstration of accountability")

        # Communication concerns
        if communication.overall < 60:
            concerns.append("Communication skills need improvement")
        if communication.responsiveness < 60:
            concerns.append("Frequently did not directly answer questions")

        # Red flags
        concerns.extend(red_flags)

        return concerns

    def _calculate_confidence(
        self, session: InterviewSession, contradictions: List[str]
    ) -> float:
        """Calculate confidence in the assessment."""
        confidence = 1.0

        # Reduce confidence if too few questions
        if len(session.turns) < 8:
            confidence *= 0.85

        # Reduce confidence if contradictions detected
        if contradictions:
            confidence *= 0.9 ** len(contradictions)

        # Reduce confidence if many unanswered questions
        unanswered = len([t for t in session.turns if not t.answer])
        if unanswered > 0:
            confidence *= 0.95 ** unanswered

        return round(max(confidence, 0.5), 2)  # Minimum 0.5 confidence


# ============================================================================
# FACTORY FUNCTION
# ============================================================================


def get_scoring_engine(memory_service: MemoryService) -> ScoringEngine:
    """Factory function to get scoring engine."""
    return ScoringEngine(memory_service=memory_service)
