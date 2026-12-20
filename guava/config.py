"""Persistent toggle configuration for Guava's modular 'rocks' (Caveman-style)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path

ROCKS = ("say_less", "read_less", "auto", "blocks", "waste_fixes")
VOICE_LEVELS = ("lite", "full", "ultra", "super_ultra", "mega")


@dataclass
class GuavaConfig:
    """Stores on/off state for each Guava module, voice level, and token budget."""

    say_less: bool = True
    read_less: bool = True
    auto: bool = True
    blocks: bool = True
    waste_fixes: bool = True
    voice_level: str = "full"
    token_budget: int = 100_000
    warn_below_pct: float = 40.0

    @classmethod
    def default_path(cls) -> Path:
        return Path.home() / ".guava" / "config.json"

    @classmethod
    def load(cls, path: Path | None = None) -> "GuavaConfig":
        target = path or cls.default_path()
        if not target.exists():
            return cls()
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            return cls(
                say_less=bool(data.get("say_less", True)),
                read_less=bool(data.get("read_less", True)),
                auto=bool(data.get("auto", True)),
                blocks=bool(data.get("blocks", True)),
                waste_fixes=bool(data.get("waste_fixes", True)),
                voice_level=data.get("voice_level", "full")
                if data.get("voice_level") in VOICE_LEVELS
                else "full",
                token_budget=max(1000, int(data.get("token_budget", 100_000))),
                warn_below_pct=float(data.get("warn_below_pct", 40.0)),
            )
        except Exception:
            return cls()

    def save(self, path: Path | None = None) -> Path:
        target = path or self.default_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        return target

    def set_rock(self, rock: str, enabled: bool) -> None:
        if rock not in ROCKS:
            raise ValueError(f"Unknown module '{rock}'. Valid: {', '.join(ROCKS)}")
        setattr(self, rock, enabled)

    def format_status(self) -> str:
        lines = [f"voice_level: {self.voice_level}"]
        for rock in ROCKS:
            state = "ON" if getattr(self, rock) else "OFF"
            lines.append(f"  {rock:<12} {state}")
        return "\n".join(lines)
