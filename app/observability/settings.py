from dataclasses import dataclass
from pathlib import Path
import os

@dataclass(frozen=True)
class LoggingSettings:
    directory: Path = Path(__file__).resolve().parents[2] / 'logs'
    level: str = 'INFO'
    max_bytes: int = 5 * 1024 * 1024
    backups: int = 5

    def __post_init__(self):
        if self.level not in {'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'}:
            raise ValueError('Invalid logging level')
        if not 1024 <= self.max_bytes <= 100 * 1024 * 1024 or not 1 <= self.backups <= 20:
            raise ValueError('Invalid log rotation settings')

    @classmethod
    def from_env(cls):
        return cls(level=os.getenv('ITASSIST_LOG_LEVEL', 'INFO').strip().upper())
