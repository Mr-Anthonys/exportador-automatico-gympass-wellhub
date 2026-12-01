"""Interação com a interface do EVO: login e navegação até Gerencial → Agregadores → Check-in.

Os seletores ficam em config.json ("selectors"). Somente leitura/exportação: nada aqui
aprova check-ins ou libera catracas.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from playwright.sync_api import Locator, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from .config import Config, load_credentials
from .logger import get_logger


class AuthError(Exception):
    pass


class NavigationError(Exception):
    pass


def first_visible(page: Page, selector: str, timeout_ms: int) -> Locator:
    """Espera e retorna o primeiro elemento visível que casa com o seletor."""
    locator = page.locator(selector).locator("visible=true").first
    locator.wait_for(state="visible", timeout=timeout_ms)
    return locator


def _settle(page: Page, timeout_ms: int = 15000) -> None:
    """Espera a SPA terminar de carregar; não falha se a rede nunca ficar ociosa."""
    try:
        page.wait_for_load_state("networkidle", timeout=timeout_ms)
    except PlaywrightTimeoutError:
        pass


def is_login_page(page: Page, cfg: Config) -> bool:
    try:
        return page.locator(cfg.selectors["login_user"]).first.is_visible()
    except Exception:
        return False


def login(page: Page, cfg: Config) -> None:
    log = get_logger()
    user, password = load_credentials()
    sel = cfg.selectors
    log.info("Sessão não autenticada; realizando login no EVO.")
    try:
        page.locator(sel["login_user"]).first.fill(user)
        page.locator(sel["login_password"]).first.fill(password)
        first_visible(page, sel["login_button"], cfg.action_timeout_ms).click()
        page.locator(sel["login_user"]).first.wait_for(state="hidden", timeout=cfg.navigation_timeout_ms)
    except PlaywrightTimeoutError as exc:
        raise AuthError(
            "Falha de autenticação: o formulário de login continuou visível "
            "(credenciais inválidas, captcha ou mudança na tela de login)."
        ) from exc
    _settle(page)
    log.info("Login realizado com sucesso.")


def ensure_logged_in(page: Page, cfg: Config) -> None:
    _settle(page, 8000)
    if is_login_page(page, cfg):
        login(page, cfg)


def _export_icon_visible(page: Page, cfg: Config, timeout_ms: int) -> bool:
    try:
        first_visible(page, cfg.selectors["export_icon"], timeout_ms)
        return True
    except PlaywrightTimeoutError:
        return False


def _navigate_by_menu(page: Page, cfg: Config) -> None:
    log = get_logger()
    sel = cfg.selectors
    steps = (("Gerencial", "menu_gerencial"), ("Agregadores", "menu_agregadores"), ("Check-in", "menu_checkin"))
    for label, key in steps:
        try:
            first_visible(page, sel[key], cfg.action_timeout_ms).click()
        except PlaywrightTimeoutError as exc:
            raise NavigationError(f"Item de menu '{label}' não encontrado (seletor: {sel[key]})") from exc
        log.debug("Menu: clicou em %s", label)
        page.wait_for_timeout(700)  # animação de abertura do menu lateral
    _settle(page)


def open_checkin_page(page: Page, cfg: Config, state: dict) -> None:
    """Deixa a aba na tela de Check-in, recarregada (data padrão = hoje). Atualiza state['checkin_url']."""
    log = get_logger()
    known_url = cfg.checkin_url or state.get("checkin_url", "")

    if known_url:
        if page.url == known_url:
            page.reload()
        else:
            page.goto(known_url)
        ensure_logged_in(page, cfg)
        if page.url != known_url and not _export_icon_visible(page, cfg, 3000):
            page.goto(known_url)  # após login o EVO pode ir para a tela inicial
            _settle(page)
        if _export_icon_visible(page, cfg, cfg.action_timeout_ms):
            return
        log.warning("Tela de Check-in não carregou pela URL salva (%s); usando o menu.", known_url)

    if not page.url.startswith(cfg.login_url.split("#")[0]):
        page.goto(cfg.login_url)
    ensure_logged_in(page, cfg)
    _navigate_by_menu(page, cfg)

    if not _export_icon_visible(page, cfg, cfg.action_timeout_ms):
        raise NavigationError(
            "Tela de Check-in aberta, mas o ícone de exportação não foi encontrado "
            f"(seletor: {cfg.selectors['export_icon']}). Rode 'python main.py --diagnose'."
        )
    state["checkin_url"] = page.url
    log.info("Tela de Check-in localizada: %s", page.url)


def check_aggregators_on_screen(page: Page, cfg: Config) -> None:
    """Apenas registra no log se os agregadores esperados aparecem na tela (já vêm marcados por padrão)."""
    log = get_logger()
    try:
        body_text = page.locator("body").inner_text(timeout=5000)
    except Exception:
        return
    missing = [name for name in cfg.aggregators if name.lower() not in body_text.lower()]
    if missing:
        log.warning("Agregador(es) não encontrado(s) no texto da tela: %s", ", ".join(missing))


def save_debug_snapshot(page: Page, cfg: Config, reason: str) -> Path | None:
    """Salva print + HTML da aba para diagnóstico. Nunca lança exceção."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = cfg.paths.debug_dir / f"{stamp}_{reason}"
    try:
        page.screenshot(path=str(base.with_suffix(".png")), full_page=True)
        base.with_suffix(".html").write_text(page.content(), encoding="utf-8")
        return base.with_suffix(".png")
    except Exception:
        return None
