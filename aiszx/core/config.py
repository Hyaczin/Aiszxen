"""Layered YAML configuration.

Layers, lowest to highest precedence:

1. Shipped defaults: ``<project>/config/framework.yaml`` (complete; every key present)
2. User overrides:   ``<user config dir>/framework.yaml`` (only the keys you change)
3. Environment / CLI: data directory only (``$AISZX_DATA_DIR`` / ``--data-dir``)

Mappings merge recursively; lists and scalars replace. The merged result is
validated strictly: unknown keys are errors (catches typos), types are checked.
Module and profile settings (with per-engagement overrides) live in aiszx/orchestrator/settings.py.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

import yaml

from aiszx.core import paths
from aiszx.core.errors import ConfigError

SUPPORTED_CONFIG_VERSION = 1
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
_CATEGORY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


# --- schema primitives -------------------------------------------------------

class Choice:
    def __init__(self, *choices: Any) -> None:
        self.choices = choices


class ListOf:
    def __init__(self, item: Any) -> None:
        self.item = item


class Optional:
    """Value may be null."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner


class MapOf:
    """Mapping with arbitrary keys (matching ``key_re``) whose values share one schema."""

    def __init__(self, value: Any, key_re: str = r"^[A-Za-z0-9][A-Za-z0-9_.-]*$") -> None:
        self.value = value
        self.key_re = re.compile(key_re)


# In dict schemas, a key ending in "?" is optional (e.g. "notes?": str).


FRAMEWORK_SCHEMA: dict[str, Any] = {
    "version": int,
    "paths": {"data_dir": Optional(str)},
    "logging": {
        "level": Choice(*LOG_LEVELS),
        "console_level": Choice(*LOG_LEVELS),
        "max_bytes": int,
        "backup_count": int,
    },
    "engagements": {"default_slug": str},
    "orchestrator": {
        "max_workers": int,
        "heartbeat_seconds": int,
        "stale_after_seconds": int,
        "kill_grace_seconds": int,
        "default_profile": str,
        "min_free_mb": int,
    },
    "scope": {"resolve_hostnames": bool, "strict_hostname_resolution": bool},
    "workspace": {
        "dir_mode": str,
        "protected_dir_mode": str,
        "target_subdirs": ListOf(str),
        "run_subdirs": ListOf(str),
        "protected_subdirs": ListOf(str),
        "enumeration_categories": ListOf(str),
    },
    "offensive": {
        "enabled": bool,
        "require_authorisation_ref": bool,
        "allow_exploitation": bool,
        "allow_post_exploitation": bool,
        "allow_kerberoasting": bool,
        "allow_pass_the_hash": bool,
        "allow_dcsync": bool,
        "allow_laps_gmsa_read": bool,
        "allow_adcs_enrolment": bool,
        "allow_persistence": bool,
        "allow_destructive": bool,
        "allow_bruteforce": bool,
        "allow_sqli_dump": bool,
        "bruteforce_wordlist": Optional(str),
        "bruteforce_users": ListOf(str),
        "allowed_intent_types": ListOf(str),
        "blocked_intent_types": ListOf(str),
        "allow_custom_commands": bool,
        "allow_intrusive_auto": bool,
        "auto_accept_vhosts": bool,
        "sqli": {"technique": str, "level": int, "risk": int},
        "sandbox": {
            "enabled": bool,
            "image": str,
            "proxy": Optional(str),
            "network": str,
        },
        "approvals": {
            "assisted": Choice("all", "none"),
            "semi_auto_risks": ListOf(str),
            "auto_risks": ListOf(str),
        },
        "budget": {
            "max_intents": int,
            "max_intents_per_type": int,
            "max_duration_seconds": int,
            "max_phase_seconds": int,
            "max_concurrent_workers": int,
            "max_attempts": int,
        },
        "timeouts": MapOf(int),
        "max_output_bytes": int,
        "wordlist": Optional(str),
        "nuclei_templates": Optional(str),
        "nuclei_severities": ListOf(str),
        "exploit_modules": MapOf(str, key_re=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$"),
        "lhost": Optional(str),
        "lport": int,
        "msfrpc": {
            "host": str,
            "port": int,
            "user": str,
            "password": str,
            "timeout": int,
        },
        "llm": {
            "enabled": bool,
            "model": str,
            "base_url": str,
            "timeout": int,
            "max_proposals": int,
            "approval_enabled": bool,
            "approval_risk_ceiling": str,
            "api_key": Optional(str),
        },
    },
}


def validate(data: Any, schema: Any, path: str = "") -> None:
    """Validate ``data`` against a nested schema of dicts, types and the primitives above."""
    where = path or "<root>"
    if isinstance(schema, dict):
        if not isinstance(data, dict):
            raise ConfigError(f"{where}: expected a mapping, got {type(data).__name__}")
        names = {raw.rstrip("?"): raw for raw in schema}
        unknown = set(data) - set(names)
        if unknown:
            raise ConfigError(f"{where}: unknown key(s): {', '.join(sorted(map(str, unknown)))}")
        missing = {name for name, raw in names.items() if not raw.endswith("?")} - set(data)
        if missing:
            raise ConfigError(f"{where}: missing key(s): {', '.join(sorted(missing))}")
        for name, raw in names.items():
            if name in data:
                validate(data[name], schema[raw], f"{path}.{name}" if path else name)
        return
    if isinstance(schema, MapOf):
        if not isinstance(data, dict):
            raise ConfigError(f"{where}: expected a mapping, got {type(data).__name__}")
        for key, value in data.items():
            if not isinstance(key, str) or not schema.key_re.fullmatch(key):
                raise ConfigError(f"{where}: invalid key {key!r}")
            validate(value, schema.value, f"{path}.{key}" if path else key)
        return
    if isinstance(schema, Optional):
        if data is not None:
            validate(data, schema.inner, path)
        return
    if isinstance(schema, Choice):
        if data not in schema.choices:
            raise ConfigError(f"{where}: must be one of {', '.join(map(str, schema.choices))}; got {data!r}")
        return
    if isinstance(schema, ListOf):
        if not isinstance(data, list):
            raise ConfigError(f"{where}: expected a list, got {type(data).__name__}")
        for i, item in enumerate(data):
            validate(item, schema.item, f"{where}[{i}]")
        return
    # bool is a subclass of int; do not accept true/false where a number is expected.
    if (schema is int and isinstance(data, bool)) or not isinstance(data, schema):
        raise ConfigError(f"{where}: expected {schema.__name__}, got {type(data).__name__} ({data!r})")


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_yaml_file(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc.strerror or exc}") from None
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {path}: {exc}") from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be a mapping")
    return data


# --- typed configuration -----------------------------------------------------

@dataclass(frozen=True)
class LoggingConfig:
    level: str
    console_level: str
    max_bytes: int
    backup_count: int


@dataclass(frozen=True)
class ScopeConfig:
    resolve_hostnames: bool
    strict_hostname_resolution: bool


@dataclass(frozen=True)
class WorkspaceConfig:
    dir_mode: int
    protected_dir_mode: int
    target_subdirs: tuple[str, ...]
    run_subdirs: tuple[str, ...]
    protected_subdirs: tuple[str, ...]
    enumeration_categories: tuple[str, ...]


@dataclass(frozen=True)
class OrchestratorConfig:
    max_workers: int
    heartbeat_seconds: int
    stale_after_seconds: int
    kill_grace_seconds: int
    default_profile: str
    min_free_mb: int


@dataclass(frozen=True)
class OffensiveBudget:
    max_intents: int
    max_intents_per_type: int
    max_duration_seconds: int
    max_phase_seconds: int
    max_concurrent_workers: int
    max_attempts: int


@dataclass(frozen=True)
class OffensiveLlmConfig:
    enabled: bool
    model: str
    base_url: str
    timeout: int
    max_proposals: int
    approval_enabled: bool
    approval_risk_ceiling: str
    api_key: str | None


@dataclass(frozen=True)
class OffensiveMsfrpcConfig:
    host: str
    port: int
    user: str
    password: str
    timeout: int


@dataclass(frozen=True)
class OffensiveSandboxConfig:
    enabled: bool
    image: str
    proxy: str | None
    network: str


@dataclass(frozen=True)
class OffensiveSqliConfig:
    technique: str
    level: int
    risk: int


@dataclass(frozen=True)
class OffensiveConfig:
    enabled: bool
    require_authorisation_ref: bool
    allow_exploitation: bool
    allow_post_exploitation: bool
    allow_kerberoasting: bool
    allow_pass_the_hash: bool
    allow_dcsync: bool
    allow_laps_gmsa_read: bool
    allow_adcs_enrolment: bool
    allow_persistence: bool
    allow_destructive: bool
    allow_bruteforce: bool
    bruteforce_wordlist: str | None
    bruteforce_users: tuple[str, ...]
    allowed_intent_types: tuple[str, ...]
    blocked_intent_types: tuple[str, ...]
    allow_custom_commands: bool
    allow_intrusive_auto: bool
    sandbox: OffensiveSandboxConfig
    approval_assisted: str
    approval_semi_auto_risks: tuple[str, ...]
    approval_auto_risks: tuple[str, ...]
    budget: OffensiveBudget
    timeouts: Mapping[str, int]
    max_output_bytes: int
    wordlist: str | None
    nuclei_templates: str | None
    nuclei_severities: tuple[str, ...]
    exploit_modules: Mapping[str, str]
    lhost: str | None
    lport: int
    msfrpc: OffensiveMsfrpcConfig
    llm: OffensiveLlmConfig
    auto_accept_vhosts: bool = False
    sqli: OffensiveSqliConfig = field(default_factory=lambda: OffensiveSqliConfig("B", 1, 1))
    allow_sqli_dump: bool = False


@dataclass(frozen=True)
class FrameworkConfig:
    data_dir: Path
    user_config_dir: Path
    sources: tuple[Path, ...]
    default_engagement: str
    logging: LoggingConfig
    scope: ScopeConfig
    workspace: WorkspaceConfig
    orchestrator: OrchestratorConfig
    offensive: OffensiveConfig
    raw: Mapping[str, Any]

    @property
    def db_path(self) -> Path:
        return self.data_dir / "aiszx.db"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"


def _parse_mode(value: str, where: str) -> int:
    try:
        mode = int(value, 8)
    except ValueError:
        raise ConfigError(f"{where}: {value!r} is not an octal permission string such as \"0750\"") from None
    if not 0 <= mode <= 0o777:
        raise ConfigError(f"{where}: {value!r} is outside 0000-0777")
    return mode


def _check_relpaths(values: list[str], where: str) -> tuple[str, ...]:
    out = []
    for value in values:
        p = PurePosixPath(value)
        if not value.strip() or "\\" in value or p.is_absolute() or ".." in p.parts:
            raise ConfigError(f"{where}: {value!r} must be a relative path without '..' or backslashes")
        out.append(str(p))
    return tuple(out)


def _build(merged: dict[str, Any], *, data_dir: Path, user_config_dir: Path, sources: list[Path]) -> FrameworkConfig:
    from aiszx.targets.identity import normalise_slug  # local import: avoid a module cycle at import time

    ws = merged["workspace"]
    run_subdirs = _check_relpaths(ws["run_subdirs"], "workspace.run_subdirs")
    protected = _check_relpaths(ws["protected_subdirs"], "workspace.protected_subdirs")
    not_listed = [p for p in protected if p not in run_subdirs]
    if not_listed:
        raise ConfigError(f"workspace.protected_subdirs: {', '.join(not_listed)} must also appear in run_subdirs")
    for cat in ws["enumeration_categories"]:
        if not _CATEGORY_RE.fullmatch(cat):
            raise ConfigError(f"workspace.enumeration_categories: invalid name {cat!r}")
    try:
        default_slug = normalise_slug(merged["engagements"]["default_slug"])
    except Exception as exc:  # ValidationError → ConfigError with location
        raise ConfigError(f"engagements.default_slug: {exc}") from None

    oc = merged["orchestrator"]
    if min(oc["max_workers"], oc["heartbeat_seconds"], oc["stale_after_seconds"]) < 1 or oc["kill_grace_seconds"] < 0:
        raise ConfigError("orchestrator: max_workers, heartbeat_seconds and stale_after_seconds must be >= 1")
    if oc["min_free_mb"] < 0:
        raise ConfigError("orchestrator.min_free_mb must be >= 0 (0 disables the check)")
    if oc["stale_after_seconds"] <= oc["heartbeat_seconds"]:
        raise ConfigError("orchestrator.stale_after_seconds must be greater than heartbeat_seconds")

    lg = merged["logging"]
    if lg["max_bytes"] < 0 or lg["backup_count"] < 0:
        raise ConfigError("logging.max_bytes and logging.backup_count must be >= 0")

    off = merged["offensive"]
    budget = off["budget"]
    for name in ("max_intents", "max_intents_per_type", "max_duration_seconds", "max_phase_seconds",
                 "max_concurrent_workers", "max_attempts"):
        if budget[name] < 1:
            raise ConfigError(f"offensive.budget.{name} must be >= 1")
    if off["max_output_bytes"] < 1024:
        raise ConfigError("offensive.max_output_bytes must be >= 1024")
    if off["llm"]["timeout"] < 1:
        raise ConfigError("offensive.llm.timeout must be >= 1")
    if off["llm"]["max_proposals"] < 0:
        raise ConfigError("offensive.llm.max_proposals must be >= 0")
    if off["llm"]["enabled"] and not off["llm"]["model"]:
        raise ConfigError("offensive.llm.model must be set when offensive.llm.enabled is true")
    if any(v < 1 for v in off["timeouts"].values()):
        raise ConfigError("offensive.timeouts values must be >= 1 second")
    if not (1 <= off["lport"] <= 65535):
        raise ConfigError("offensive.lport must be 1-65535")
    if not (1 <= off["msfrpc"]["port"] <= 65535):
        raise ConfigError("offensive.msfrpc.port must be 1-65535")
    if off["msfrpc"]["timeout"] < 1:
        raise ConfigError("offensive.msfrpc.timeout must be >= 1")
    risks = {"passive", "active_safe", "active_noisy", "intrusive", "destructive"}
    for name in ("semi_auto_risks", "auto_risks"):
        unknown = set(off["approvals"][name]) - risks
        if unknown:
            raise ConfigError(f"offensive.approvals.{name}: unknown risk(s): {', '.join(sorted(unknown))}")
    if off["llm"]["approval_risk_ceiling"] not in ("passive", "active_safe", "active_noisy"):
        raise ConfigError("offensive.llm.approval_risk_ceiling must be passive, active_safe or active_noisy")
    if off["sandbox"]["network"] not in ("none", "bridge", "host"):
        raise ConfigError("offensive.sandbox.network must be none, bridge or host")
    if not 1 <= off["sqli"]["level"] <= 5:
        raise ConfigError("offensive.sqli.level must be 1-5")
    if not 1 <= off["sqli"]["risk"] <= 3:
        raise ConfigError("offensive.sqli.risk must be 1-3")
    sqli_technique = off["sqli"]["technique"].upper()
    if not sqli_technique or not re.fullmatch(r"[BEUSTQ]+", sqli_technique):
        raise ConfigError("offensive.sqli.technique must be a combination of B, E, U, S, T, Q")
    if off["allowed_intent_types"] and set(off["blocked_intent_types"]) - set(off["allowed_intent_types"]):
        raise ConfigError("offensive.blocked_intent_types must also appear in allowed_intent_types")
    if off["allow_bruteforce"] and not off["bruteforce_wordlist"]:
        raise ConfigError("offensive.bruteforce_wordlist must be set when offensive.allow_bruteforce is true")

    return FrameworkConfig(
        data_dir=data_dir,
        user_config_dir=user_config_dir,
        sources=tuple(sources),
        default_engagement=default_slug,
        logging=LoggingConfig(lg["level"], lg["console_level"], lg["max_bytes"], lg["backup_count"]),
        scope=ScopeConfig(**merged["scope"]),
        workspace=WorkspaceConfig(
            dir_mode=_parse_mode(ws["dir_mode"], "workspace.dir_mode"),
            protected_dir_mode=_parse_mode(ws["protected_dir_mode"], "workspace.protected_dir_mode"),
            target_subdirs=_check_relpaths(ws["target_subdirs"], "workspace.target_subdirs"),
            run_subdirs=run_subdirs,
            protected_subdirs=protected,
            enumeration_categories=tuple(ws["enumeration_categories"]),
        ),
        orchestrator=OrchestratorConfig(**oc),
        offensive=OffensiveConfig(
            enabled=off["enabled"],
            require_authorisation_ref=off["require_authorisation_ref"],
            allow_exploitation=off["allow_exploitation"],
            allow_post_exploitation=off["allow_post_exploitation"],
            allow_kerberoasting=off["allow_kerberoasting"],
            allow_pass_the_hash=off["allow_pass_the_hash"],
            allow_dcsync=off["allow_dcsync"],
            allow_laps_gmsa_read=off["allow_laps_gmsa_read"],
            allow_adcs_enrolment=off["allow_adcs_enrolment"],
            allow_persistence=off["allow_persistence"],
            allow_destructive=off["allow_destructive"],
            allow_bruteforce=off["allow_bruteforce"],
            bruteforce_wordlist=off["bruteforce_wordlist"],
            bruteforce_users=tuple(off["bruteforce_users"]),
            allowed_intent_types=tuple(off["allowed_intent_types"]),
            blocked_intent_types=tuple(off["blocked_intent_types"]),
            allow_custom_commands=off["allow_custom_commands"],
            allow_intrusive_auto=off["allow_intrusive_auto"],
            sandbox=OffensiveSandboxConfig(**off["sandbox"]),
            approval_assisted=off["approvals"]["assisted"],
            approval_semi_auto_risks=tuple(off["approvals"]["semi_auto_risks"]),
            approval_auto_risks=tuple(off["approvals"]["auto_risks"]),
            budget=OffensiveBudget(**budget),
            timeouts=dict(off["timeouts"]),
            max_output_bytes=off["max_output_bytes"],
            wordlist=off["wordlist"],
            nuclei_templates=off["nuclei_templates"],
            nuclei_severities=tuple(off["nuclei_severities"]),
            exploit_modules=dict(off["exploit_modules"]),
            lhost=off["lhost"],
            lport=off["lport"],
            msfrpc=OffensiveMsfrpcConfig(**off["msfrpc"]),
            llm=OffensiveLlmConfig(**off["llm"]),
            auto_accept_vhosts=off["auto_accept_vhosts"],
            sqli=OffensiveSqliConfig(sqli_technique, off["sqli"]["level"], off["sqli"]["risk"]),
            allow_sqli_dump=off["allow_sqli_dump"],
        ),
        raw=merged,
    )


def load_config(
    *,
    shipped_dir: Path | None = None,
    user_config_dir: str | Path | None = None,
    data_dir: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> FrameworkConfig:
    env = os.environ if env is None else env
    shipped_dir = shipped_dir or paths.SHIPPED_CONFIG_DIR
    shipped_file = shipped_dir / "framework.yaml"
    if not shipped_file.is_file():
        raise ConfigError(f"shipped configuration not found: {shipped_file}")

    merged = load_yaml_file(shipped_file)
    sources = [shipped_file]

    ucd = paths.resolve_user_config_dir(user_config_dir, env)
    user_file = ucd / "framework.yaml"
    if user_file.is_file():
        merged = deep_merge(merged, load_yaml_file(user_file))
        sources.append(user_file)

    validate(merged, FRAMEWORK_SCHEMA)
    if merged["version"] != SUPPORTED_CONFIG_VERSION:
        raise ConfigError(f"configuration version {merged['version']} is not supported (expected {SUPPORTED_CONFIG_VERSION})")

    configured = merged["paths"]["data_dir"]
    if configured is not None and not Path(configured).expanduser().is_absolute():
        raise ConfigError(f"paths.data_dir must be absolute or start with '~' (got {configured!r})")

    resolved_data = paths.resolve_data_dir(data_dir, env, configured)
    return _build(merged, data_dir=resolved_data, user_config_dir=ucd, sources=sources)
