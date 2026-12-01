"""Ciclo de vida de UM navegador Chromium persistente com UMA única aba, reutilizada o dia todo."""

from __future__ import annotations

from playwright.sync_api import BrowserContext, Page, Playwright, sync_playwright

from .config import Config
from .logger import get_logger


class BrowserSession:
    def __init__(self, cfg: Config, visible: bool = False):
        """visible=True (--headed/--diagnose): janela normal na tela, ignorando headless/offscreen do config."""
        self.cfg = cfg
        self.headless = False if visible else cfg.headless
        # Janela fora da área visível: o Chromium roda "com janela" (o EVO/Cloudflare bloqueia o
        # modo headless), mas a recepção não a vê.
        self.offscreen = not visible and not self.headless and cfg.offscreen_window
        self._playwright: Playwright | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None

    # ------------------------------------------------------------------ ciclo de vida

    def start(self) -> None:
        log = get_logger()
        if self._playwright is None:
            self._playwright = sync_playwright().start()

        log.info(
            "Abrindo Chromium (headless=%s, fora_da_tela=%s, perfil=%s)",
            self.headless, self.offscreen, self.cfg.paths.browser_profile_dir,
        )
        args = ["--window-position=-32000,-32000", "--window-size=1600,900"] if self.offscreen else []
        self._context = self._playwright.chromium.launch_persistent_context(
            user_data_dir=str(self.cfg.paths.browser_profile_dir),
            headless=self.headless,
            args=args,
            accept_downloads=True,
            downloads_path=str(self.cfg.paths.temp_dir),
            viewport={"width": 1600, "height": 900},
            locale="pt-BR",
            timezone_id="America/Sao_Paulo",
        )
        self._context.set_default_timeout(self.cfg.action_timeout_ms)
        self._context.set_default_navigation_timeout(self.cfg.navigation_timeout_ms)

        # O perfil persistente abre com uma aba; reaproveitamos ela e fechamos qualquer outra.
        pages = self._context.pages
        self._page = pages[0] if pages else self._context.new_page()
        for extra in pages[1:]:
            extra.close()

    def stop(self) -> None:
        log = get_logger()
        try:
            if self._context is not None:
                self._context.close()
        except Exception as exc:  # navegador pode já ter morrido
            log.debug("Erro ao fechar o contexto: %s", exc)
        self._context = None
        self._page = None

    def shutdown(self) -> None:
        self.stop()
        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:
                pass
            self._playwright = None

    def restart(self) -> None:
        get_logger().warning("Reiniciando o navegador.")
        self.stop()
        self.start()

    # ------------------------------------------------------------------ acesso à aba

    def is_alive(self) -> bool:
        if self._context is None or self._page is None or self._page.is_closed():
            return False
        try:
            self._page.evaluate("1")
            return True
        except Exception:
            return False

    def page(self) -> Page:
        """Retorna a aba única; recria o navegador apenas se ele tiver caído."""
        if not self.is_alive():
            if self._context is not None:
                get_logger().warning("Navegador/aba não responde; recriando.")
                self.stop()
            self.start()
        # Fecha abas extras que o site possa ter aberto (pop-ups), mantendo a principal.
        for extra in list(self._context.pages):
            if extra is not self._page:
                try:
                    extra.close()
                except Exception:
                    pass
        return self._page
