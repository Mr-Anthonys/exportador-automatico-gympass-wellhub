"""Uma execução completa: limpeza diária → tela de Check-in → Exportar → confirmar → salvar."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from .browser import BrowserSession
from .config import Config, ConfigError
from .evo import AuthError, NavigationError, check_aggregators_on_screen, open_checkin_page, save_debug_snapshot, first_visible
from .file_manager import (
    ExportFileError,
    clear_temp_dir,
    load_state,
    process_download,
    prune_debug_dir,
    run_daily_cleanup_if_new_day,
    save_state,
)
from .logger import get_logger

CONFIRM_WAIT_MS = 10000


class DownloadError(Exception):
    pass


@dataclass
class RunResult:
    success: bool
    message: str
    data_rows: int | None = None
    xlsx_path: Path | None = None


def _download_export(session: BrowserSession, cfg: Config) -> Path:
    log = get_logger()
    page = session.page()
    sel = cfg.selectors

    try:
        with page.expect_download(timeout=cfg.download_timeout_ms) as download_info:
            first_visible(page, sel["export_icon"], cfg.action_timeout_ms).click()
            try:
                first_visible(page, sel["export_confirm_button"], CONFIRM_WAIT_MS).click()
                log.debug("Confirmação de exportação clicada.")
            except PlaywrightTimeoutError:
                log.debug("Nenhuma janela de confirmação apareceu; aguardando download direto.")
        download = download_info.value
    except PlaywrightTimeoutError as exc:
        raise DownloadError(f"O download não começou em {cfg.download_timeout_ms // 1000}s.") from exc

    failure = download.failure()
    if failure:
        raise DownloadError(f"Download falhou: {failure}")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = cfg.paths.temp_dir / f"{stamp}_{download.suggested_filename or 'export.xlsx'}"
    download.save_as(str(target))
    log.info("Arquivo baixado: %s (%s)", target.name, download.suggested_filename)
    return target


def run_export(session: BrowserSession, cfg: Config) -> RunResult:
    log = get_logger()
    started = time.monotonic()
    log.info("=== Início da exportação ===")

    try:
        run_daily_cleanup_if_new_day(cfg)
        clear_temp_dir(cfg)

        state = load_state(cfg)
        page = session.page()
        open_checkin_page(page, cfg, state)
        save_state(cfg, state)
        check_aggregators_on_screen(page, cfg)

        downloaded = _download_export(session, cfg)
        processed = process_download(downloaded, cfg)
        clear_temp_dir(cfg)

        state = load_state(cfg)
        state["last_success"] = datetime.now().isoformat(timespec="seconds")
        state["last_rows"] = processed.data_rows
        save_state(cfg, state)

        elapsed = time.monotonic() - started
        log.info(
            "=== Exportação concluída em %.1fs: %d registro(s) -> %s | %s ===",
            elapsed, processed.data_rows, processed.xlsx_path, processed.csv_path,
        )
        return RunResult(True, "ok", processed.data_rows, processed.xlsx_path)

    except AuthError as exc:
        return _failure(session, cfg, "auth", f"Falha de autenticação: {exc}")
    except NavigationError as exc:
        return _failure(session, cfg, "navigation", f"Erro de navegação: {exc}")
    except DownloadError as exc:
        return _failure(session, cfg, "download", f"Falha no download: {exc}")
    except ExportFileError as exc:
        return _failure(session, cfg, "file", f"Falha ao processar o arquivo: {exc}", snapshot=False)
    except ConfigError as exc:
        return _failure(session, cfg, "config", f"Erro de configuração: {exc}", snapshot=False)
    except PlaywrightTimeoutError as exc:
        return _failure(session, cfg, "timeout", f"Tempo esgotado aguardando o EVO: {exc}")
    except PlaywrightError as exc:
        text = str(exc)
        kind = "connection" if "net::" in text or "ERR_" in text else "browser"
        label = "Falha de conexão com o EVO" if kind == "connection" else "Erro do navegador"
        return _failure(session, cfg, kind, f"{label}: {text.splitlines()[0]}")
    except Exception as exc:  # nunca derrubar o processo por uma falha isolada
        log.exception("Erro inesperado na exportação")
        return _failure(session, cfg, "unexpected", f"Erro inesperado: {exc}")


def _failure(session: BrowserSession, cfg: Config, reason: str, message: str, snapshot: bool = True) -> RunResult:
    log = get_logger()
    log.error("=== Exportação falhou (%s): %s ===", reason, message)
    if snapshot and session.is_alive():
        shot = save_debug_snapshot(session.page(), cfg, reason)
        if shot:
            log.error("Print da tela salvo em %s", shot)
        prune_debug_dir(cfg)
    try:
        clear_temp_dir(cfg)
    except OSError:
        pass
    return RunResult(False, message)
