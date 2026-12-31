"""Local-only, machine-readable system health on stdout."""
import json
from .telemetry import snapshot

if __name__ == "__main__":
    print(json.dumps(snapshot(), indent=2))
