# SpeakHier AI Interview Platform

> Enterprise-grade AI-powered interview platform with voice capabilities for auditable, explainable hiring decisions

## 🎯 Overview

SpeakHier is a production-ready AI interview platform that conducts intelligent, adaptive interviews with candidates. Unlike traditional interview systems, SpeakHier:

- **Parses resumes semantically** - Goes beyond keyword matching
- **Builds knowledge graphs** - Understands relationships between skills, projects, and experience
- **Conducts adaptive interviews** - Questions adjust based on candidate responses (text or voice)
- **Voice-enabled interviews** - Real-time Speech-to-Text (Whisper) and Text-to-Speech (ElevenLabs)
- **Maintains interview memory** - Detects patterns, contradictions, and hesitations
- **Scores objectively** - Multi-dimensional scoring with explainable reasoning
- **Generates hiring recommendations** - With full audit trail and reasoning

## 🏗️ System Architecture

```
Resume Upload (PDF/DOC)
         ↓
Resume Parser (PyMuPDF/pdfplumber)
         ↓
   ┌──────────┴──────────┐
   ↓                     ↓
Vector Store         Knowledge Graph
(Qdrant)               (Neo4j)
   ↓                     ↓
   └──────────┬──────────┘
         ↓
   Context Builder
         ↓
   AI Interview Engine ←──→ Memory Layer
   (LangChain + GPT)        (Mem0)
         ↓
   Scoring Engine
         ↓
Final Recommendation

Voice Pipeline (Optional):
Mic → WebSocket → Whisper STT → Interview Engine → ElevenLabs TTS → Speaker
```

## 🧩 Core Modules

### 1. Resume Ingestion & Parsing (`services/resume_parser.py`)
- Multi-format support (PDF, DOC, DOCX)
- Intelligent section detection
- Structured data extraction
- Noise handling and normalization

### 2. Vector Embeddings (`services/vector_store.py`)
- Chunk-level embeddings (NOT single resume embedding)
- OpenAI text-embedding-3-large (3072 dimensions)
- Metadata-rich storage for explainability
- Semantic search with filtering

### 3. Knowledge Graph (`services/knowledge_graph.py`)
- Neo4j graph database
- Nodes: Skills, Projects, Experience, Concepts
- Relationships: USES, REQUIRES, RELATED_TO, BELONGS_TO
- Contradiction detection via graph analysis

### 4. Context Builder (`services/context_builder.py`)
- Aggregates context from vector, graph, and memory
- Token budget management
- Relevance scoring and prioritization
- Prevents LLM hallucination

### 5. AI Interview Engine (`services/interview_engine.py`)
- Adaptive question generation
- Dynamic difficulty adjustment
- Follow-up questioning
- LLM-powered but constrained by context

### 6. Memory Layer (`services/memory_layer.py`)
- Stores distilled insights (not raw conversation)
- Pattern detection (hesitations, contradictions)
- Topic tracking (avoids repetition)
- Influences scoring

### 7. Scoring Engine (`services/scoring_engine.py`)
- **Technical**: Correctness, Depth, Reasoning, Consistency
- **Behavioral**: Ownership, Decision-making, Accountability, Learning
- **Communication**: Clarity, Structure, Responsiveness, Stability
- Weighted aggregation with configurable weights
- Evidence-based scoring with audit trail

### 8. Orchestrator (`services/orchestrator.py`)
- Coordinates all services
- Manages interview state
- Handles error recovery
- Ensures data consistency

### 9. Voice Pipeline (`services/voice/voice_pipeline.py`) ✨ NEW
- **STT Service** (`services/stt/whisper.py`): OpenAI Whisper for speech-to-text
- **TTS Service** (`services/tts/elevenlabs.py`): ElevenLabs for text-to-speech
- Real-time WebSocket streaming
- Provider-abstracted design
- Voice is I/O only - scoring uses text signals

## 📋 Prerequisites

- Python 3.11+
- Qdrant (vector database)
- Neo4j (graph database)
- PostgreSQL (metadata storage - future)
- OpenAI API key (for GPT-4 and Whisper)
- ElevenLabs API key (for TTS)

## 🚀 Quick Start

### 1. Clone and Setup

```bash
cd SPeakHierPython

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
# Copy example env file
cp .env.example .env

# Edit .env with your credentials
# - OpenAI API key
# - Qdrant connection
# - Neo4j credentials
```

### 3. Start Infrastructure

**Qdrant (Vector Database)**:
```bash
# Docker
docker run -p 6333:6333 qdrant/qdrant

# Or use Qdrant Cloud
```

**Neo4j (Graph Database)**:
```bash
# Docker
docker run -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/your_password \
  neo4j:latest

# Or use Neo4j Aura
```

### 4. Run Application

```bash
# Development mode
python app/main.py

# Or with uvicorn
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API will be available at: `http://localhost:8000`

API Documentation: `http://localhost:8000/docs`

## 📡 API Usage

### 1. Upload Resume

```bash
curl -X POST "http://localhost:8000/api/v1/resume/upload" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@candidate_resume.pdf" \
  -F "candidate_id=CAND123"
```

**Response**:
```json
{
  "session_id": "uuid-here",
  "status": "success",
  "stats": {
    "skills_extracted": 15,
    "experience_entries": 3,
    "projects_extracted": 4,
    "vector_chunks_stored": 22,
    "graph_nodes_created": 45
  }
}
```

### 2. Start Interview

```bash
curl -X POST "http://localhost:8000/api/v1/interview/start" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "uuid-from-step-1",
    "interview_type": "standard"
  }'
```

**Response**:
```json
{
  "session_id": "uuid-here",
  "status": "started",
  "question": {
    "question_id": "q-uuid",
    "question_text": "I see you worked on a microservices project using Python and Docker. Can you walk me through how you handled service discovery and inter-service communication?",
    "difficulty": "intermediate",
    "category": "technical"
  },
  "turn_number": 1
}
```

### 3. Submit Answer

```bash
curl -X POST "http://localhost:8000/api/v1/interview/answer" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "uuid-here",
    "question_id": "q-uuid",
    "answer_text": "In our microservices architecture, we used Consul for service discovery..."
  }'
```

**Response**:
```json
{
  "interview_complete": false,
  "question": {
    "question_id": "q-uuid-2",
    "question_text": "That's interesting. How did you handle failure scenarios...",
    "difficulty": "advanced",
    "category": "technical"
  },
  "turn_number": 2,
  "remaining_questions": 13
}
```

### 4. Complete Interview

```bash
curl -X POST "http://localhost:8000/api/v1/interview/complete?session_id=uuid-here"
```

**Response**:
```json
{
  "session_id": "uuid-here",
  "status": "completed",
  "final_score": {
    "technical": {
      "correctness": 82.5,
      "depth": 78.3,
      "reasoning": 85.0,
      "consistency": 80.0,
      "overall": 81.2
    },
    "behavioral": {
      "ownership": 75.0,
      "decision_making": 78.5,
      "accountability": 72.0,
      "learning_mindset": 80.0,
      "overall": 76.1
    },
    "communication": {
      "clarity": 88.0,
      "structure": 82.0,
      "responsiveness": 85.0,
      "stability": 84.5,
      "overall": 85.2
    },
    "final_score": 80.5,
    "recommendation": "Hire",
    "reasoning": [
      "Technical: 81.2/100 (Strong correctness and reasoning)",
      "Behavioral: 76.1/100 (Good ownership and learning mindset)",
      "Communication: 85.2/100 (Excellent clarity and structure)",
      "Interview completed with 15 questions"
    ],
    "strengths": [
      "Strong technical capabilities demonstrated",
      "Outstanding communication skills"
    ],
    "areas_of_concern": [],
    "confidence": 0.95
  }
}
```

### 5. Voice Interview (WebSocket) ✨ NEW

Connect to WebSocket for voice-enabled interview:

```javascript
// JavaScript client example
const ws = new WebSocket('ws://localhost:8000/ws/voice/uuid-here');

ws.onopen = () => {
  console.log('Voice session connected');
  
  // Start recording audio from microphone
  navigator.mediaDevices.getUserMedia({ audio: true })
    .then(stream => {
      const mediaRecorder = new MediaRecorder(stream);
      
      mediaRecorder.ondataavailable = (event) => {
        // Send audio chunks to server
        ws.send(event.data);
      };
      
      mediaRecorder.start(1000); // Send chunks every second
    });
};

ws.onmessage = (event) => {
  const message = JSON.parse(event.data);
  
  switch(message.event_type) {
    case 'transcription':
      console.log('You said:', message.data.text);
      break;
      
    case 'tts_audio':
      // Receive audio response from interviewer
      const audioData = message.data.audio; // hex-encoded MP3
      playAudio(audioData);
      break;
      
    case 'error':
      console.error('Error:', message.error);
      break;
  }
};
```

**Python client example:**

```python
import asyncio
import websockets

async def voice_interview(session_id: str):
    uri = f"ws://localhost:8000/ws/voice/{session_id}"
    
    async with websockets.connect(uri) as websocket:
        # Send audio chunks
        with open("audio_chunk.webm", "rb") as f:
            audio_data = f.read()
            await websocket.send(audio_data)
        
        # Receive responses
        async for message in websocket:
            response = json.loads(message)
            print(f"Event: {response['event_type']}")
```

**TTS Question Synthesis:**

```bash
curl -X POST "http://localhost:8000/api/v1/voice/synthesize" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "uuid-here",
    "question_text": "Can you tell me about your experience with Python?"
  }' \
  --output question_audio.mp3
```

## ⚙️ Configuration

Edit `.env` file to customize:

```bash
# Scoring Weights (must sum to 1.0)
SCORE_WEIGHT_TECHNICAL=0.40
SCORE_WEIGHT_BEHAVIORAL=0.35
SCORE_WEIGHT_COMMUNICATION=0.25

# Interview Settings
MAX_INTERVIEW_QUESTIONS=15
QUESTION_DIFFICULTY_ADAPTATION=True
ENABLE_CONTRADICTION_DETECTION=True

# Voice Services (NEW)
ELEVENLABS_API_KEY=your_elevenlabs_api_key_here
ELEVENLABS_VOICE_ID=21m00Tcm4TlvDq8ikWAM  # Rachel (neutral)
WHISPER_MODEL=whisper-1
VOICE_ENABLE_STT=true
VOICE_ENABLE_TTS=true
```

## 🧪 Design Decisions & Rationale

### Why Chunk-Level Embeddings?
Single resume embeddings lose granularity. We embed each section separately to enable targeted retrieval (e.g., "Find Python experience").

### Why Knowledge Graph + Vector Store?
- **Vectors**: Semantic similarity ("Python" ≈ "programming")
- **Graph**: Structural relationships ("Project X uses Skill Y")
- Together: More complete understanding

### Why Memory Layer?
Enables context-aware questioning and contradiction detection without storing raw conversation data.

### Why Multi-Dimensional Scoring?
Single scores hide important details. Breaking down into Technical, Behavioral, and Communication reveals specific strengths and weaknesses.

### Why LLM Temperature 0.7 for Questions?
Balances consistency (low temp) with question diversity (high temp). We want varied questions, not identical ones.

### Why LLM Temperature 0.3 for Scoring?
Scoring should be consistent and reproducible. Lower temperature reduces variance.

## 🔒 Bias & Ethics

The system is designed to:
- **Ignore**: Name, college tier, gender, accent, demographics
- **Focus on**: Skills, experience, reasoning, behavior
- **Provide**: Full audit trail for every score
- **Enable**: Human review and override

**Important**: The system generates recommendations, NOT final decisions. Human review is mandatory.

## 📊 Database Schema

### Qdrant Collections
```
Collection: speakhier_resumes
- Vectors: 3072-dimensional embeddings
- Payload:
  - session_id (indexed)
  - section_type (indexed)
  - text
  - confidence
  - metadata
```

### Neo4j Graph Schema
```
Nodes:
- (:Skill {name, category, session_id})
- (:Project {id, name, description, session_id})
- (:Experience {id, company, role, session_id})
- (:Concept {name})

Relationships:
- (:Project)-[:USES]->(:Skill)
- (:Experience)-[:USED]->(:Skill)
- (:Skill)-[:BELONGS_TO]->(:Concept)
```

## 🧹 Code Quality

```bash
# Format code
black .

# Lint code
ruff .

# Run tests
pytest
```

## 🐛 Troubleshooting

### "Failed to connect to Qdrant"
- Ensure Qdrant is running: `docker ps`
- Check `QDRANT_HOST` and `QDRANT_PORT` in `.env`

### "Neo4j authentication failed"
- Verify `NEO4J_PASSWORD` matches your Neo4j instance
- Check Neo4j is running: `docker ps` or Neo4j Aura dashboard

### "OpenAI rate limit exceeded"
- Check your OpenAI API key has sufficient credits
- Consider adding retry logic (already implemented via tenacity)

### "Resume parsing failed"
- Ensure file is valid PDF/DOC/DOCX
- Check file size < 10MB
- Try with different PDF library (configure in settings)

## 🚦 Production Deployment

### Environment Checklist
- [ ] Use production OpenAI API key with rate limits
- [ ] Deploy Qdrant cluster (not single instance)
- [ ] Deploy Neo4j cluster with backups
- [ ] Add PostgreSQL for persistent session storage
- [ ] Configure CORS appropriately
- [ ] Enable authentication/authorization
- [ ] Set up monitoring (Prometheus + Grafana)
- [ ] Configure logging aggregation
- [ ] Set up error tracking (Sentry)
- [ ] Add rate limiting per client
- [ ] Enable HTTPS/TLS

### Scaling Considerations
- **Horizontal scaling**: FastAPI is stateless (use load balancer)
- **Vector DB**: Qdrant supports clustering
- **Graph DB**: Neo4j supports clustering
- **Memory**: Move from in-memory to Redis/Memcached
- **Sessions**: Move to PostgreSQL or DynamoDB

## 📚 Further Reading

- [LangChain Documentation](https://python.langchain.com/)
- [Qdrant Documentation](https://qdrant.tech/documentation/)
- [Neo4j Documentation](https://neo4j.com/docs/)
- [OpenAI Embeddings Guide](https://platform.openai.com/docs/guides/embeddings)

## 🤝 Contributing

This is a production-ready reference implementation. For customization:

1. Fork the repository
2. Create feature branch
3. Follow coding standards (Black + Ruff)
4. Add tests for new features
5. Submit pull request

## 📄 License

MIT License - See LICENSE file for details

## ✨ Key Features Summary

- ✅ Multi-format resume parsing (PDF/DOC/DOCX)
- ✅ Semantic embeddings with Qdrant
- ✅ Knowledge graph with Neo4j
- ✅ Adaptive AI interviews
- ✅ Memory-based pattern detection
- ✅ Multi-dimensional scoring
- ✅ Explainable recommendations
- ✅ Contradiction detection
- ✅ Bias-aware design
- ✅ RESTful API with FastAPI
- ✅ Async/await throughout
- ✅ Type hints with Pydantic
- ✅ Comprehensive error handling
- ✅ Production-ready architecture

---

**Built with precision for enterprise hiring. Every decision has a reason. Every score has evidence.**

For questions or support, see documentation or create an issue.
