# SpeakHier Architecture Overview

## System Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                        CLIENT LAYER                                  │
│  (Web App, Mobile App, CLI, WebSocket Voice Clients)                │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             │ HTTP/REST + WebSocket
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                     API LAYER (FastAPI)                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐            │
│  │ Resume   │  │Interview │  │ Answer   │  │ Scoring  │            │
│  │ Upload   │  │  Start   │  │ Submit   │  │ Endpoint │            │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘            │
│                                                                       │
│  ┌─────────────────────────────────────────────────────┐ (NEW)      │
│  │         WebSocket Voice Interview Endpoint          │            │
│  │  ws://*/ws/voice/{session_id}                       │            │
│  └─────────────────────────────────────────────────────┘            │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│              ORCHESTRATION LAYER                                     │
│                                                                       │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │              Interview Orchestrator                            │  │
│  │  • Manages workflow state                                      │  │
│  │  • Coordinates service calls                                   │  │
│  │  • Handles error recovery                                      │  │
│  │  • Ensures data consistency                                    │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                                                                       │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │              Voice Pipeline (NEW)                              │  │
│  │  • Mic → STT → Interview Engine → TTS → Speaker               │  │
│  │  • Provider-abstracted design                                  │  │
│  │  • Real-time streaming                                         │  │
│  │  • Voice is I/O only (scoring uses text signals)              │  │
│  └───────────────────────────────────────────────────────────────┘  │
└─────────────┬───────────────────────────────────────────────────────┘
              │
              ├──────────────┬──────────────┬──────────────┐
              ▼              ▼              ▼              ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    SERVICE LAYER                                     │
│                                                                       │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐              │
│  │   Resume     │  │   Vector     │  │  Knowledge   │              │
│  │   Parser     │  │   Store      │  │    Graph     │              │
│  │              │  │              │  │              │              │
│  │ • PDF/DOC    │  │ • Embeddings │  │ • Neo4j      │              │
│  │ • Section    │  │ • Semantic   │  │ • Relations  │              │
│  │   Detection  │  │   Search     │  │ • Traversal  │              │
│  └──────────────┘  └──────────────┘  └──────────────┘              │
│                                                                       │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐              │
│  │   Context    │  │  Interview   │  │    Memory    │              │
│  │   Builder    │  │   Engine     │  │    Layer     │              │
│  │              │  │              │  │              │              │
│  │ • Aggregates │  │ • Question   │  │ • Pattern    │              │
│  │ • Prioritize │  │   Gen        │  │   Detection  │              │
│  │ • Dedup      │  │ • Adaptation │  │ • Insights   │              │
│  └──────────────┘  └──────────────┘  └──────────────┘              │
│                                                                       │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ (NEW)        │
│  │   Scoring    │  │  Whisper STT │  │ ElevenLabs   │              │
│  │   Engine     │  │   Service    │  │ TTS Service  │              │
│  │              │  │              │  │              │              │
│  │ • Technical  │  │ • Streaming  │  │ • Streaming  │              │
│  │ • Behavioral │  │ • Chunk-based│  │ • Voice      │              │
│  │ • Comm       │  │ • No storage │  │   Synthesis  │              │
│  └──────────────┘  └──────────────┘  └──────────────┘              │
└─────────────────────────────────────────────────────────────────────┘
              │              │              │
              ▼              ▼              ▼
┌─────────────────────────────────────────────────────────────────────┐
│                   DATA LAYER                                         │
│                                                                       │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐              │
│  │   Qdrant     │  │    Neo4j     │  │  PostgreSQL  │              │
│  │  (Vector DB) │  │  (Graph DB)  │  │  (Metadata)  │              │
│  │              │  │              │  │              │              │
│  │ • Embeddings │  │ • Skills     │  │ • Sessions   │              │
│  │ • Chunks     │  │ • Projects   │  │ • Scores     │              │
│  │ • Metadata   │  │ • Relations  │  │ • Audit Log  │              │
│  └──────────────┘  └──────────────┘  └──────────────┘              │
└─────────────────────────────────────────────────────────────────────┘
              │              │
              ▼              ▼
┌─────────────────────────────────────────────────────────────────────┐
│                 EXTERNAL SERVICES                                    │
│                                                                       │
│  ┌──────────────┐  ┌──────────────┐                                │
│  │   OpenAI     │  │    Mem0      │                                │
│  │              │  │              │                                │
│  │ • GPT-4      │  │ • Memory API │                                │
│  │ • Embeddings │  │              │                                │
│  └──────────────┘  └──────────────┘                                │
└─────────────────────────────────────────────────────────────────────┘
```

## Data Flow: Complete Interview Cycle

### Phase 1: Resume Processing

```
PDF/DOC Upload
     │
     ├─► Parse & Extract
     │   └─► Structured Data (Skills, Experience, Projects, Education)
     │
     ├─► Generate Embeddings
     │   └─► Store in Qdrant (chunk-level)
     │
     └─► Build Knowledge Graph
         └─► Store in Neo4j (nodes + relationships)
```

### Phase 2: Interview Execution

```
For each turn:

1. Context Building
   ├─► Query Memory Layer (patterns, insights)
   ├─► Query Vector Store (semantic search)
   ├─► Query Knowledge Graph (relationships)
   └─► Aggregate & Prioritize

2. Question Generation
   ├─► LLM + Context → Question
   ├─► Validate (not generic)
   └─► Record in memory

3. Answer Processing
   ├─► Receive candidate answer
   ├─► Analyze quality (LLM)
   ├─► Detect patterns
   ├─► Store insights in memory
   └─► Determine next action

4. Repeat or Complete
   └─► Next question OR Final scoring
```

### Phase 3: Scoring & Decision

```
Interview Complete
     │
     ├─► Score Technical Dimension
     │   ├─► Correctness
     │   ├─► Depth
     │   ├─► Reasoning
     │   └─► Consistency
     │
     ├─► Score Behavioral Dimension
     │   ├─► Ownership
     │   ├─► Decision-making
     │   ├─► Accountability
     │   └─► Learning Mindset
     │
     ├─► Score Communication Dimension
     │   ├─► Clarity
     │   ├─► Structure
     │   ├─► Responsiveness
     │   └─► Stability
     │
     ├─► Detect Contradictions
     ├─► Identify Red Flags
     ├─► Calculate Weighted Score
     │
     └─► Generate Recommendation
         ├─► Strong Hire / Hire / Maybe / No Hire
         ├─► Reasoning (evidence-based)
         ├─► Strengths
         ├─► Areas of Concern
         └─► Confidence Score
```

### Voice Pipeline Flow (NEW)

```
Voice-Enabled Interview Flow
=============================

Client Audio Stream (Mic)
         │
         ├─► WebSocket Connection
         │   ws://*/ws/voice/{session_id}
         │
         ▼
    Audio Chunks (WebM/WAV)
         │
         ├─► Accumulate Buffer (5 sec chunks)
         │
         ▼
    Whisper STT Service
    ├─► OpenAI Whisper API
    ├─► Transcribe to Text
    └─► Emit Transcription Event
         │
         ├─► Send to Client: {"event_type": "transcription", ...}
         │
         ▼
    Detect Complete Answer
    (sentence ending, length, phrases)
         │
         ▼
    Interview Orchestrator
    ├─► Process Answer (text)
    ├─► Store in Memory Layer
    ├─► Update Scoring Signals
    └─► Generate Next Question
         │
         ▼
    ElevenLabs TTS Service
    ├─► Stream Audio Generation
    ├─► Convert Text → MP3
    └─► Optimize for Low Latency
         │
         ▼
    Audio Chunks (MP3)
         │
         ├─► Send to Client: {"event_type": "tts_audio", ...}
         │
         ▼
    Client Audio Player (Speaker)

Key Design Principles:
----------------------
1. Voice is I/O only - scoring uses text signals
2. No raw audio storage (privacy + compliance)
3. Provider-abstracted (swap STT/TTS easily)
4. Async/non-blocking throughout
5. WebSocket for bi-directional streaming
```

## Design Patterns Used

### 1. **Service Layer Pattern**
Each module is an independent service with clear responsibilities

### 2. **Dependency Injection**
Services receive dependencies through constructors (testable)

### 3. **Factory Pattern**
`get_*_service()` functions create properly initialized instances

### 4. **Orchestrator Pattern**
Central coordinator manages complex workflows

### 5. **Async/Await Pattern**
Non-blocking I/O for scalability

### 6. **Repository Pattern**
Abstract data access (Vector Store, Graph Store)

### 7. **Strategy Pattern**
Multiple scoring strategies (Technical, Behavioral, Communication)

## Technology Choices & Justification

| Technology | Purpose | Why This Choice |
|------------|---------|-----------------|
| **FastAPI** | API Framework | Async-first, auto-docs, type safety |
| **Pydantic** | Data Validation | Type safety, serialization, validation |
| **Qdrant** | Vector DB | Performance, metadata support, filtering |
| **Neo4j** | Graph DB | Relationship queries, traversal, ACID |
| **LangChain** | LLM Framework | Abstraction, chain composition |
| **OpenAI GPT-4** | LLM | State-of-art reasoning, follow-up |
| **text-embedding-3-large** | Embeddings | High dimensionality (3072), accuracy |
| **PyMuPDF** | PDF Parsing | Speed, reliability |
| **PostgreSQL** | Metadata | ACID, mature, scalable |

## Scalability Considerations

### Horizontal Scaling
```
Load Balancer
     │
     ├─► FastAPI Instance 1
     ├─► FastAPI Instance 2
     └─► FastAPI Instance N
          │
          └─► Shared: Qdrant, Neo4j, PostgreSQL, Redis
```

### Database Scaling
- **Qdrant**: Clustering support for vector store
- **Neo4j**: Causal clustering for graph queries
- **PostgreSQL**: Read replicas, connection pooling

### Caching Strategy
- **Redis**: Session state, frequently accessed data
- **In-memory**: LRU cache for settings, embeddings

### Rate Limiting
- Per-client rate limits
- OpenAI token budgets
- Queue management for heavy operations

## Security Architecture

```
┌─────────────────────────────────────────┐
│         Security Layers                  │
├─────────────────────────────────────────┤
│ 1. API Key Authentication               │
│ 2. HTTPS/TLS Encryption                 │
│ 3. Input Validation (Pydantic)          │
│ 4. SQL Injection Prevention (ORM)       │
│ 5. Rate Limiting                         │
│ 6. CORS Configuration                    │
│ 7. Environment Variable Security         │
│ 8. Data Encryption at Rest               │
│ 9. Audit Logging                         │
│ 10. Secret Management (Vault)            │
└─────────────────────────────────────────┘
```

## Monitoring & Observability

```
Application Metrics
     │
     ├─► Prometheus (metrics collection)
     │   └─► Grafana (visualization)
     │
     ├─► Logging
     │   ├─► Application logs
     │   ├─► Access logs
     │   └─► Error logs (ELK Stack)
     │
     ├─► Tracing
     │   └─► OpenTelemetry / Jaeger
     │
     └─► Alerts
         ├─► High error rate
         ├─► Slow response times
         └─► System resource usage
```

## Deployment Architecture

### Development
```
Local Machine
  ├─► Python venv
  ├─► Docker Compose (Qdrant, Neo4j)
  └─► Local .env
```

### Staging/Production
```
Cloud Provider (AWS/GCP/Azure)
  │
  ├─► Application Tier
  │   ├─► ECS/Kubernetes Pods
  │   └─► Auto-scaling group
  │
  ├─► Database Tier
  │   ├─► Managed Qdrant Cloud
  │   ├─► Neo4j Aura
  │   └─► RDS PostgreSQL
  │
  ├─► Cache Tier
  │   └─► ElastiCache Redis
  │
  └─► Monitoring
      ├─► CloudWatch/Stackdriver
      └─► Sentry (error tracking)
```

## Future Enhancements

1. **Multi-language Support**: Internationalization
2. **Video Interviews**: Speech-to-text integration
3. **Custom Question Banks**: Industry-specific questions
4. **Interview Analytics**: Dashboards for HR teams
5. **Candidate Feedback**: Post-interview insights
6. **ATS Integration**: Connect with HR systems
7. **Real-time Collaboration**: Multi-interviewer support
8. **Mobile SDK**: Native mobile interview experience

---

**This architecture is designed for:**
- ✅ Production deployment
- ✅ High availability
- ✅ Horizontal scaling
- ✅ Clear separation of concerns
- ✅ Easy testing and debugging
- ✅ Explainable AI decisions
- ✅ Audit compliance
