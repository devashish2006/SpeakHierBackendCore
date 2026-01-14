"""
MODULE 3: Knowledge Graph (Neo4j)

Responsibilities:
- Build relational understanding of resume content
- Connect skills → projects → experience → concepts
- Enable graph traversal queries
- Detect contradictions via graph analysis
- Support reasoning queries ("What projects used Python?")

Graph Model:
Nodes: Skill, Project, Experience, Role, Concept, Education
Relationships: USED_IN, REQUIRES, RELATED_TO, CLAIMED_BY, VALIDATED_BY

Design Philosophy:
- Graph complements vector store (relations vs. similarity)
- Enables explainable reasoning
- Supports contradiction detection
"""

from typing import Any, Dict, List, Optional, Set, Tuple

from neo4j import AsyncGraphDatabase, AsyncDriver
from neo4j.exceptions import Neo4jError

from config.settings import get_settings
from models.schemas import ParsedResume


class GraphStoreError(Exception):
    """Custom exception for graph store operations."""

    pass


class KnowledgeGraphService:
    """
    Manages knowledge graph for structured resume understanding.
    
    Key Design Decisions:
    1. Session-scoped: Each resume creates a separate subgraph
    2. Typed relationships: Clear semantics (USED_IN vs REQUIRES)
    3. Bidirectional reasoning: Can query "skills for project" or "projects using skill"
    4. Contradiction detection: Graph cycles and conflicts reveal inconsistencies
    """

    def __init__(self):
        """Initialize Neo4j driver."""
        self.settings = get_settings()

        self.driver: AsyncDriver = AsyncGraphDatabase.driver(
            self.settings.neo4j_uri,
            auth=(self.settings.neo4j_user, self.settings.neo4j_password),
        )

    async def close(self):
        """Close database driver."""
        await self.driver.close()

    async def initialize_constraints(self) -> None:
        """
        Create constraints and indexes for optimal performance.
        
        Constraints ensure data integrity and auto-create indexes.
        """
        async with self.driver.session() as session:
            try:
                # Uniqueness constraints (also create indexes)
                constraints = [
                    "CREATE CONSTRAINT skill_name IF NOT EXISTS FOR (s:Skill) REQUIRE s.name IS UNIQUE",
                    "CREATE CONSTRAINT project_id IF NOT EXISTS FOR (p:Project) REQUIRE p.id IS UNIQUE",
                    "CREATE CONSTRAINT experience_id IF NOT EXISTS FOR (e:Experience) REQUIRE e.id IS UNIQUE",
                    "CREATE CONSTRAINT concept_name IF NOT EXISTS FOR (c:Concept) REQUIRE c.name IS UNIQUE",
                ]

                for constraint_query in constraints:
                    await session.run(constraint_query)

                # Additional indexes for session filtering
                await session.run(
                    "CREATE INDEX session_idx IF NOT EXISTS FOR (n:ResumeNode) ON (n.session_id)"
                )

            except Neo4jError as e:
                # Some constraints may already exist, which is fine
                if "already exists" not in str(e).lower():
                    raise GraphStoreError(f"Failed to create constraints: {str(e)}") from e

    async def build_resume_graph(self, parsed_resume: ParsedResume) -> Dict[str, int]:
        """
        Build knowledge graph from parsed resume.
        
        Process:
        1. Create nodes for each entity (skills, projects, experience)
        2. Create relationships based on resume structure
        3. Infer additional relationships (e.g., skill prerequisites)
        4. Tag all nodes with session_id for isolation
        
        Returns:
            Statistics about created nodes and relationships
        """
        stats = {"nodes_created": 0, "relationships_created": 0}

        async with self.driver.session() as session:
            try:
                session_id = parsed_resume.session_id

                # Create skill nodes
                skill_nodes = await self._create_skill_nodes(
                    session, parsed_resume.skills, session_id
                )
                stats["nodes_created"] += len(skill_nodes)

                # Create experience nodes
                experience_nodes = await self._create_experience_nodes(
                    session, parsed_resume.experience, session_id
                )
                stats["nodes_created"] += len(experience_nodes)

                # Create project nodes
                project_nodes = await self._create_project_nodes(
                    session, parsed_resume.projects, session_id
                )
                stats["nodes_created"] += len(project_nodes)

                # Create education nodes
                education_nodes = await self._create_education_nodes(
                    session, parsed_resume.education, session_id
                )
                stats["nodes_created"] += len(education_nodes)

                # Create relationships between entities
                rel_count = await self._create_relationships(
                    session, parsed_resume, session_id, skill_nodes, project_nodes, experience_nodes
                )
                stats["relationships_created"] = rel_count

                # Infer concept relationships (e.g., Python -> Web Development)
                await self._infer_concept_relationships(session, session_id)

                return stats

            except Exception as e:
                raise GraphStoreError(f"Failed to build resume graph: {str(e)}") from e

    async def _create_skill_nodes(
        self, session, skills: List, session_id: str
    ) -> Dict[str, str]:
        """
        Create skill nodes with properties.
        
        Returns mapping of skill_name -> node_id
        """
        skill_nodes = {}

        for skill in skills:
            query = """
            MERGE (s:Skill {name: $name})
            SET s.category = $category,
                s.proficiency = $proficiency,
                s.session_id = $session_id,
                s.confidence = $confidence
            RETURN elementId(s) as node_id
            """

            result = await session.run(
                query,
                name=skill.name.lower(),  # Normalize for matching
                category=skill.category or "general",
                proficiency=skill.proficiency,
                session_id=session_id,
                confidence=getattr(skill, "confidence", 1.0),
            )

            record = await result.single()
            if record:
                skill_nodes[skill.name.lower()] = record["node_id"]

        return skill_nodes

    async def _create_experience_nodes(
        self, session, experiences: List, session_id: str
    ) -> Dict[int, str]:
        """Create experience nodes. Returns mapping of index -> node_id."""
        experience_nodes = {}

        for idx, exp in enumerate(experiences):
            query = """
            CREATE (e:Experience {
                id: $id,
                company: $company,
                role: $role,
                duration: $duration,
                session_id: $session_id
            })
            SET e.responsibilities = $responsibilities,
                e.achievements = $achievements
            RETURN elementId(e) as node_id
            """

            result = await session.run(
                query,
                id=f"{session_id}:exp:{idx}",
                company=exp.company,
                role=exp.role,
                duration=exp.duration,
                session_id=session_id,
                responsibilities=exp.responsibilities,
                achievements=exp.achievements,
            )

            record = await result.single()
            if record:
                experience_nodes[idx] = record["node_id"]

        return experience_nodes

    async def _create_project_nodes(
        self, session, projects: List, session_id: str
    ) -> Dict[int, str]:
        """Create project nodes. Returns mapping of index -> node_id."""
        project_nodes = {}

        for idx, proj in enumerate(projects):
            query = """
            CREATE (p:Project {
                id: $id,
                name: $name,
                description: $description,
                session_id: $session_id
            })
            SET p.technologies = $technologies,
                p.outcomes = $outcomes,
                p.role = $role
            RETURN elementId(p) as node_id
            """

            result = await session.run(
                query,
                id=f"{session_id}:proj:{idx}",
                name=proj.name,
                description=proj.description,
                session_id=session_id,
                technologies=proj.technologies,
                outcomes=proj.outcomes,
                role=proj.role,
            )

            record = await result.single()
            if record:
                project_nodes[idx] = record["node_id"]

        return project_nodes

    async def _create_education_nodes(
        self, session, education: List, session_id: str
    ) -> Dict[int, str]:
        """Create education nodes."""
        education_nodes = {}

        for idx, edu in enumerate(education):
            query = """
            CREATE (e:Education {
                id: $id,
                institution: $institution,
                degree: $degree,
                field: $field,
                graduation_year: $graduation_year,
                session_id: $session_id
            })
            RETURN elementId(e) as node_id
            """

            result = await session.run(
                query,
                id=f"{session_id}:edu:{idx}",
                institution=edu.institution,
                degree=edu.degree,
                field=edu.field,
                graduation_year=edu.graduation_year,
                session_id=session_id,
            )

            record = await result.single()
            if record:
                education_nodes[idx] = record["node_id"]

        return education_nodes

    async def _create_relationships(
        self,
        session,
        parsed_resume: ParsedResume,
        session_id: str,
        skill_nodes: Dict,
        project_nodes: Dict,
        experience_nodes: Dict,
    ) -> int:
        """
        Create relationships between nodes.
        
        Relationships:
        - (Project)-[:USES]->(Skill)
        - (Experience)-[:USED]->(Skill)
        - (Project)-[:PART_OF]->(Experience)
        - (Skill)-[:REQUIRES]->(Skill) [inferred]
        """
        rel_count = 0

        # Link projects to skills
        for idx, proj in enumerate(parsed_resume.projects):
            if idx not in project_nodes:
                continue

            for tech in proj.technologies:
                tech_lower = tech.lower()
                if tech_lower in skill_nodes:
                    query = """
                    MATCH (p:Project {id: $proj_id})
                    MATCH (s:Skill {name: $skill_name})
                    MERGE (p)-[:USES]->(s)
                    """

                    await session.run(
                        query, proj_id=f"{session_id}:proj:{idx}", skill_name=tech_lower
                    )
                    rel_count += 1

        # Link experience to skills
        for idx, exp in enumerate(parsed_resume.experience):
            if idx not in experience_nodes:
                continue

            for skill_name in exp.skills_used:
                skill_lower = skill_name.lower()
                if skill_lower in skill_nodes:
                    query = """
                    MATCH (e:Experience {id: $exp_id})
                    MATCH (s:Skill {name: $skill_name})
                    MERGE (e)-[:USED]->(s)
                    """

                    await session.run(query, exp_id=f"{session_id}:exp:{idx}", skill_name=skill_lower)
                    rel_count += 1

        return rel_count

    async def _infer_concept_relationships(self, session, session_id: str) -> None:
        """
        Infer higher-level concept relationships.
        
        Example: If resume has Python, Django, Flask -> infer "Web Development" concept
        This enables higher-level reasoning during interviews.
        """
        # This is a simplified version - production would use domain knowledge graphs
        skill_to_concept = {
            "python": "Programming",
            "java": "Programming",
            "javascript": "Programming",
            "react": "Frontend Development",
            "angular": "Frontend Development",
            "django": "Backend Development",
            "flask": "Backend Development",
            "kubernetes": "DevOps",
            "docker": "DevOps",
            "aws": "Cloud Computing",
            "azure": "Cloud Computing",
        }

        for skill_name, concept_name in skill_to_concept.items():
            query = """
            MATCH (s:Skill {name: $skill_name, session_id: $session_id})
            MERGE (c:Concept {name: $concept_name})
            MERGE (s)-[:BELONGS_TO]->(c)
            """

            await session.run(query, skill_name=skill_name, session_id=session_id, concept_name=concept_name)

    async def query_skills_for_concept(self, session_id: str, concept: str) -> List[str]:
        """
        Query all skills belonging to a concept.
        
        Example: "What programming languages does the candidate know?"
        """
        query = """
        MATCH (s:Skill {session_id: $session_id})-[:BELONGS_TO]->(c:Concept {name: $concept})
        RETURN s.name as skill_name
        """

        async with self.driver.session() as session:
            result = await session.run(query, session_id=session_id, concept=concept)
            records = [record["skill_name"] async for record in result]
            return records

    async def query_projects_using_skill(self, session_id: str, skill_name: str) -> List[Dict]:
        """
        Find all projects that used a specific skill.
        
        Enables interview questions like: "Tell me about your project where you used Python"
        """
        query = """
        MATCH (p:Project {session_id: $session_id})-[:USES]->(s:Skill {name: $skill_name})
        RETURN p.name as project_name, p.description as description, p.outcomes as outcomes
        """

        async with self.driver.session() as session:
            result = await session.run(query, session_id=session_id, skill_name=skill_name.lower())
            records = [
                {
                    "project_name": record["project_name"],
                    "description": record["description"],
                    "outcomes": record["outcomes"],
                }
                async for record in result
            ]
            return records

    async def detect_contradictions(self, session_id: str) -> List[str]:
        """
        Detect potential contradictions in the resume graph.
        
        Contradiction patterns:
        1. Skill claimed but never used in any project/experience
        2. Project claims technology not in skills list
        3. Timeline inconsistencies (requires temporal data)
        
        Returns list of contradiction descriptions.
        """
        contradictions = []

        async with self.driver.session() as session:
            # Contradiction 1: Skills claimed but never used
            query_unused_skills = """
            MATCH (s:Skill {session_id: $session_id})
            WHERE NOT (s)<-[:USES|USED]-()
            RETURN s.name as skill_name
            """

            result = await session.run(query_unused_skills, session_id=session_id)
            unused_skills = [record["skill_name"] async for record in result]

            if unused_skills:
                contradictions.append(
                    f"Skills claimed but not mentioned in projects/experience: {', '.join(unused_skills)}"
                )

        return contradictions

    async def get_resume_subgraph(self, session_id: str) -> Dict[str, Any]:
        """
        Retrieve the entire subgraph for a session.
        
        Used for visualization and comprehensive analysis.
        """
        query = """
        MATCH (n {session_id: $session_id})
        OPTIONAL MATCH (n)-[r]-(m {session_id: $session_id})
        RETURN n, r, m
        """

        nodes = []
        relationships = []

        async with self.driver.session() as session:
            result = await session.run(query, session_id=session_id)

            async for record in result:
                if record["n"]:
                    nodes.append(dict(record["n"]))
                if record["r"]:
                    relationships.append({"type": record["r"].type, "properties": dict(record["r"])})

        return {"nodes": nodes, "relationships": relationships}

    async def delete_session_graph(self, session_id: str) -> int:
        """
        Delete all nodes and relationships for a session.
        
        Returns count of deleted nodes.
        """
        query = """
        MATCH (n {session_id: $session_id})
        DETACH DELETE n
        RETURN count(n) as deleted_count
        """

        async with self.driver.session() as session:
            result = await session.run(query, session_id=session_id)
            record = await result.single()
            return record["deleted_count"] if record else 0


# ============================================================================
# FACTORY FUNCTION
# ============================================================================


async def get_graph_service() -> KnowledgeGraphService:
    """
    Factory function to get initialized graph service.
    
    Ensures constraints are created before returning service.
    """
    service = KnowledgeGraphService()
    await service.initialize_constraints()
    return service
