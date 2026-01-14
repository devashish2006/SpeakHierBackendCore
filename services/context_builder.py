"""
MODULE 4: Context Builder

Responsibilities:
- Aggregate context from multiple sources (vector, graph, memory)
- Prevent LLM hallucination through bounded context
- Provide structured, relevant context for question generation
- Maintain token budget constraints

Design Philosophy:
- Context is NOT raw data dumps
- Each context piece includes provenance (source tracking)
- Relevance scoring ensures best context is prioritized
- Token limits prevent context overflow
"""

from typing import Any, Dict, List, Optional

from models.schemas import ContextSource, InterviewContext
from services.knowledge_graph import KnowledgeGraphService
from services.memory_layer import MemoryService
from services.vector_store import VectorEmbeddingService


class ContextBuildError(Exception):
    """Custom exception for context building failures."""

    pass


class ContextBuilder:
    """
    Aggregates and prioritizes context from multiple sources.
    
    Context Sources (in priority order):
    1. Memory Layer: Recent interview insights, contradictions
    2. Vector Store: Semantically relevant resume chunks
    3. Knowledge Graph: Structural relationships
    4. Raw Resume: Fallback for direct quotes
    
    Design Decisions:
    - Bounded context: Maximum token limit enforced
    - Relevance scoring: Prioritizes most relevant context
    - Provenance tracking: Each context piece tagged with source
    - Deduplication: Avoids repetitive context
    """

    # Token budget allocation (approximate)
    MAX_TOTAL_TOKENS = 3000
    MAX_VECTOR_TOKENS = 1200
    MAX_GRAPH_TOKENS = 800
    MAX_MEMORY_TOKENS = 1000

    def __init__(
        self,
        vector_service: VectorEmbeddingService,
        graph_service: KnowledgeGraphService,
        memory_service: MemoryService,
    ):
        """Initialize with service dependencies."""
        self.vector_service = vector_service
        self.graph_service = graph_service
        self.memory_service = memory_service

    async def build_context_for_question(
        self,
        session_id: str,
        turn_number: int,
        question_intent: str,
        target_skill: Optional[str] = None,
        include_sections: Optional[List[str]] = None,
    ) -> InterviewContext:
        """
        Build comprehensive context for generating next interview question.
        
        Args:
            session_id: Interview session identifier
            turn_number: Current turn in interview
            question_intent: What the question should explore (e.g., "Python skills", "leadership")
            target_skill: Specific skill to focus on (optional)
            include_sections: Resume sections to include (optional filter)
            
        Returns:
            InterviewContext with aggregated context sources
        """
        try:
            # 1. Retrieve memory insights (highest priority - what we've learned)
            memory_contexts = await self._retrieve_memory_context(session_id, question_intent)

            # 2. Retrieve semantically relevant resume chunks
            vector_contexts = await self._retrieve_vector_context(
                session_id, question_intent, target_skill, include_sections
            )

            # 3. Retrieve relevant graph relationships
            graph_contexts = await self._retrieve_graph_context(session_id, question_intent, target_skill)

            # 4. Apply deduplication and prioritization
            vector_contexts = self._deduplicate_contexts(vector_contexts)
            graph_contexts = self._deduplicate_contexts(graph_contexts)

            # 5. Apply token budget constraints
            vector_contexts = self._apply_token_limit(vector_contexts, self.MAX_VECTOR_TOKENS)
            graph_contexts = self._apply_token_limit(graph_contexts, self.MAX_GRAPH_TOKENS)
            memory_contexts = self._apply_token_limit(memory_contexts, self.MAX_MEMORY_TOKENS)

            # 6. Build constraints for question generation
            constraints = self._build_constraints(turn_number, memory_contexts)

            return InterviewContext(
                session_id=session_id,
                turn_number=turn_number,
                vector_contexts=vector_contexts,
                graph_contexts=graph_contexts,
                memory_contexts=memory_contexts,
                constraints=constraints,
            )

        except Exception as e:
            raise ContextBuildError(f"Failed to build context: {str(e)}") from e

    async def _retrieve_memory_context(
        self, session_id: str, question_intent: str
    ) -> List[ContextSource]:
        """
        Retrieve insights from memory layer.
        
        Memory context includes:
        - Detected patterns (hesitations, confidence)
        - Contradictions identified
        - Topics already covered (avoid repetition)
        """
        try:
            memory_insights = await self.memory_service.retrieve_relevant_memories(
                session_id=session_id, query=question_intent, limit=5
            )

            context_sources = []
            for insight in memory_insights:
                context_sources.append(
                    ContextSource(
                        source_type="memory",
                        content=insight.get("content", ""),
                        relevance_score=insight.get("relevance_score", 0.8),
                        metadata={
                            "insight_type": insight.get("type", "general"),
                            "timestamp": insight.get("timestamp"),
                        },
                    )
                )

            return context_sources

        except Exception:
            # Memory retrieval failure shouldn't block interview
            return []

    async def _retrieve_vector_context(
        self,
        session_id: str,
        question_intent: str,
        target_skill: Optional[str],
        include_sections: Optional[List[str]],
    ) -> List[ContextSource]:
        """
        Retrieve semantically relevant resume chunks.
        
        Uses semantic search to find resume content most relevant
        to the question intent.
        """
        try:
            # Construct search query
            search_query = question_intent
            if target_skill:
                search_query = f"{question_intent} {target_skill}"

            # Perform semantic search
            results = await self.vector_service.semantic_search(
                query=search_query,
                session_id=session_id,
                limit=5,
                section_filter=include_sections,
                score_threshold=0.65,
            )

            context_sources = []
            for result in results:
                context_sources.append(
                    ContextSource(
                        source_type="vector",
                        content=result["text"],
                        relevance_score=result["score"],
                        metadata={
                            "section_type": result["section_type"],
                            "confidence": result["confidence"],
                            "source_reference": result["source_reference"],
                        },
                    )
                )

            return context_sources

        except Exception:
            # Vector search failure shouldn't block interview
            return []

    async def _retrieve_graph_context(
        self, session_id: str, question_intent: str, target_skill: Optional[str]
    ) -> List[ContextSource]:
        """
        Retrieve structural context from knowledge graph.
        
        Graph context provides relational information:
        - What projects used specific skills
        - Skill relationships and dependencies
        - Experience-project connections
        """
        try:
            context_sources = []

            # If targeting a specific skill, get related projects
            if target_skill:
                projects = await self.graph_service.query_projects_using_skill(
                    session_id=session_id, skill_name=target_skill
                )

                if projects:
                    projects_text = self._format_projects_context(projects)
                    context_sources.append(
                        ContextSource(
                            source_type="graph",
                            content=f"Projects using {target_skill}: {projects_text}",
                            relevance_score=0.9,
                            metadata={"query_type": "skill_to_projects", "skill": target_skill},
                        )
                    )

            # Check for contradictions (always include if found)
            contradictions = await self.graph_service.detect_contradictions(session_id)
            if contradictions:
                context_sources.append(
                    ContextSource(
                        source_type="graph",
                        content=f"Detected contradictions: {'; '.join(contradictions)}",
                        relevance_score=1.0,  # High priority
                        metadata={"query_type": "contradictions", "count": len(contradictions)},
                    )
                )

            return context_sources

        except Exception:
            # Graph query failure shouldn't block interview
            return []

    def _format_projects_context(self, projects: List[Dict]) -> str:
        """Format project information for context."""
        formatted = []
        for proj in projects[:3]:  # Limit to top 3
            formatted.append(
                f"{proj['project_name']}: {proj['description'][:100]}..."
            )
        return "; ".join(formatted)

    def _deduplicate_contexts(self, contexts: List[ContextSource]) -> List[ContextSource]:
        """
        Remove duplicate or highly similar context entries.
        
        Uses simple text similarity - production would use embeddings.
        """
        if not contexts:
            return []

        unique_contexts = []
        seen_content = set()

        for context in contexts:
            # Simple deduplication by content hash
            content_hash = hash(context.content[:100])  # First 100 chars

            if content_hash not in seen_content:
                unique_contexts.append(context)
                seen_content.add(content_hash)

        return unique_contexts

    def _apply_token_limit(
        self, contexts: List[ContextSource], max_tokens: int
    ) -> List[ContextSource]:
        """
        Trim context list to stay within token budget.
        
        Prioritizes by relevance_score and removes lowest scoring
        contexts until under budget.
        
        Note: Using character count as proxy for tokens (1 token ≈ 4 chars)
        """
        # Sort by relevance (descending)
        sorted_contexts = sorted(contexts, key=lambda c: c.relevance_score, reverse=True)

        # Approximate token count (4 chars per token)
        max_chars = max_tokens * 4

        selected_contexts = []
        current_chars = 0

        for context in sorted_contexts:
            context_chars = len(context.content)

            if current_chars + context_chars <= max_chars:
                selected_contexts.append(context)
                current_chars += context_chars
            else:
                break

        return selected_contexts

    def _build_constraints(
        self, turn_number: int, memory_contexts: List[ContextSource]
    ) -> List[str]:
        """
        Build constraints for question generation.
        
        Constraints guide the LLM to ask appropriate questions:
        - Avoid topics already covered
        - Adjust difficulty based on turn number
        - Address detected contradictions
        """
        constraints = []

        # Difficulty progression
        if turn_number <= 3:
            constraints.append("Start with fundamental questions to establish baseline")
        elif turn_number <= 8:
            constraints.append("Ask intermediate-level questions with some depth")
        else:
            constraints.append("Ask advanced questions requiring deep expertise")

        # Topics already covered (from memory)
        covered_topics = set()
        for mem in memory_contexts:
            if mem.metadata.get("insight_type") == "topic_covered":
                topic = mem.metadata.get("topic")
                if topic:
                    covered_topics.add(topic)

        if covered_topics:
            constraints.append(f"Avoid repeating these topics: {', '.join(covered_topics)}")

        # Contradiction follow-up
        contradiction_detected = any(
            "contradiction" in mem.content.lower() for mem in memory_contexts
        )
        if contradiction_detected:
            constraints.append("Include follow-up question to clarify detected contradiction")

        # Interview length constraint
        if turn_number >= 12:
            constraints.append("Interview nearing conclusion - focus on critical gaps only")

        return constraints


# ============================================================================
# FACTORY FUNCTION
# ============================================================================


def get_context_builder(
    vector_service: VectorEmbeddingService,
    graph_service: KnowledgeGraphService,
    memory_service: MemoryService,
) -> ContextBuilder:
    """Factory function to get context builder with dependencies."""
    return ContextBuilder(
        vector_service=vector_service,
        graph_service=graph_service,
        memory_service=memory_service,
    )
