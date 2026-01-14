"""
MODULE 6: Memory Layer (Mem0)

Responsibilities:
- Store distilled interview insights (NOT raw conversation)
- Track communication patterns and behavioral signals
- Detect repeated concepts and hesitations
- Enable context-aware questioning

Design Philosophy:
- Memory stores insights, not transcripts
- Helps detect contradictions and patterns
- Influences scoring and question adaptation
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from config.settings import get_settings


class MemoryServiceError(Exception):
    """Custom exception for memory service operations."""

    pass


class MemoryService:
    """
    Manages interview memory for pattern detection and context building.
    
    Note: This is a simplified in-memory implementation.
    Production would use Mem0 API or persistent storage.
    
    Key Design Decisions:
    1. Insight-based: Stores interpretations, not raw text
    2. Categorized: Different insight types (contradiction, hesitation, strength)
    3. Temporal: Timestamps enable recency-based retrieval
    4. Session-scoped: Each interview has isolated memory
    """

    def __init__(self):
        """Initialize memory service."""
        self.settings = get_settings()

        # In-memory storage (keyed by session_id)
        # Production would use Mem0 API or Redis
        self._memory_store: Dict[str, List[Dict[str, Any]]] = {}

    async def store_insight(
        self,
        session_id: str,
        insight_type: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Store a distilled insight from the interview.
        
        Args:
            session_id: Interview session
            insight_type: Type of insight (contradiction, hesitation, strength, topic_covered)
            content: The insight content (distilled, not raw)
            metadata: Additional context
        """
        if session_id not in self._memory_store:
            self._memory_store[session_id] = []

        insight = {
            "type": insight_type,
            "content": content,
            "timestamp": datetime.utcnow().isoformat(),
            "metadata": metadata or {},
        }

        self._memory_store[session_id].append(insight)

    async def retrieve_relevant_memories(
        self, session_id: str, query: str, limit: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant memories for a given query.
        
        Args:
            session_id: Interview session
            query: What to search for (e.g., "Python experience")
            limit: Maximum memories to return
            
        Returns:
            List of relevant memory insights with relevance scores
        """
        if session_id not in self._memory_store:
            return []

        memories = self._memory_store[session_id]

        # Simple keyword-based relevance (production would use embeddings)
        query_lower = query.lower()
        scored_memories = []

        for memory in memories:
            content_lower = memory["content"].lower()

            # Calculate simple relevance score
            relevance = 0.5  # Base score

            # Boost if query terms appear in content
            query_terms = query_lower.split()
            matches = sum(1 for term in query_terms if term in content_lower)
            relevance += (matches / len(query_terms)) * 0.5 if query_terms else 0

            # Add relevance to memory
            memory_with_score = memory.copy()
            memory_with_score["relevance_score"] = min(relevance, 1.0)

            scored_memories.append(memory_with_score)

        # Sort by relevance and recency
        scored_memories.sort(
            key=lambda m: (m["relevance_score"], m["timestamp"]), reverse=True
        )

        return scored_memories[:limit]

    async def get_all_insights(self, session_id: str) -> List[Dict[str, Any]]:
        """Retrieve all insights for a session (for final scoring)."""
        return self._memory_store.get(session_id, [])

    async def get_insights_by_type(
        self, session_id: str, insight_type: str
    ) -> List[Dict[str, Any]]:
        """Retrieve all insights of a specific type."""
        if session_id not in self._memory_store:
            return []

        return [
            insight
            for insight in self._memory_store[session_id]
            if insight["type"] == insight_type
        ]

    async def detect_pattern(self, session_id: str, pattern_type: str) -> Optional[Dict[str, Any]]:
        """
        Detect if a specific pattern exists in memories.
        
        Pattern types:
        - repeated_topic: Same topic mentioned multiple times
        - hesitation_pattern: Frequent hesitations on a topic
        - contradiction: Conflicting statements
        """
        insights = await self.get_all_insights(session_id)

        if pattern_type == "repeated_topic":
            # Count topic mentions
            topic_counts = {}
            for insight in insights:
                if insight["type"] == "topic_covered":
                    topic = insight["metadata"].get("topic", "unknown")
                    topic_counts[topic] = topic_counts.get(topic, 0) + 1

            # Find most repeated topic
            if topic_counts:
                max_topic = max(topic_counts, key=topic_counts.get)
                if topic_counts[max_topic] >= 3:
                    return {"pattern": "repeated_topic", "topic": max_topic, "count": topic_counts[max_topic]}

        elif pattern_type == "hesitation_pattern":
            hesitations = await self.get_insights_by_type(session_id, "hesitation")
            if len(hesitations) >= 3:
                return {"pattern": "frequent_hesitation", "count": len(hesitations)}

        elif pattern_type == "contradiction":
            contradictions = await self.get_insights_by_type(session_id, "contradiction")
            if contradictions:
                return {"pattern": "contradictions_found", "count": len(contradictions), "details": contradictions}

        return None

    async def clear_session_memory(self, session_id: str) -> None:
        """Clear all memories for a session."""
        if session_id in self._memory_store:
            del self._memory_store[session_id]


# ============================================================================
# FACTORY FUNCTION
# ============================================================================


def get_memory_service() -> MemoryService:
    """Factory function to get memory service."""
    return MemoryService()
