param(
    [string]$ImageTag = "0.1.0"
)

$ErrorActionPreference = "Stop"
$ImageName = "scalar-voice-engine:$ImageTag"

Write-Host "==> 1. Validate development and production Compose configs"
docker compose -f compose.dev.yaml config --quiet
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$env:VOICE_ENGINE_ENV_FILE = "./services/voice-engine/.env.production.example"
docker compose -f compose.production.yaml config --quiet
Remove-Item Env:VOICE_ENGINE_ENV_FILE -ErrorAction SilentlyContinue
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> 2. Run Ruff and full Pytest suite in development container"
docker compose up -d voice-engine
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
docker compose exec -T voice-engine ruff check .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
docker compose exec -T voice-engine ruff format --check .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
docker compose exec -T voice-engine pytest -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
docker compose exec -T voice-engine python -m evaluation.cli validate --manifest evaluation/datasets/dev_fixture/manifest.json
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> 3. Build production Docker image ($ImageName)"
docker build --target production -t $ImageName .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
docker image inspect $ImageName --format "Image={{.RepoTags}} SizeBytes={{.Size}}"

Write-Host "==> 4. Verify production image hygiene"
docker run --rm $ImageName python -c "import importlib.util, os, pathlib, sys; assert os.getuid() != 0; assert not pathlib.Path('/app/.env').exists(); assert not pathlib.Path('/app/tests').exists(); assert not pathlib.Path('/app/evaluation').exists(); assert importlib.util.find_spec('pytest') is None; assert importlib.util.find_spec('ruff') is None; print('PROD_HYGIENE_OK')"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Release verification completed cleanly for $ImageName."
