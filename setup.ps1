# SpeakHier Setup Script for Windows

Write-Host "🚀 Setting up SpeakHier AI Interview Platform..." -ForegroundColor Green

# Check Python version
$pythonVersion = (python --version 2>&1).ToString().Split()[1]
$requiredVersion = [version]"3.11.0"

if ([version]$pythonVersion -lt $requiredVersion) {
    Write-Host "❌ Python 3.11+ required. Found: $pythonVersion" -ForegroundColor Red
    exit 1
}

Write-Host "✅ Python version: $pythonVersion" -ForegroundColor Green

# Create virtual environment
Write-Host "📦 Creating virtual environment..." -ForegroundColor Cyan
python -m venv venv

# Activate virtual environment
Write-Host "🔌 Activating virtual environment..." -ForegroundColor Cyan
& ".\venv\Scripts\Activate.ps1"

# Upgrade pip
Write-Host "⬆️  Upgrading pip..." -ForegroundColor Cyan
python -m pip install --upgrade pip

# Install dependencies
Write-Host "📥 Installing dependencies..." -ForegroundColor Cyan
pip install -r requirements.txt

# Copy .env file if it doesn't exist
if (-Not (Test-Path ".env")) {
    Write-Host "📝 Creating .env file from template..." -ForegroundColor Cyan
    Copy-Item ".env.example" ".env"
    Write-Host "⚠️  Please edit .env with your API keys and credentials" -ForegroundColor Yellow
} else {
    Write-Host "✅ .env file already exists" -ForegroundColor Green
}

# Check if Docker is available
$dockerInstalled = Get-Command docker -ErrorAction SilentlyContinue

if ($dockerInstalled) {
    Write-Host "🐳 Docker detected" -ForegroundColor Cyan
    
    $response = Read-Host "Do you want to start Qdrant and Neo4j with Docker? (y/n)"
    
    if ($response -eq 'y' -or $response -eq 'Y') {
        Write-Host "🚀 Starting Qdrant..." -ForegroundColor Cyan
        try {
            docker run -d -p 6333:6333 --name qdrant qdrant/qdrant
        } catch {
            Write-Host "Qdrant already running or failed to start" -ForegroundColor Yellow
        }
        
        Write-Host "🚀 Starting Neo4j..." -ForegroundColor Cyan
        try {
            docker run -d -p 7474:7474 -p 7687:7687 `
              -e NEO4J_AUTH=neo4j/speakhier123 `
              --name neo4j `
              neo4j:latest
        } catch {
            Write-Host "Neo4j already running or failed to start" -ForegroundColor Yellow
        }
        
        Write-Host "✅ Infrastructure started" -ForegroundColor Green
        Write-Host "   - Qdrant: http://localhost:6333" -ForegroundColor White
        Write-Host "   - Neo4j: http://localhost:7474 (user: neo4j, pass: speakhier123)" -ForegroundColor White
    }
} else {
    Write-Host "⚠️  Docker not found. Please install Qdrant and Neo4j manually." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "✨ Setup complete!" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "1. Edit .env file with your credentials" -ForegroundColor White
Write-Host "2. Activate virtual environment: .\venv\Scripts\Activate.ps1" -ForegroundColor White
Write-Host "3. Run the application: python app/main.py" -ForegroundColor White
Write-Host "4. Visit API docs: http://localhost:8000/docs" -ForegroundColor White
