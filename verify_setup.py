"""
Installation verification script for SpeakHier platform.

Run this after setup to verify all components are working.
"""

import sys


def check_python_version():
    """Check Python version is 3.11+."""
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 11):
        print("❌ Python 3.11+ required")
        return False
    print(f"✅ Python {version.major}.{version.minor}.{version.micro}")
    return True


def check_imports():
    """Check all required packages can be imported."""
    packages = [
        ("fastapi", "FastAPI"),
        ("pydantic", "Pydantic"),
        ("langchain", "LangChain"),
        ("langchain_openai", "LangChain OpenAI"),
        ("openai", "OpenAI"),
        ("qdrant_client", "Qdrant Client"),
        ("neo4j", "Neo4j Driver"),
        ("fitz", "PyMuPDF"),
        ("pdfplumber", "pdfplumber"),
        ("docx", "python-docx"),
    ]

    all_ok = True
    for package, name in packages:
        try:
            __import__(package)
            print(f"✅ {name}")
        except ImportError:
            print(f"❌ {name} - run: pip install -r requirements.txt")
            all_ok = False

    return all_ok


def check_env_file():
    """Check .env file exists."""
    import os

    if os.path.exists(".env"):
        print("✅ .env file exists")
        return True
    else:
        print("❌ .env file missing - copy from .env.example")
        return False


def check_config():
    """Check configuration loads properly."""
    try:
        from config.settings import get_settings

        settings = get_settings()
        print("✅ Configuration loads")

        # Check critical settings
        if not settings.openai_api_key or settings.openai_api_key == "your_openai_api_key_here":
            print("⚠️  OpenAI API key not configured")
            return False

        return True
    except Exception as e:
        print(f"❌ Configuration error: {e}")
        return False


def check_models():
    """Check data models import correctly."""
    try:
        from models.schemas import (
            ParsedResume,
            InterviewSession,
            FinalScore,
        )

        print("✅ Data models load")
        return True
    except Exception as e:
        print(f"❌ Model import error: {e}")
        return False


def check_services():
    """Check services import correctly."""
    try:
        from services.resume_parser import ResumeParser
        from services.vector_store import VectorEmbeddingService
        from services.knowledge_graph import KnowledgeGraphService
        from services.interview_engine import AIInterviewEngine
        from services.scoring_engine import ScoringEngine

        print("✅ Services load")
        return True
    except Exception as e:
        print(f"❌ Service import error: {e}")
        return False


async def check_databases():
    """Check database connections."""
    import asyncio

    print("\n🔍 Checking database connections...")

    # Check Qdrant
    try:
        from qdrant_client import QdrantClient

        client = QdrantClient(host="localhost", port=6333, timeout=5)
        client.get_collections()
        print("✅ Qdrant connection")
    except Exception as e:
        print(f"⚠️  Qdrant not available: {e}")

    # Check Neo4j
    try:
        from neo4j import GraphDatabase

        driver = GraphDatabase.driver(
            "bolt://localhost:7687", auth=("neo4j", "test"), max_connection_lifetime=5
        )
        driver.verify_connectivity()
        driver.close()
        print("✅ Neo4j connection")
    except Exception as e:
        print(f"⚠️  Neo4j not available: {e}")


def main():
    """Run all verification checks."""
    print("🔍 SpeakHier Installation Verification\n")

    checks = [
        ("Python Version", check_python_version()),
        ("Package Imports", check_imports()),
        ("Environment File", check_env_file()),
        ("Configuration", check_config()),
        ("Data Models", check_models()),
        ("Services", check_services()),
    ]

    print("\n" + "=" * 50)
    print("VERIFICATION SUMMARY")
    print("=" * 50)

    passed = sum(1 for _, result in checks if result)
    total = len(checks)

    for name, result in checks:
        status = "✅" if result else "❌"
        print(f"{status} {name}")

    print("=" * 50)
    print(f"\nPassed: {passed}/{total}")

    if passed == total:
        print("\n✨ All checks passed! System ready.")
        print("\nNext steps:")
        print("1. Start infrastructure: docker-compose up -d")
        print("2. Run application: python app/main.py")
        print("3. Visit API docs: http://localhost:8000/docs")
        return 0
    else:
        print("\n⚠️  Some checks failed. Please resolve issues above.")
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
