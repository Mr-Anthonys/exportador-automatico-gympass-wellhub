"""Robô exportador de check-ins (Wellhub / TotalPass) do EVO.

Modos:
  python main.py                 serviço do expediente (usado pelo Agendador de Tarefas)
  python main.py --once          uma exportação agora e sai (ignora o horário)
  python main.py --once --headed idem, com o navegador visível
  python main.py --diagnose      abre o navegador visível, navega até Check-in e salva diagnóstico
  python main.py --cleanup       executa a limpeza diária agora (teste)
  python main.py --set-password  guarda a senha no Gerenciador de Credenciais do Windows
"""

from __future__ import annotations

import argparse
import sys

from src.config import KEYRING_SERVICE, Config, ConfigError, load_config
from src.file_manager import (
    FileSafetyError,
    SingleInstanceLock,
    daily_cleanup,
    ensure_directories,
    load_state,
    save_state,
    validate_directories,
)
from src.logger import setup_logging


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Exportador de check-ins do EVO")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="executa uma exportação agora e sai")
    mode.add_argument("--diagnose", action="store_true", help="navegador visível + diagnóstico da tela de Check-in")
    mode.add_argument("--cleanup", action="store_true", help="executa a limpeza diária agora")
    mode.add_argument("--set-password", action="store_true", help="salva a senha no Gerenciador de Credenciais")
    parser.add_argument("--headed", action="store_true", help="mostra o navegador (ignora headless do config)")
    parser.add_argument("--verbose", action="store_true", help="log detalhado (DEBUG)")
    return parser.parse_args()


def run_service(cfg: Config, headed: bool) -> int:
    from src.browser import BrowserSession
    from src.exporter import run_export
    from src.scheduler import run_daily_loop
    from src.logger import get_logger

    log = get_logger()
    session = BrowserSession(cfg, visible=headed)
    consecutive_failures = 0

    def job() -> None:
        nonlocal consecutive_failures
        result = run_export(session, cfg)
        if result.success:
            consecutive_failures = 0
            return
        consecutive_failures += 1
        if consecutive_failures >= cfg.restart_after_consecutive_failures:
            log.warning("%d falhas seguidas; o navegador será reiniciado.", consecutive_failures)
            try:
                session.restart()
            except Exception as exc:
                log.error("Não foi possível reiniciar o navegador: %s (nova tentativa no próximo horário)", exc)
                session.stop()
            consecutive_failures = 0

    try:
        run_daily_loop(cfg, job)
    finally:
        session.shutdown()
        log.info("Navegador fechado. Serviço finalizado.")
    return 0


def run_once(cfg: Config, headed: bool) -> int:
    from src.browser import BrowserSession
    from src.exporter import run_export

    session = BrowserSession(cfg, visible=headed)
    try:
        result = run_export(session, cfg)
    finally:
        session.shutdown()
    return 0 if result.success else 1


def run_diagnose(cfg: Config) -> int:
    from datetime import datetime

    from src.browser import BrowserSession
    from src.evo import open_checkin_page, save_debug_snapshot
    from src.logger import get_logger

    log = get_logger()
    session = BrowserSession(cfg, visible=True)
    try:
        page = session.page()
        state = load_state(cfg)
        state.pop("checkin_url", None)  # força o caminho pelo menu
        try:
            open_checkin_page(page, cfg, state)
            save_state(cfg, state)
            log.info("OK: tela de Check-in e ícone de exportação encontrados.")
        except Exception as exc:
            log.error("Diagnóstico parou: %s", exc)

        report = cfg.paths.debug_dir / f"{datetime.now():%Y%m%d_%H%M%S}_diagnose.txt"
        lines = [f"URL atual: {page.url}", "", "mat-icon visíveis (texto | classes):"]
        for icon in page.locator("mat-icon").all():
            if icon.is_visible():
                lines.append(f"  {icon.inner_text().strip()!r} | {icon.get_attribute('class')}")
        lines += ["", "Botões visíveis (texto | classes):"]
        for button in page.locator("button").all():
            if button.is_visible():
                lines.append(f"  {button.inner_text().strip()!r} | {button.get_attribute('class')}")
        report.write_text("\n".join(lines), encoding="utf-8")
        shot = save_debug_snapshot(page, cfg, "diagnose")
        log.info("Relatório: %s | Print: %s", report, shot)

        if sys.stdin is not None and sys.stdin.isatty():
            input("Navegador aberto para inspeção (F12 = DevTools). Pressione Enter para fechar...")
    finally:
        session.shutdown()
    return 0


def set_password() -> int:
    import getpass

    try:
        import keyring
    except ImportError:
        print("Pacote 'keyring' não instalado: pip install keyring")
        return 1
    user = input("Usuário (e-mail) do EVO: ").strip()
    password = getpass.getpass("Senha do EVO (não aparece ao digitar): ")
    keyring.set_password(KEYRING_SERVICE, user, password)
    print(f"Senha salva no Gerenciador de Credenciais (serviço '{KEYRING_SERVICE}').")
    print("Defina EVO_USER no .env (ou inputEmail) e remova a senha do .env.")
    return 0


def main() -> int:
    args = parse_args()
    if args.set_password:
        return set_password()

    try:
        cfg = load_config()
        validate_directories(cfg)
        ensure_directories(cfg)
    except (ConfigError, FileSafetyError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2

    log = setup_logging(cfg.paths.log_file, verbose=args.verbose)

    if args.cleanup:
        removed = daily_cleanup(cfg)
        log.info("Limpeza manual: %d arquivo(s) removido(s): %s", len(removed), ", ".join(removed) or "-")
        return 0

    lock = SingleInstanceLock(cfg.paths.lock_file)
    if not lock.acquire():
        log.warning("Outra instância da automação já está em execução; esta execução foi ignorada.")
        return 0

    try:
        if args.diagnose:
            return run_diagnose(cfg)
        if args.once:
            return run_once(cfg, args.headed)
        log.info("Serviço iniciado (expediente %s-%s, a cada %d min).",
                 cfg.start_time.strftime("%H:%M"), cfg.end_time.strftime("%H:%M"), cfg.interval_minutes)
        return run_service(cfg, args.headed)
    except KeyboardInterrupt:
        log.info("Interrompido pelo usuário.")
        return 130
    except Exception:
        log.exception("Falha fatal no serviço")
        return 1
    finally:
        lock.release()


if __name__ == "__main__":
    sys.exit(main())
