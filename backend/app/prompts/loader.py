import yaml
import os
from functools import lru_cache
from app.config import get_settings

settings = get_settings()
PROMPTS_DIR = os.path.join(os.path.dirname(__file__))


@lru_cache(maxsize=10)
def load_prompt(version: str = None) -> dict:
    """Load a versioned prompt config from YAML. Defaults to settings.prompt_version."""
    v = version or settings.prompt_version
    path = os.path.join(PROMPTS_DIR, f"{v}.yaml")
    if not os.path.exists(path):
        # Fallback to v1
        path = os.path.join(PROMPTS_DIR, "v1.yaml")
    with open(path, "r") as f:
        return yaml.safe_load(f)
