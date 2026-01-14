"""
MODULE 2: Vector Embeddings & Semantic Storage (Qdrant)

Responsibilities:
- Convert resume chunks into embeddings
- Store with rich metadata (section, confidence, source)
- Enable semantic retrieval during interview
- Support hybrid search (semantic + keyword)

Design Principles:
- Chunk-level embeddings (NOT single resume embedding)
- Metadata tracks provenance for explainability
- Async operations for scalability
"""

import hashlib
import uuid
from typing import Any, Dict, List, Optional, Tuple

from langchain_openai import OpenAIEmbeddings
from qdrant_client import AsyncQdrantClient, models
from qdrant_client.http import models as rest

from config.settings import get_settings
from models.schemas import ParsedResume


class VectorStoreError(Exception):
    """Custom exception for vector store operations."""

    pass


class VectorEmbeddingService:
    """
    Manages semantic embeddings and vector storage using Qdrant.
    
    Key Design Decisions:
    1. Chunk-level granularity: Each resume section/subsection gets its own embedding
    2. Rich metadata: Preserves source, section type, confidence for retrieval
    3. Hybrid search ready: Supports both semantic similarity and filtering
    4. Idempotent: Re-uploading same content won't duplicate
    """

    def __init__(self):
        """Initialize vector store client and embedding model."""
        self.settings = get_settings()

        # Initialize OpenAI embeddings
        self.embedding_model = OpenAIEmbeddings(
            openai_api_key=self.settings.openai_api_key,
            model=self.settings.openai_embedding_model,
        )

        # Initialize Qdrant client (async for scalability)
        self.client = AsyncQdrantClient(
            host=self.settings.qdrant_host,
            port=self.settings.qdrant_port,
            api_key=self.settings.qdrant_api_key,
        )

        self.collection_name = self.settings.qdrant_collection_name

    async def initialize_collection(self) -> None:
        """
        Create Qdrant collection if it doesn't exist.
        
        Collection schema:
        - Vector size: 3072 (text-embedding-3-large)
        - Distance: Cosine similarity
        - Payload: rich metadata for filtering
        """
        try:
            # Check if collection exists
            collections = await self.client.get_collections()
            collection_exists = any(
                col.name == self.collection_name for col in collections.collections
            )

            if not collection_exists:
                # Create collection with appropriate schema
                await self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=models.VectorParams(
                        size=3072,  # text-embedding-3-large dimension
                        distance=models.Distance.COSINE,
                    ),
                )

                # Create payload indexes for efficient filtering
                await self._create_payload_indexes()

        except Exception as e:
            raise VectorStoreError(f"Failed to initialize collection: {str(e)}") from e

    async def _create_payload_indexes(self) -> None:
        """Create indexes on frequently queried payload fields."""
        # Index session_id for filtering by candidate
        await self.client.create_payload_index(
            collection_name=self.collection_name,
            field_name="session_id",
            field_schema=models.PayloadSchemaType.KEYWORD,
        )

        # Index section_type for targeted retrieval
        await self.client.create_payload_index(
            collection_name=self.collection_name,
            field_name="section_type",
            field_schema=models.PayloadSchemaType.KEYWORD,
        )

    async def embed_and_store_resume(self, parsed_resume: ParsedResume) -> Dict[str, int]:
        """
        Convert resume into chunk-level embeddings and store in Qdrant.
        
        Strategy:
        - Each section (skills, experience, projects, education) is chunked
        - Each chunk gets its own embedding with metadata
        - Metadata enables targeted retrieval (e.g., "skills related to Python")
        
        Returns:
            Dictionary with count of chunks stored per section
        """
        try:
            chunks_stored = {"skills": 0, "experience": 0, "projects": 0, "education": 0}

            # Generate chunks with metadata
            chunks = self._create_chunks_from_resume(parsed_resume)

            if not chunks:
                raise VectorStoreError("No valid chunks generated from resume")

            # Generate embeddings for all chunks (batch operation)
            texts = [chunk["text"] for chunk in chunks]
            embeddings = await self._generate_embeddings(texts)

            # Prepare points for upload
            points = []
            for chunk, embedding in zip(chunks, embeddings):
                point_id = self._generate_point_id(
                    parsed_resume.session_id, chunk["section_type"], chunk["index"]
                )

                points.append(
                    models.PointStruct(
                        id=point_id,
                        vector=embedding,
                        payload={
                            "session_id": parsed_resume.session_id,
                            "section_type": chunk["section_type"],
                            "text": chunk["text"],
                            "confidence": chunk["confidence"],
                            "metadata": chunk["metadata"],
                            "source_reference": chunk["source_reference"],
                        },
                    )
                )

                chunks_stored[chunk["section_type"]] = chunks_stored.get(chunk["section_type"], 0) + 1

            # Upload to Qdrant in batch
            await self.client.upsert(collection_name=self.collection_name, points=points)

            return chunks_stored

        except Exception as e:
            raise VectorStoreError(f"Failed to embed and store resume: {str(e)}") from e

    def _create_chunks_from_resume(self, parsed_resume: ParsedResume) -> List[Dict[str, Any]]:
        """
        Create intelligent chunks from parsed resume.
        
        Chunking strategy:
        - Skills: Group by category or individually if uncategorized
        - Experience: Each job is a chunk
        - Projects: Each project is a chunk
        - Education: Each institution is a chunk
        
        Each chunk includes:
        - text: The actual content
        - section_type: Which section (skills/experience/etc.)
        - confidence: Parsing confidence
        - metadata: Additional context
        - source_reference: Where it came from
        """
        chunks = []

        # Skills chunks
        if parsed_resume.skills:
            # Group skills by category for more coherent embeddings
            skill_groups = self._group_skills_by_category(parsed_resume.skills)

            for idx, (category, skills) in enumerate(skill_groups.items()):
                skill_text = f"Skills - {category}: " + ", ".join([s.name for s in skills])

                chunks.append(
                    {
                        "text": skill_text,
                        "section_type": "skills",
                        "index": idx,
                        "confidence": sum(s.confidence or 1.0 for s in skills) / len(skills),
                        "metadata": {"category": category, "skill_count": len(skills)},
                        "source_reference": f"skills.{category}",
                    }
                )

        # Experience chunks
        for idx, exp in enumerate(parsed_resume.experience):
            exp_text = self._format_experience_chunk(exp)

            chunks.append(
                {
                    "text": exp_text,
                    "section_type": "experience",
                    "index": idx,
                    "confidence": 0.9,  # Experience sections usually parse well
                    "metadata": {"company": exp.company, "role": exp.role, "duration": exp.duration},
                    "source_reference": f"experience.{idx}",
                }
            )

        # Projects chunks
        for idx, proj in enumerate(parsed_resume.projects):
            proj_text = self._format_project_chunk(proj)

            chunks.append(
                {
                    "text": proj_text,
                    "section_type": "projects",
                    "index": idx,
                    "confidence": 0.85,
                    "metadata": {"project_name": proj.name, "tech_count": len(proj.technologies)},
                    "source_reference": f"projects.{idx}",
                }
            )

        # Education chunks
        for idx, edu in enumerate(parsed_resume.education):
            edu_text = self._format_education_chunk(edu)

            chunks.append(
                {
                    "text": edu_text,
                    "section_type": "education",
                    "index": idx,
                    "confidence": 0.9,
                    "metadata": {
                        "institution": edu.institution,
                        "degree": edu.degree,
                        "year": edu.graduation_year,
                    },
                    "source_reference": f"education.{idx}",
                }
            )

        return chunks

    def _group_skills_by_category(self, skills: List) -> Dict[str, List]:
        """Group skills by category for coherent embeddings."""
        groups = {}
        for skill in skills:
            category = skill.category or "general"
            if category not in groups:
                groups[category] = []
            groups[category].append(skill)
        return groups

    def _format_experience_chunk(self, exp) -> str:
        """Format experience into coherent text for embedding."""
        text_parts = [f"Experience at {exp.company} as {exp.role} ({exp.duration})"]

        if exp.responsibilities:
            text_parts.append("Responsibilities: " + "; ".join(exp.responsibilities[:5]))

        if exp.skills_used:
            text_parts.append("Skills used: " + ", ".join(exp.skills_used))

        return ". ".join(text_parts)

    def _format_project_chunk(self, proj) -> str:
        """Format project into coherent text for embedding."""
        text_parts = [f"Project: {proj.name}. {proj.description}"]

        if proj.technologies:
            text_parts.append("Technologies: " + ", ".join(proj.technologies))

        if proj.outcomes:
            text_parts.append("Outcomes: " + "; ".join(proj.outcomes))

        return ". ".join(text_parts)

    def _format_education_chunk(self, edu) -> str:
        """Format education into coherent text for embedding."""
        parts = [f"Education: {edu.degree} from {edu.institution}"]

        if edu.field:
            parts.append(f"Field: {edu.field}")

        if edu.graduation_year:
            parts.append(f"Graduated: {edu.graduation_year}")

        return ". ".join(parts)

    async def _generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts (batch operation)."""
        try:
            embeddings = await self.embedding_model.aembed_documents(texts)
            return embeddings
        except Exception as e:
            raise VectorStoreError(f"Failed to generate embeddings: {str(e)}") from e

    def _generate_point_id(self, session_id: str, section_type: str, index: int) -> str:
        """Generate deterministic point ID for idempotency."""
        content = f"{session_id}:{section_type}:{index}"
        return hashlib.sha256(content.encode()).hexdigest()[:32]

    async def semantic_search(
        self,
        query: str,
        session_id: str,
        limit: int = 5,
        section_filter: Optional[List[str]] = None,
        score_threshold: float = 0.7,
    ) -> List[Dict[str, Any]]:
        """
        Perform semantic search on resume vectors.
        
        Args:
            query: Search query (natural language)
            session_id: Filter by candidate session
            limit: Maximum results to return
            section_filter: Filter by section types (e.g., ['skills', 'experience'])
            score_threshold: Minimum similarity score
            
        Returns:
            List of matching chunks with scores and metadata
        """
        try:
            # Generate query embedding
            query_embedding = await self.embedding_model.aembed_query(query)

            # Build filter
            must_conditions = [models.FieldCondition(key="session_id", match=models.MatchValue(value=session_id))]

            if section_filter:
                must_conditions.append(
                    models.FieldCondition(
                        key="section_type", match=models.MatchAny(any=section_filter)
                    )
                )

            search_filter = models.Filter(must=must_conditions)

            # Perform search
            results = await self.client.search(
                collection_name=self.collection_name,
                query_vector=query_embedding,
                query_filter=search_filter,
                limit=limit,
                score_threshold=score_threshold,
            )

            # Format results
            formatted_results = []
            for result in results:
                formatted_results.append(
                    {
                        "text": result.payload["text"],
                        "section_type": result.payload["section_type"],
                        "score": result.score,
                        "confidence": result.payload["confidence"],
                        "metadata": result.payload["metadata"],
                        "source_reference": result.payload["source_reference"],
                    }
                )

            return formatted_results

        except Exception as e:
            raise VectorStoreError(f"Semantic search failed: {str(e)}") from e

    async def delete_session_vectors(self, session_id: str) -> int:
        """
        Delete all vectors for a given session.
        
        Returns:
            Count of deleted vectors
        """
        try:
            # Delete by session_id filter
            result = await self.client.delete(
                collection_name=self.collection_name,
                points_selector=models.FilterSelector(
                    filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="session_id", match=models.MatchValue(value=session_id)
                            )
                        ]
                    )
                ),
            )

            return result.points_deleted if hasattr(result, "points_deleted") else 0

        except Exception as e:
            raise VectorStoreError(f"Failed to delete session vectors: {str(e)}") from e


# ============================================================================
# FACTORY FUNCTION
# ============================================================================


async def get_vector_service() -> VectorEmbeddingService:
    """
    Factory function to get initialized vector service.
    
    Ensures collection is created before returning service.
    """
    service = VectorEmbeddingService()
    await service.initialize_collection()
    return service
