"""Arquivos da automação: validação do download, publicação segura, limpeza diária, estado e lock.

Regra de segurança: só são excluídos arquivos que estejam DIRETAMENTE dentro das pastas
configuradas e que pertençam à automação (nomes conhecidos ou pasta temporária exclusiva).
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import time
import zipfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .config import Config
from .logger import get_logger

STAGING_SUFFIX = ".part"
MAX_DEBUG_FILES = 40
PUBLISH_RETRIES = 3
PUBLISH_RETRY_DELAY_S = 3


class FileSafetyError(Exception):
    pass


class ExportFileError(Exception):
    pass


# --------------------------------------------------------------------------- segurança


def _is_dangerous_dir(path: Path) -> bool:
    resolved = path.resolve()
    if resolved == Path(resolved.anchor):  # raiz do disco, ex.: C:\
        return True
    home = Path.home().resolve()
    return resolved in {home, home / "Desktop", home / "Documents", home / "Downloads"}


def validate_directories(cfg: Config) -> None:
    """Falha cedo se a configuração de pastas puder causar exclusões indevidas."""
    export_dir = cfg.paths.export_dir.resolve()
    temp_dir = cfg.paths.temp_dir.resolve()
    for label, folder in (("export_dir", export_dir), ("temp_dir", temp_dir)):
        if _is_dangerous_dir(folder):
            raise FileSafetyError(f"paths.{label} aponta para uma pasta não permitida: {folder}")
    if temp_dir == export_dir or temp_dir in export_dir.parents:
        raise FileSafetyError("paths.temp_dir não pode ser igual ou conter paths.export_dir")


def _safe_delete(file_path: Path, allowed_dir: Path) -> bool:
    file_path = file_path.resolve()
    allowed_dir = allowed_dir.resolve()
    if file_path.parent != allowed_dir:
        raise FileSafetyError(f"Exclusão recusada (fora da pasta autorizada): {file_path}")
    if not file_path.is_file():
        return False
    file_path.unlink()
    return True


def ensure_directories(cfg: Config) -> None:
    for folder in (
        cfg.paths.export_dir,
        cfg.paths.temp_dir,
        cfg.paths.debug_dir,
        cfg.paths.browser_profile_dir,
        cfg.paths.log_file.parent,
        cfg.paths.state_file.parent,
    ):
        folder.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------- estado


def load_state(cfg: Config) -> dict:
    try:
        return json.loads(cfg.paths.state_file.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(cfg: Config, state: dict) -> None:
    tmp = cfg.paths.state_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, cfg.paths.state_file)


# --------------------------------------------------------------------------- limpeza


def clear_temp_dir(cfg: Config) -> int:
    removed = 0
    for item in cfg.paths.temp_dir.iterdir():
        if item.is_file() and _safe_delete(item, cfg.paths.temp_dir):
            removed += 1
    return removed


def daily_cleanup(cfg: Config) -> list[str]:
    """Remove as exportações do dia anterior e os temporários. Retorna os arquivos removidos."""
    log = get_logger()
    removed: list[str] = []
    export_dir = cfg.paths.export_dir

    managed = [export_dir / cfg.xlsx_name, export_dir / cfg.csv_name]
    managed += [export_dir / (name + STAGING_SUFFIX) for name in (cfg.xlsx_name, cfg.csv_name)]
    for file_path in managed:
        try:
            if _safe_delete(file_path, export_dir):
                removed.append(str(file_path))
        except PermissionError:
            log.warning("Não foi possível excluir %s (arquivo aberto em outro programa?)", file_path)

    for item in list(cfg.paths.temp_dir.iterdir()):
        try:
            if item.is_file() and _safe_delete(item, cfg.paths.temp_dir):
                removed.append(str(item))
        except PermissionError:
            log.warning("Não foi possível excluir o temporário %s", item)
    return removed


def run_daily_cleanup_if_new_day(cfg: Config, today: date | None = None) -> bool:
    log = get_logger()
    today = today or date.today()
    state = load_state(cfg)
    last = state.get("last_run_date")
    if last == today.isoformat():
        return False

    removed = daily_cleanup(cfg)
    state["last_run_date"] = today.isoformat()
    save_state(cfg, state)
    log.info(
        "Limpeza diária realizada (última execução: %s, hoje: %s). %d arquivo(s) removido(s): %s",
        last or "nenhuma", today.isoformat(), len(removed), ", ".join(removed) or "-",
    )
    return True


def prune_debug_dir(cfg: Config) -> None:
    files = sorted(
        (f for f in cfg.paths.debug_dir.iterdir() if f.is_file()),
        key=lambda f: f.stat().st_mtime,
        reverse=True,
    )
    for old in files[MAX_DEBUG_FILES:]:
        try:
            _safe_delete(old, cfg.paths.debug_dir)
        except OSError:
            pass


# --------------------------------------------------------------------------- exportação


@dataclass
class ProcessedExport:
    xlsx_path: Path
    csv_path: Path
    data_rows: int


def _convert_and_count(xlsx_file: Path, csv_file: Path, cfg: Config) -> int:
    """Valida o .xlsx, gera o .csv da primeira planilha e retorna o nº de linhas de dados."""
    if not xlsx_file.exists() or xlsx_file.stat().st_size == 0:
        raise ExportFileError(f"Arquivo baixado vazio ou inexistente: {xlsx_file}")
    if not zipfile.is_zipfile(xlsx_file):
        raise ExportFileError(f"Arquivo baixado não é um .xlsx válido: {xlsx_file}")

    from openpyxl import load_workbook

    try:
        workbook = load_workbook(xlsx_file, read_only=True, data_only=True)
    except Exception as exc:
        raise ExportFileError(f"Não foi possível abrir o .xlsx exportado: {exc}") from exc

    non_empty_rows = 0
    try:
        sheet = workbook.worksheets[0]
        with csv_file.open("w", newline="", encoding=cfg.csv_encoding) as handle:
            writer = csv.writer(handle, delimiter=cfg.csv_separator)
            for row in sheet.iter_rows(values_only=True):
                if row is None or all(cell is None or str(cell).strip() == "" for cell in row):
                    continue
                writer.writerow(["" if cell is None else cell for cell in row])
                non_empty_rows += 1
    finally:
        workbook.close()

    return max(non_empty_rows - 1, 0)  # descontar o cabeçalho


def _publish(source: Path, target: Path) -> None:
    """Copia para um .part na pasta final e troca atomicamente. Tenta de novo se o destino estiver aberto."""
    staging = target.with_name(target.name + STAGING_SUFFIX)
    shutil.copy2(source, staging)
    for attempt in range(1, PUBLISH_RETRIES + 1):
        try:
            os.replace(staging, target)
            return
        except PermissionError:
            if attempt == PUBLISH_RETRIES:
                try:
                    _safe_delete(staging, target.parent)
                except OSError:
                    pass
                raise ExportFileError(
                    f"{target} está em uso (provavelmente aberto no Excel). "
                    "O arquivo será atualizado na próxima execução."
                )
            time.sleep(PUBLISH_RETRY_DELAY_S)


def process_download(downloaded_file: Path, cfg: Config) -> ProcessedExport:
    csv_temp = cfg.paths.temp_dir / (downloaded_file.stem + ".csv")
    data_rows = _convert_and_count(downloaded_file, csv_temp, cfg)

    xlsx_target = cfg.paths.export_dir / cfg.xlsx_name
    csv_target = cfg.paths.export_dir / cfg.csv_name
    _publish(downloaded_file, xlsx_target)
    _publish(csv_temp, csv_target)
    return ProcessedExport(xlsx_target, csv_target, data_rows)


# --------------------------------------------------------------------------- lock


class SingleInstanceLock:
    """Lock de processo único (msvcrt no Windows). Liberado automaticamente se o processo morrer."""

    def __init__(self, lock_file: Path):
        self.lock_file = lock_file
        self._handle = None

    def acquire(self) -> bool:
        self.lock_file.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.lock_file, "a+")
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        handle.seek(0)
        handle.truncate()
        handle.write(f"{os.getpid()}\n")
        handle.flush()
        self._handle = handle
        return True

    def release(self) -> None:
        if self._handle is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self._handle.seek(0)
                msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        self._handle.close()
        self._handle = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()
