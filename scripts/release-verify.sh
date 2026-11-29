#!/usr/bin/env bash
set -euo pipefail

# Provider-neutral local/VM release verification script for Scalar Voice Engine.
# Never invokes paid external Sarvam APIs and never pushes images automatically.

IMAGE_TAG="${1:-0.1.0}"
IMAGE_NAME="scalar-voice-engine:${IMAGE_TAG}"

echo "==> 1. Validate Compose files"
docker compose -f compose.dev.yaml config --quiet
VOICE_ENGINE_ENV_FILE=./services/voice-engine/.env.production.example docker compose -f compose.production.yaml config --quiet

echo "==> 2. Run Ruff + Pytest (development container)"
docker compose up -d voice-engine
docker compose exec -T voice-engine ruff check .
docker compose exec -T voice-engine ruff format --check .
docker compose exec -T voice-engine pytest -v
docker compose exec -T voice-engine python -m evaluation.cli validate --manifest evaluation/datasets/dev_fixture/manifest.json

echo "==> 3. Build production Docker image (${IMAGE_NAME})"
docker build --target production -t "${IMAGE_NAME}" .
docker image inspect "${IMAGE_NAME}" --format 'Image={{.RepoTags}} SizeBytes={{.Size}}'

echo "==> 4. Verify production image hygiene (no .env, tests, evaluation, pytest, ruff)"
docker run --rm "${IMAGE_NAME}" sh -c '
  id
  test "$(id -u)" -ne 0
  test ! -f /app/.env
  test ! -d /app/tests
  test ! -d /app/evaluation
  if python -c "import pytest" 2>/dev/null; then echo "ERROR: pytest present"; exit 1; fi
  if command -v ruff >/dev/null 2>&1; then echo "ERROR: ruff present"; exit 1; fi
'

echo "==> Release verification completed cleanly for ${IMAGE_NAME}."
