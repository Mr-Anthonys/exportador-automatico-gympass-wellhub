"""Carrega config.json e as credenciais (variáveis de ambiente, .env ou Gerenciador de Credenciais)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import time
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = PROJECT_DIR / "config.json"
ENV_FILE = PROJECT_DIR / ".env"
KEYRING_SERVICE = "evo-automation"


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Paths:
    export_dir: Path
    temp_dir: Path
    log_file: Path
    debug_dir: Path
    browser_profile_dir: Path
    state_file: Path
    lock_file: Path


@dataclass(frozen=True)
class Config:
    login_url: str
    checkin_url: str
    paths: Paths
    xlsx_name: str
    csv_name: str
    csv_separator: str
    csv_encoding: str
    start_time: time
    end_time: time
    interval_minutes: int
    run_immediately_on_start: bool
    aggregators: list[str]
    headless: bool
    offscreen_window: bool
    navigation_timeout_ms: int
    action_timeout_ms: int
    download_timeout_ms: int
    restart_after_consecutive_failures: int
    selectors: dict[str, str]


def _parse_time(value: str, field: str) -> time:
    try:
        hours, minutes = value.split(":")
        return time(int(hours), int(minutes))
    except (ValueError, AttributeError) as exc:
        raise ConfigError(f"Horário inválido em schedule.{field}: {value!r} (use HH:MM)") from exc


def load_config(path: Path = CONFIG_FILE) -> Config:
    if not path.exists():
        raise ConfigError(f"Arquivo de configuração não encontrado: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"config.json inválido: {exc}") from exc

    try:
        p = raw["paths"]
        paths = Paths(**{key: Path(p[key]) for key in Paths.__dataclass_fields__})
        schedule = raw["schedule"]
        browser = raw["browser"]
        output = raw["output"]
        cfg = Config(
            login_url=raw["evo"]["login_url"],
            checkin_url=raw["evo"].get("checkin_url", "") or "",
            paths=paths,
            xlsx_name=output["xlsx_name"],
            csv_name=output["csv_name"],
            csv_separator=output.get("csv_separator", ";"),
            csv_encoding=output.get("csv_encoding", "utf-8-sig"),
            start_time=_parse_time(schedule["start_time"], "start_time"),
            end_time=_parse_time(schedule["end_time"], "end_time"),
            interval_minutes=int(schedule["interval_minutes"]),
            run_immediately_on_start=bool(schedule.get("run_immediately_on_start", True)),
            aggregators=list(raw.get("aggregators", [])),
            headless=bool(browser.get("headless", False)),
            offscreen_window=bool(browser.get("offscreen_window", True)),
            navigation_timeout_ms=int(browser["navigation_timeout_ms"]),
            action_timeout_ms=int(browser["action_timeout_ms"]),
            download_timeout_ms=int(browser["download_timeout_ms"]),
            restart_after_consecutive_failures=int(browser.get("restart_after_consecutive_failures", 3)),
            selectors=dict(raw["selectors"]),
        )
    except KeyError as exc:
        raise ConfigError(f"Campo obrigatório ausente em config.json: {exc}") from exc

    if cfg.interval_minutes <= 0:
        raise ConfigError("schedule.interval_minutes deve ser maior que zero")
    if cfg.start_time >= cfg.end_time:
        raise ConfigError("schedule.start_time deve ser anterior a schedule.end_time")
    for name in (cfg.xlsx_name, cfg.csv_name):
        if Path(name).name != name:
            raise ConfigError(f"Nome de arquivo de saída não pode conter pastas: {name!r}")
    return cfg


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_credentials() -> tuple[str, str]:
    """Ordem de prioridade: variáveis de ambiente > Gerenciador de Credenciais do Windows > arquivo .env."""
    env_file = _read_env_file(ENV_FILE)

    user = os.environ.get("EVO_USER") or env_file.get("EVO_USER") or env_file.get("inputEmail") or ""
    password = os.environ.get("EVO_PASSWORD") or ""

    if user and not password:
        try:
            import keyring  # opcional

            password = keyring.get_password(KEYRING_SERVICE, user) or ""
        except Exception:
            password = ""

    if not password:
        password = env_file.get("EVO_PASSWORD") or env_file.get("inputPassword") or ""

    if not user or not password:
        raise ConfigError(
            "Credenciais do EVO não encontradas. Defina EVO_USER/EVO_PASSWORD no .env "
            "(ou inputEmail/inputPassword), ou use 'python main.py --set-password'."
        )
    return user, password
