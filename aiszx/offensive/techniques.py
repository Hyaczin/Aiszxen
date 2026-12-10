"""Declarative attack-technique registry (payloads + detection markers).

Payloads and detection markers live in ``config/techniques.yaml`` rather than inside each adapter, so
the "hardcoded" web-attack knowledge is modular, reusable across targets, and readable by the LLM
navigator. Adapters call :func:`get_techniques` and read the technique they need; growing a
capability is a YAML edit (shipped or user-override), not a Python change.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from aiszx.core import paths
from aiszx.core.config import deep_merge, load_yaml_file
from aiszx.core.errors import ConfigError

SUPPORTED_TECHNIQUES_VERSION = 1
#: Success predicate kinds understood by ``detect``.
_DETECT_KINDS = ("md5_hash",)


@dataclass(frozen=True)
class Technique:
    name: str
    intent: str
    description: str
    payloads: tuple[str, ...] = ()
    error_markers: tuple[str, ...] = ()
    markers: tuple[str, ...] = ()
    detect: str | None = None

    def to_dict(self) -> dict:
        out: dict = {"name": self.name, "intent": self.intent, "description": self.description}
        if self.payloads:
            out["payloads"] = list(self.payloads)
        if self.error_markers:
            out["error_markers"] = list(self.error_markers)
        if self.markers:
            out["markers"] = list(self.markers)
        if self.detect:
            out["detect"] = self.detect
        return out


@dataclass(frozen=True)
class TechniqueRegistry:
    techniques: dict[str, Technique]

    def get(self, name: str) -> Technique | None:
        return self.techniques.get(name)

    def for_intent(self, intent_type: str) -> list[Technique]:
        return [t for t in self.techniques.values() if t.intent == intent_type]

    def dump(self) -> list[dict]:
        return [t.to_dict() for t in sorted(self.techniques.values(), key=lambda t: (t.intent, t.name))]


def load_techniques(*, shipped_dir: Path | None = None, user_config_dir: Path | None = None) -> TechniqueRegistry:
    """Load ``techniques.yaml`` (shipped) merged with an optional user override file."""
    shipped_file = (shipped_dir or paths.SHIPPED_CONFIG_DIR) / "techniques.yaml"
    if not shipped_file.is_file():
        raise ConfigError(f"shipped technique registry not found: {shipped_file}")
    merged = load_yaml_file(shipped_file)
    if user_config_dir is not None:
        user_file = user_config_dir / "techniques.yaml"
        if user_file.is_file():
            merged = deep_merge(merged, load_yaml_file(user_file))

    if merged.get("version") != SUPPORTED_TECHNIQUES_VERSION:
        raise ConfigError(f"technique registry version {merged.get('version')!r} is not supported")

    techniques: dict[str, Technique] = {}
    for name, raw in sorted((merged.get("techniques") or {}).items()):
        if not isinstance(raw, dict) or not raw.get("intent"):
            raise ConfigError(f"techniques.{name}: needs an 'intent'")
        detect = raw.get("detect")
        if detect is not None and detect not in _DETECT_KINDS:
            raise ConfigError(f"techniques.{name}: unknown detect {detect!r} (expected one of {_DETECT_KINDS})")
        techniques[name] = Technique(
            name=name,
            intent=raw["intent"],
            description=raw.get("description") or "",
            payloads=tuple(raw.get("payloads") or ()),
            error_markers=tuple(raw.get("error_markers") or ()),
            markers=tuple(raw.get("markers") or ()),
            detect=detect,
        )
    return TechniqueRegistry(techniques)


@lru_cache(maxsize=1)
def get_techniques() -> TechniqueRegistry:
    """Return the cached shipped technique registry (see :func:`load_techniques`)."""
    return load_techniques()
