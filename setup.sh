#!/usr/bin/env bash
set -e

cd "$(dirname "$0")/backend"

echo "Creating virtual environment..."
python3 -m venv .venv
source .venv/bin/activate

echo "Installing dependencies..."
pip install -q -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo ""
  echo "Add your ANTHROPIC_API_KEY to backend/.env, then run:"
  echo "  cd backend && source .venv/bin/activate && uvicorn main:app --reload"
else
  echo ""
  echo "Run the server:"
  echo "  cd backend && source .venv/bin/activate && uvicorn main:app --reload"
fi
