#!/usr/bin/env bash

# SpeakHier Setup Script

set -e

echo "🚀 Setting up SpeakHier AI Interview Platform..."

# Check Python version
python_version=$(python3 --version 2>&1 | awk '{print $2}')
required_version="3.11"

if [ "$(printf '%s\n' "$required_version" "$python_version" | sort -V | head -n1)" != "$required_version" ]; then
    echo "❌ Python 3.11+ required. Found: $python_version"
    exit 1
fi

echo "✅ Python version: $python_version"

# Create virtual environment
echo "📦 Creating virtual environment..."
python3 -m venv venv

# Activate virtual environment
echo "🔌 Activating virtual environment..."
source venv/bin/activate || . venv/Scripts/activate

# Upgrade pip
echo "⬆️  Upgrading pip..."
pip install --upgrade pip

# Install dependencies
echo "📥 Installing dependencies..."
pip install -r requirements.txt

# Copy .env file if it doesn't exist
if [ ! -f .env ]; then
    echo "📝 Creating .env file from template..."
    cp .env.example .env
    echo "⚠️  Please edit .env with your API keys and credentials"
else
    echo "✅ .env file already exists"
fi

# Check if Docker is running
if command -v docker &> /dev/null; then
    echo "🐳 Docker detected"
    
    read -p "Do you want to start Qdrant and Neo4j with Docker? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo "🚀 Starting Qdrant..."
        docker run -d -p 6333:6333 --name qdrant qdrant/qdrant || echo "Qdrant already running or failed to start"
        
        echo "🚀 Starting Neo4j..."
        docker run -d -p 7474:7474 -p 7687:7687 \
          -e NEO4J_AUTH=neo4j/speakhier123 \
          --name neo4j \
          neo4j:latest || echo "Neo4j already running or failed to start"
        
        echo "✅ Infrastructure started"
        echo "   - Qdrant: http://localhost:6333"
        echo "   - Neo4j: http://localhost:7474 (user: neo4j, pass: speakhier123)"
    fi
else
    echo "⚠️  Docker not found. Please install Qdrant and Neo4j manually."
fi

echo ""
echo "✨ Setup complete!"
echo ""
echo "Next steps:"
echo "1. Edit .env file with your credentials"
echo "2. Activate virtual environment: source venv/bin/activate"
echo "3. Run the application: python app/main.py"
echo "4. Visit API docs: http://localhost:8000/docs"
echo ""
echo "For Windows users: Use venv\\Scripts\\activate instead"
