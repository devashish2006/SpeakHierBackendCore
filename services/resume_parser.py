"""
MODULE 1: Resume Ingestion & Parsing

Responsibilities:
- Accept resume files (PDF/DOC/DOCX)
- Extract clean, structured text
- Chunk intelligently by sections
- Normalize and structure content
- Preserve semantic meaning

This module does NOT do keyword-only parsing - it maintains context and relationships.
"""

import io
import re
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import fitz  # PyMuPDF
import pdfplumber
from docx import Document

from models.schemas import (
    Education,
    Experience,
    ParsedResume,
    Project,
    Skill,
)


class ResumeParsingError(Exception):
    """Custom exception for resume parsing failures."""

    pass


class ResumeParser:
    """
    Handles resume document parsing with intelligent section detection.
    
    Design decisions:
    1. Uses multiple extraction methods (PyMuPDF for speed, pdfplumber for accuracy)
    2. Preserves document structure through section detection
    3. Normalizes text while maintaining semantic boundaries
    4. Handles noisy/poorly formatted resumes gracefully
    """

    # Section headers commonly found in resumes
    SECTION_PATTERNS = {
        "skills": r"(?i)(^|\n)(technical\s+)?skills?(\s+and\s+technologies)?(\s*:|\s*\n)",
        "experience": r"(?i)(^|\n)(work\s+|professional\s+)?experience(\s*:|\s*\n)",
        "projects": r"(?i)(^|\n)projects?(\s*:|\s*\n)",
        "education": r"(?i)(^|\n)education(al\s+background)?(\s*:|\s*\n)",
    }

    def __init__(self):
        """Initialize parser with section patterns."""
        self.compiled_patterns = {
            key: re.compile(pattern) for key, pattern in self.SECTION_PATTERNS.items()
        }

    async def parse_resume(
        self, file_content: bytes, filename: str, session_id: Optional[str] = None
    ) -> ParsedResume:
        """
        Main entry point for resume parsing.
        
        Args:
            file_content: Raw file bytes
            filename: Original filename
            session_id: Optional session ID (generates new if not provided)
            
        Returns:
            ParsedResume with structured data
            
        Raises:
            ResumeParsingError: If parsing fails
        """
        if not session_id:
            session_id = str(uuid.uuid4())

        # Extract raw text based on file type
        file_ext = Path(filename).suffix.lower()

        try:
            if file_ext == ".pdf":
                raw_text = await self._extract_from_pdf(file_content)
            elif file_ext in [".doc", ".docx"]:
                raw_text = await self._extract_from_docx(file_content)
            else:
                raise ResumeParsingError(f"Unsupported file format: {file_ext}")

            if not raw_text or len(raw_text.strip()) < 50:
                raise ResumeParsingError("Extracted text is too short or empty")

            # Clean and normalize text
            normalized_text = self._normalize_text(raw_text)

            # Detect sections
            sections = self._detect_sections(normalized_text)

            # Parse each section into structured data
            skills = self._parse_skills_section(sections.get("skills", ""))
            experience = self._parse_experience_section(sections.get("experience", ""))
            projects = self._parse_projects_section(sections.get("projects", ""))
            education = self._parse_education_section(sections.get("education", ""))

            # Build metadata
            metadata = {
                "filename": filename,
                "file_type": file_ext,
                "text_length": len(normalized_text),
                "sections_detected": list(sections.keys()),
            }

            return ParsedResume(
                session_id=session_id,
                raw_text=normalized_text,
                skills=skills,
                experience=experience,
                projects=projects,
                education=education,
                metadata=metadata,
            )

        except Exception as e:
            raise ResumeParsingError(f"Failed to parse resume: {str(e)}") from e

    async def _extract_from_pdf(self, file_content: bytes) -> str:
        """
        Extract text from PDF using dual-method approach.
        
        Uses PyMuPDF for primary extraction (fast) and falls back to
        pdfplumber for better table/layout handling if needed.
        """
        text_parts = []

        # Method 1: PyMuPDF (fast, good for standard PDFs)
        try:
            pdf_document = fitz.open(stream=file_content, filetype="pdf")
            for page_num in range(pdf_document.page_count):
                page = pdf_document[page_num]
                text_parts.append(page.get_text())
            pdf_document.close()

            primary_text = "\n".join(text_parts)

            # If extraction seems good, return it
            if len(primary_text.strip()) > 100:
                return primary_text

        except Exception:
            pass  # Fall through to alternative method

        # Method 2: pdfplumber (better for complex layouts)
        try:
            with pdfplumber.open(io.BytesIO(file_content)) as pdf:
                text_parts = []
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        text_parts.append(text)
                return "\n".join(text_parts)

        except Exception as e:
            raise ResumeParsingError(f"Failed to extract PDF text: {str(e)}")

    async def _extract_from_docx(self, file_content: bytes) -> str:
        """Extract text from DOCX file."""
        try:
            doc = Document(io.BytesIO(file_content))
            paragraphs = [para.text for para in doc.paragraphs if para.text.strip()]
            return "\n".join(paragraphs)
        except Exception as e:
            raise ResumeParsingError(f"Failed to extract DOCX text: {str(e)}")

    def _normalize_text(self, text: str) -> str:
        """
        Normalize text while preserving semantic structure.
        
        - Removes excessive whitespace
        - Standardizes line breaks
        - Preserves section boundaries
        - Does NOT remove meaningful punctuation or formatting
        """
        # Remove excessive whitespace but preserve single line breaks
        text = re.sub(r" +", " ", text)
        text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)

        # Normalize common unicode issues
        text = text.replace("\u2022", "•")  # Bullet points
        text = text.replace("\u2013", "-")  # En dash
        text = text.replace("\u2014", "-")  # Em dash

        return text.strip()

    def _detect_sections(self, text: str) -> Dict[str, str]:
        """
        Detect and extract resume sections.
        
        Returns a dictionary mapping section names to their content.
        This preserves structure for downstream semantic processing.
        """
        sections = {}

        # Find all section headers and their positions
        section_positions = []
        for section_name, pattern in self.compiled_patterns.items():
            for match in pattern.finditer(text):
                section_positions.append((match.start(), section_name))

        # Sort by position
        section_positions.sort()

        # Extract content between sections
        for i, (start_pos, section_name) in enumerate(section_positions):
            # Find end position (start of next section or end of text)
            end_pos = section_positions[i + 1][0] if i + 1 < len(section_positions) else len(text)

            section_content = text[start_pos:end_pos].strip()
            sections[section_name] = section_content

        return sections

    def _parse_skills_section(self, section_text: str) -> List[Skill]:
        """
        Parse skills from section text.
        
        Extracts individual skills while attempting to categorize them.
        This is a heuristic-based approach - semantic understanding
        happens in the embedding layer.
        """
        if not section_text:
            return []

        skills = []

        # Remove the section header
        section_text = re.sub(self.SECTION_PATTERNS["skills"], "", section_text, count=1)

        # Split by common delimiters
        skill_candidates = re.split(r"[,;•\n]", section_text)

        for skill_text in skill_candidates:
            skill_text = skill_text.strip()

            # Filter out noise and very short strings
            if len(skill_text) < 2 or len(skill_text) > 50:
                continue

            # Basic categorization heuristics
            category = self._categorize_skill(skill_text)

            skills.append(
                Skill(name=skill_text, category=category, confidence=0.85)  # Heuristic confidence
            )

        return skills

    def _categorize_skill(self, skill_text: str) -> Optional[str]:
        """Basic skill categorization heuristics."""
        skill_lower = skill_text.lower()

        # Programming languages
        prog_langs = {"python", "java", "javascript", "c++", "go", "rust", "typescript"}
        if any(lang in skill_lower for lang in prog_langs):
            return "programming_language"

        # Frameworks/tools
        frameworks = {"react", "angular", "vue", "django", "flask", "spring", "kubernetes"}
        if any(fw in skill_lower for fw in frameworks):
            return "framework_tool"

        # Soft skills
        soft_skills = {"leadership", "communication", "teamwork", "problem solving"}
        if any(soft in skill_lower for soft in soft_skills):
            return "soft_skill"

        return "other"

    def _parse_experience_section(self, section_text: str) -> List[Experience]:
        """
        Parse work experience entries.
        
        Uses pattern matching to identify company, role, duration,
        and bullet points. This is intentionally conservative to avoid
        hallucination - ambiguous data is preserved for LLM processing.
        """
        if not section_text:
            return []

        experiences = []

        # Remove section header
        section_text = re.sub(self.SECTION_PATTERNS["experience"], "", section_text, count=1)

        # Split by common patterns (company/role typically on separate lines)
        # This is a simplified parser - production would use more sophisticated NLP
        lines = section_text.split("\n")

        current_exp = None
        current_bullets = []

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Check if this looks like a role/company line (heuristic)
            if self._looks_like_header(line):
                # Save previous experience
                if current_exp:
                    current_exp["responsibilities"] = current_bullets
                    experiences.append(Experience(**current_exp))

                # Start new experience
                current_exp = self._parse_experience_header(line)
                current_bullets = []

            # Check if it's a bullet point
            elif line.startswith(("•", "-", "*")) or (current_exp and line):
                cleaned_bullet = line.lstrip("•-* ").strip()
                if cleaned_bullet:
                    current_bullets.append(cleaned_bullet)

        # Save last experience
        if current_exp:
            current_exp["responsibilities"] = current_bullets
            experiences.append(Experience(**current_exp))

        return experiences

    def _looks_like_header(self, line: str) -> bool:
        """Heuristic to detect experience header lines."""
        # Typically shorter, contains dates, or has company indicators
        has_date_pattern = bool(re.search(r"\d{4}|\w{3}\s+\d{4}", line))
        is_short = len(line) < 80
        has_separator = "|" in line or "–" in line

        return has_date_pattern and (is_short or has_separator)

    def _parse_experience_header(self, line: str) -> Dict:
        """Extract company, role, duration from header line."""
        # This is a simplified parser
        # Production would use NER (spaCy) for better extraction

        parts = re.split(r"[|–—]", line)

        return {
            "company": parts[0].strip() if len(parts) > 0 else "Unknown",
            "role": parts[1].strip() if len(parts) > 1 else "Unknown",
            "duration": parts[2].strip() if len(parts) > 2 else "Not specified",
            "responsibilities": [],
            "achievements": [],
            "skills_used": [],
        }

    def _parse_projects_section(self, section_text: str) -> List[Project]:
        """Parse projects section (similar logic to experience)."""
        if not section_text:
            return []

        # Simplified: treat each paragraph as a project
        projects = []
        section_text = re.sub(self.SECTION_PATTERNS["projects"], "", section_text, count=1)

        # Split by double line breaks (project boundaries)
        project_blocks = re.split(r"\n\s*\n", section_text)

        for block in project_blocks:
            block = block.strip()
            if not block or len(block) < 20:
                continue

            lines = block.split("\n")
            name = lines[0].strip()
            description = " ".join(lines[1:]).strip()

            projects.append(
                Project(
                    name=name,
                    description=description,
                    technologies=[],  # Extract in post-processing
                    outcomes=[],
                )
            )

        return projects

    def _parse_education_section(self, section_text: str) -> List[Education]:
        """Parse education section."""
        if not section_text:
            return []

        education_entries = []
        section_text = re.sub(self.SECTION_PATTERNS["education"], "", section_text, count=1)

        # Split by line breaks or common degree patterns
        lines = section_text.split("\n")

        for line in lines:
            line = line.strip()
            if not line or len(line) < 10:
                continue

            # Extract year if present
            year_match = re.search(r"\b(19|20)\d{2}\b", line)
            grad_year = int(year_match.group(0)) if year_match else None

            education_entries.append(
                Education(
                    institution=line.split(",")[0].strip() if "," in line else line,
                    degree="Not specified",  # Requires NER for accurate extraction
                    field=None,
                    graduation_year=grad_year,
                )
            )

        return education_entries


# ============================================================================
# FACTORY FUNCTION
# ============================================================================


def get_resume_parser() -> ResumeParser:
    """Factory function to get resume parser instance."""
    return ResumeParser()
