"""Load API keys from the voice-engine .env without printing them."""
from pathlib import Path
def load():
    env = {}
    for p in [Path(__file__).resolve().parents[2] / "services/voice-engine/.env",
              Path(__file__).resolve().parents[2] / ".env"]:
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    env.setdefault(k.strip(), v.strip().strip('"'))
    return env
