# 🚀 Quick Start Guide - SpeakHier AI Interview Platform

Get up and running in **10 minutes** (text interviews) or **15 minutes** (with voice).

## Prerequisites

- Python 3.11 or higher
- Docker (for databases)
- OpenAI API key
- **ElevenLabs API key** (for voice features)
- 4GB RAM minimum

## Step 1: Clone & Setup (2 minutes)

### Windows
```powershell
cd SPeakHierPython

# Run setup script
.\setup.ps1

# Activate virtual environment
.\venv\Scripts\Activate.ps1
```

### Linux/Mac
```bash
cd SPeakHierPython

# Run setup script
chmod +x setup.sh
./setup.sh

# Activate virtual environment
source venv/bin/activate
```

## Step 2: Configure Environment (2 minutes)

Edit the `.env` file with your credentials:

```bash
# Required: OpenAI API Key (for GPT-4 and Whisper)
OPENAI_API_KEY=sk-your-actual-api-key-here

# Required: ElevenLabs API Key (for voice features)
ELEVENLABS_API_KEY=your_elevenlabs_api_key_here

# Required: Neo4j Password
NEO4J_PASSWORD=your_secure_password

# Optional: If using Qdrant Cloud
# QDRANT_API_KEY=your_qdrant_api_key

# Optional: Voice Configuration (defaults are fine)
# ELEVENLABS_VOICE_ID=21m00Tcm4TlvDq8ikWAM  # Rachel (neutral)
# WHISPER_MODEL=whisper-1
# VOICE_ENABLE_STT=true
# VOICE_ENABLE_TTS=true
```

**Get API Keys**:
- OpenAI: https://platform.openai.com/api-keys
- ElevenLabs: https://elevenlabs.io/ (sign up and get free tier)

## Step 3: Start Infrastructure (3 minutes)

```bash
# Start Qdrant, Neo4j, PostgreSQL with Docker
docker-compose up -d

# Verify containers are running
docker ps
```

You should see:
- `speakhier-qdrant` on port 6333
- `speakhier-neo4j` on ports 7474, 7687
- `speakhier-postgres` on port 5432

**Neo4j Browser**: http://localhost:7474 (user: neo4j, password: from .env)

## Step 4: Verify Setup (1 minute)

```bash
python verify_setup.py
```

You should see:
```
✅ Python Version
✅ Package Imports
✅ Environment File
✅ Configuration
✅ Data Models
✅ Services
✨ All checks passed! System ready.
```

## Step 5: Start API Server (1 minute)

```bash
python app/main.py
```

Or with auto-reload:
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**API Documentation**: http://localhost:8000/docs

## Step 6: Test the System (1 minute)

### Option A: Using the Interactive API Docs

1. Go to http://localhost:8000/docs
2. Try the `/health` endpoint
3. Upload a resume using `/api/v1/resume/upload`
4. Start an interview with the returned session_id

### Option B: Using curl

```bash
# Health check
curl http://localhost:8000/health

# Upload resume (replace with actual file)
curl -X POST "http://localhost:8000/api/v1/resume/upload" \
  -F "file=@your_resume.pdf" \
  -F "candidate_id=TEST001"
```

### Option C: Using Python Client

```python
# See examples/demo_usage.py for complete example
import asyncio
from examples.demo_usage import SpeakHierClient

async def quick_test():
    client = SpeakHierClient()
    result = await client.upload_resume("path/to/resume.pdf")
    print(f"Session ID: {result['session_id']}")

asyncio.run(quick_test())
```

## 🎉 Success!

You now have SpeakHier running with **full voice capabilities**! 

## Voice Interview Setup (Optional - 5 minutes)

### Test Voice Services

```bash
# Test TTS (Text-to-Speech)
curl -X POST "http://localhost:8000/api/v1/voice/synthesize" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "test",
    "question_text": "Hello, this is a test of the voice system."
  }' \
  --output test_audio.mp3

# Play the audio file to verify TTS works
```

### Run Voice Interview Example

```bash
# See the voice interview demo
python examples/voice_interview_demo.py

# Or follow the WebSocket example in README.md
```

### Voice Interview Flow

1. **Upload resume** via REST API
2. **Start interview** via REST API (get first question)
3. **Connect WebSocket**: `ws://localhost:8000/ws/voice/{session_id}`
4. **Stream audio** from microphone to server
5. **Receive transcriptions** and audio responses
6. **Complete interview** and get score

See [VOICE_INTEGRATION.md](VOICE_INTEGRATION.md) for complete voice documentation.

## Next Steps

1. **Read the docs**: Check out [README.md](README.md) for full documentation
2. **Explore the API**: Visit http://localhost:8000/docs
3. **Run text interview**: Follow [examples/demo_usage.py](examples/demo_usage.py)
4. **Try voice interview**: Follow [examples/voice_interview_demo.py](examples/voice_interview_demo.py)
5. **Understand architecture**: See [ARCHITECTURE.md](ARCHITECTURE.md)
6. **Voice integration details**: See [VOICE_INTEGRATION.md](VOICE_INTEGRATION.md)

## Common Issues

### "Import errors"
```bash
# Ensure virtual environment is activated
source venv/bin/activate  # Linux/Mac
.\venv\Scripts\Activate.ps1  # Windows

# Reinstall dependencies
pip install -r requirements.txt
```

### "Database connection failed"
```bash
# Check Docker containers are running
docker ps

# Restart containers
docker-compose down
docker-compose up -d
```

### "OpenAI rate limit"
- Check your API key has credits
- Reduce concurrent requests
- The system has built-in retry logic (tenacity)

### "Neo4j authentication failed"
```bash
# Reset Neo4j password
docker exec -it speakhier-neo4j cypher-shell -u neo4j -p neo4j
# Then: ALTER USER neo4j SET PASSWORD 'your_new_password'
```

### "ElevenLabs API error" ✨ NEW
- Verify your API key in `.env`
- Check ElevenLabs account has credits
- Free tier: 10,000 characters/month
- Upgrade at: https://elevenlabs.io/pricing

### "WebSocket connection failed" ✨ NEW
- Ensure server is running (`python app/main.py`)
- Check firewall allows WebSocket connections
- Verify session_id is valid (from resume upload)

## Production Deployment

For production deployment, see:
- [DEPLOYMENT.md](DEPLOYMENT.md) (if created)
- Update `.env` with production credentials
- Use managed services (Qdrant Cloud, Neo4j Aura, RDS)
- Enable HTTPS/TLS (wss:// for WebSocket)
- Configure authentication
- Set up monitoring
- Consider ElevenLabs Pro tier for production voice

## Support

- **Documentation**: [README.md](README.md)
- **Architecture**: [ARCHITECTURE.md](ARCHITECTURE.md)
- **Development**: [DEVELOPMENT.md](DEVELOPMENT.md)
- **API Docs**: http://localhost:8000/docs (when running)

---

**Ready to conduct AI-powered interviews! 🎤**
