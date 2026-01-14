# SpeakHier Development Guide

## Project Structure

```
SPeakHierPython/
├── app/                    # FastAPI application
│   ├── __init__.py
│   └── main.py            # API endpoints
├── config/                # Configuration management
│   ├── __init__.py
│   └── settings.py        # Pydantic settings
├── models/                # Data models
│   ├── __init__.py
│   └── schemas.py         # Pydantic schemas
├── services/              # Core business logic
│   ├── __init__.py
│   ├── resume_parser.py   # MODULE 1: Resume parsing
│   ├── vector_store.py    # MODULE 2: Vector embeddings
│   ├── knowledge_graph.py # MODULE 3: Knowledge graph
│   ├── context_builder.py # MODULE 4: Context aggregation
│   ├── interview_engine.py# MODULE 5: Interview conductor
│   ├── memory_layer.py    # MODULE 6: Memory management
│   ├── scoring_engine.py  # MODULE 7: Scoring system
│   └── orchestrator.py    # Coordinates all services
├── examples/              # Usage examples
├── tests/                 # Test suite
├── requirements.txt       # Python dependencies
├── .env.example          # Environment template
├── docker-compose.yml    # Infrastructure setup
└── README.md             # Documentation
```

## Adding New Features

### 1. Adding a New Question Category

**File**: `services/interview_engine.py`

```python
# Add to QUESTION_TEMPLATES
QUESTION_TEMPLATES = {
    # ... existing templates
    "problem_solving": """
Based on the candidate's resume showing:
{context}

Generate a problem-solving question that:
1. Presents a realistic scenario from their domain
2. Tests analytical thinking
3. Requires structured approach

Constraints:
{constraints}

Return ONLY the question text.
"""
}
```

**File**: `services/orchestrator.py`

Update `_determine_next_category()` to include new category in rotation.

### 2. Adding New Scoring Dimension

**File**: `models/schemas.py`

```python
class NewDimensionScore(BaseModel):
    """Your new dimension."""
    metric1: float
    metric2: float
    overall: float
```

**File**: `services/scoring_engine.py`

Add scoring method:

```python
async def _score_new_dimension(self, session, insights):
    # Scoring logic
    return NewDimensionScore(...)
```

Update `score_interview()` to include new dimension.

### 3. Adding New Resume Section

**File**: `services/resume_parser.py`

Add pattern to `SECTION_PATTERNS`:

```python
SECTION_PATTERNS = {
    # ... existing
    "certifications": r"(?i)(^|\n)certifications?(\s*:|\s*\n)",
}
```

Add parser method:

```python
def _parse_certifications_section(self, section_text: str) -> List[Certification]:
    # Parsing logic
    pass
```

## Code Style Guide

### 1. Type Hints
Always use type hints:

```python
async def process_data(data: str, count: int) -> Dict[str, Any]:
    pass
```

### 2. Docstrings
Use Google-style docstrings:

```python
def calculate_score(value: float) -> float:
    """
    Calculate normalized score.
    
    Args:
        value: Raw score value
        
    Returns:
        Normalized score (0-100)
        
    Raises:
        ValueError: If value is negative
    """
    pass
```

### 3. Error Handling
Use custom exceptions:

```python
class ServiceError(Exception):
    """Base exception for service errors."""
    pass

try:
    result = await service.process()
except SpecificError as e:
    raise ServiceError(f"Processing failed: {str(e)}") from e
```

### 4. Async/Await
Use async for I/O operations:

```python
# Good
async def fetch_data():
    result = await client.get()
    return result

# Bad
def fetch_data():
    result = client.get()  # Blocking
    return result
```

### 5. Logging
Use structured logging:

```python
import logging

logger = logging.getLogger(__name__)

logger.info("Processing resume", extra={
    "session_id": session_id,
    "file_size": len(content)
})
```

## Testing Guide

### Unit Tests

```python
import pytest
from services.resume_parser import ResumeParser

@pytest.mark.asyncio
async def test_resume_parsing():
    parser = ResumeParser()
    
    # Test with sample PDF
    result = await parser.parse_resume(
        file_content=sample_pdf_bytes,
        filename="test.pdf"
    )
    
    assert result.session_id
    assert len(result.skills) > 0
```

### Integration Tests

```python
@pytest.mark.asyncio
async def test_full_workflow(client):
    # Upload resume
    response = await client.post("/api/v1/resume/upload", ...)
    assert response.status_code == 201
    
    # Start interview
    session_id = response.json()["session_id"]
    response = await client.post("/api/v1/interview/start", ...)
    assert response.status_code == 200
```

## Debugging Tips

### 1. Enable Debug Logging

```python
# .env
LOG_LEVEL=DEBUG
```

### 2. Inspect Vector Store

```python
# Check what's stored in Qdrant
from services.vector_store import get_vector_service

service = await get_vector_service()
results = await service.semantic_search(
    query="Python",
    session_id="your-session-id",
    limit=10
)
print(results)
```

### 3. Inspect Knowledge Graph

```python
# Check graph structure
from services.knowledge_graph import get_graph_service

service = await get_graph_service()
graph = await service.get_resume_subgraph("your-session-id")
print(graph)
```

### 4. Trace Interview Flow

Add logging to track question generation:

```python
# In interview_engine.py
logger.debug("Generating question", extra={
    "turn_number": turn_number,
    "category": category,
    "context_sources": len(context.vector_contexts)
})
```

## Performance Optimization

### 1. Batch Operations

```python
# Bad: Sequential embeddings
for chunk in chunks:
    embedding = await embed(chunk)

# Good: Batch embeddings
embeddings = await embed_batch(chunks)
```

### 2. Connection Pooling

```python
# Use connection pools for databases
self.client = AsyncQdrantClient(
    host=host,
    port=port,
    timeout=30.0,
    # Connection pool configured automatically
)
```

### 3. Caching

```python
from functools import lru_cache

@lru_cache(maxsize=128)
def expensive_computation(key: str) -> str:
    # Cached result
    return result
```

## Deployment Checklist

- [ ] Environment variables configured
- [ ] Database migrations applied
- [ ] API keys rotated for production
- [ ] CORS configured appropriately
- [ ] Rate limiting enabled
- [ ] Authentication added
- [ ] HTTPS/TLS enabled
- [ ] Monitoring configured
- [ ] Logging aggregation setup
- [ ] Backup strategy implemented
- [ ] Load testing completed
- [ ] Security audit performed

## Common Pitfalls

### 1. Not Awaiting Async Functions

```python
# Wrong
result = async_function()

# Correct
result = await async_function()
```

### 2. Blocking I/O in Async Context

```python
# Wrong
def process():
    with open("file.txt") as f:  # Blocking
        data = f.read()

# Correct
async def process():
    async with aiofiles.open("file.txt") as f:
        data = await f.read()
```

### 3. Not Handling Service Failures

```python
# Wrong
result = await external_service.call()

# Correct
try:
    result = await external_service.call()
except ServiceError:
    logger.error("Service failed, using fallback")
    result = fallback_value
```

## Questions & Support

For questions:
1. Check README.md
2. Review code comments
3. Check API documentation at `/docs`
4. Create an issue with:
   - Clear description
   - Steps to reproduce
   - Expected vs actual behavior
   - Relevant logs

---

**Remember**: This is production-ready code. Every design decision has a reason. If something seems complex, there's likely a good reason for it.
