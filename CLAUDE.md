# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Robô em Python + Playwright que exporta o relatório **Gerencial → Agregadores → Check-in** (Wellhub/TotalPass) do EVO (`evo5.w12app.com.br`, SPA Angular Material com rotas `#/`). Especificação original do cliente: `prompt_CLAUDE.md`. Guia de instalação/operação para o usuário: `README.md`.

## Comandos

```powershell
python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt; .venv\Scripts\python -m playwright install chromium
.venv\Scripts\python main.py --once --headed --verbose   # uma exportação com navegador visível (teste real)
.venv\Scripts\python main.py --diagnose                  # navega até Check-in, grava print/HTML/lista de mat-icon e botões em _debug\
.venv\Scripts\python main.py                             # serviço do expediente (o que o Agendador roda)
.venv\Scripts\python main.py --cleanup                   # força a limpeza diária
powershell -ExecutionPolicy Bypass -File .\install_task.ps1   # registra a tarefa no Agendador
```

Não há suíte de testes. A lógica offline (`scheduler`, `file_manager`) pode ser testada com um `Config` cujos `paths` apontem para uma pasta temporária (`dataclasses.replace`). Qualquer coisa que toque o EVO faz login numa conta real de cliente: peça confirmação antes de rodar.

## Arquitetura

- **Processo residente, não um processo por execução.** O Agendador (`install_task.ps1`) só inicia `main.py` (06:00 + repetição a cada 30 min + logon, `MultipleInstances IgnoreNew`), o que também serve para reiniciar o serviço se ele cair. `src/scheduler.py` dispara as exportações em horários fixos (`start_time` até `end_time` exclusivo, a cada `interval_minutes`) e retorna às 21:00. As execuções são sequenciais, e horários perdidos são registrados como ignorados.
- **Sem headless:** o EVO fica atrás de Cloudflare, que bloqueou o Chromium headless (testado em 2026-12-01). O modo de produção é `headless: false` + `offscreen_window: true` (janela em -32000,-32000). `--headed`/`--diagnose` mostram a janela na tela. Não tente burlar o Cloudflare (UA falso, plugins stealth): isso pode fazer o IP da academia ser bloqueado.
- **Um navegador, uma aba:** `src/browser.py` usa `launch_persistent_context` (perfil em `_browser_profile`) e reutiliza `pages[0]`. `page()` só recria o navegador se ele não responder e fecha pop-ups. `main.py` reinicia o navegador após N falhas seguidas.
- **Fluxo por execução** (`src/exporter.py::run_export`): limpeza diária se a data mudou → `evo.open_checkin_page` (recarrega a `checkin_url` salva em `_state.json`, ou navega pelo menu e salva a URL; refaz o login se `#usuario` estiver visível) → clica no `export_icon` → clica no "Exportar" da confirmação dentro de `expect_download` → `file_manager.process_download`. Na tela de Check-in, a data padrão já é hoje e os agregadores já vêm marcados, então o código não mexe em filtros. `run_export` nunca lança exceção: classifica o erro, salva print em `_debug` e retorna `RunResult`.
- **Arquivos** (`src/file_manager.py`): o download vai para `temp_dir` e é validado (zip + openpyxl), o CSV é gerado, e o resultado é copiado para `<alvo>.part` e trocado com `os.replace` (tenta de novo se o Excel estiver com o arquivo aberto). Exclusões passam por `_safe_delete`, que só remove filhos diretos da pasta autorizada, e `validate_directories` recusa a raiz do disco ou as pastas do usuário. O lock de instância única usa `msvcrt.locking`.
- **Configuração:** tudo em `config.json` (`src/config.py` → dataclass `Config` imutável), inclusive os **seletores do EVO**. Ajuste seletores ali, não no código. Credenciais: env `EVO_USER`/`EVO_PASSWORD` > keyring (serviço `evo-automation`) > `.env` (`EVO_*` ou `inputEmail`/`inputPassword`).

## Restrições

- Não invente seletores ou URLs do EVO. Confirmados: `#usuario`, `#senha`, botão de login `button.evo-button.primary`, menu Gerencial → Agregadores → Check-in, ícone de exportar = `<mat-icon>get_app</mat-icon>` dentro de `button.mat-icon-button` → botão "Exportar" na confirmação, download direto `file_export_<timestamp>.xlsx`. Fluxo validado de ponta a ponta em 2026-12-01 (a URL da tela fica em `_state.json`, ex.: `#/app/<ACADEMIA>/<filial>/gerencial/agregadores/checkin`).
- O EVO tem `id` duplicado: `<evo-input id="usuario">` envolve `<input id="usuario">`. Por isso os seletores usam `input#usuario`/`input#senha`.
- O escopo é só exportar. Nunca automatize aprovação de check-in nem liberação de catraca.
- `.env` contém credenciais reais: não leia o conteúdo em voz alta, não versione e não envie para lugar nenhum.
- Uma falha isolada nunca pode derrubar o serviço.
