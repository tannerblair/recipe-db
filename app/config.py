import os
from pathlib import Path


class Settings:
    def __init__(self) -> None:
        self.model: str = os.environ.get("RECIPE_MODEL", "claude-opus-4-8")
        self.data_dir: Path = Path(os.environ.get("DATA_DIR", "./data"))
        self.port: int = int(os.environ.get("PORT", "8176"))

    @property
    def api_key_present(self) -> bool:
        return bool(os.environ.get("ANTHROPIC_API_KEY"))


settings = Settings()
