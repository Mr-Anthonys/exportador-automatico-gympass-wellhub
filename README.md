# Robô exportador de check-ins do EVO (Wellhub / TotalPass)

Exporta automaticamente o relatório **Gerencial → Agregadores → Check-in** do EVO a cada 10 minutos
(06:05 a 20:55), usando **um único Chromium e uma única aba** durante todo o expediente.

> O EVO é protegido por Cloudflare, que **bloqueia o Chromium headless** ("Sorry, you have been blocked").
> Por isso o navegador roda com janela, mas posicionada fora da tela (`browser.offscreen_window`): a recepção
> não a vê, apenas um item do Chromium na barra de tarefas. Não ative `headless: true`.

Saída (pasta configurável, padrão `C:\Academia\Checkins`):

```
C:\Academia\Checkins
    checkins.xlsx        arquivo do dia, substituído a cada execução bem-sucedida
    checkins.csv         mesma planilha em CSV (separador ;)
    automation.log       log (rotação diária, 30 dias)
    _temp\               downloads temporários (limpos a cada execução)
    _debug\              prints/HTML de falhas (últimos 40)
    _browser_profile\    perfil do Chromium (cookies/sessão)
    _state.json          data da última execução e URL da tela de Check-in
```

## Como funciona

- O **Agendador de Tarefas** apenas inicia `main.py` (06:00, repetindo a cada 30 min e no logon).
  Se o serviço já estiver rodando, o disparo é ignorado; se tiver caído, é reiniciado.
- O `main.py` mantém o navegador aberto e dispara as exportações nos horários fixos. Às 21:00 fecha o navegador e encerra.
- Cada execução: limpeza diária (se mudou o dia) → recarrega a tela de Check-in (a data já vem como hoje e
  os agregadores já vêm marcados) → clica no ícone de exportar → confirma em "Exportar" → valida o `.xlsx`
  baixado na pasta temporária → substitui `checkins.xlsx`/`checkins.csv` de forma atômica.
- Se a sessão expirar, o login é refeito automaticamente com as credenciais.
- Falhas são registradas e tentadas de novo no horário seguinte; após 3 falhas seguidas o navegador é reiniciado.
- Se `checkins.xlsx` estiver **aberto no Excel**, o Windows bloqueia a substituição: o log avisa e o arquivo é
  atualizado na próxima execução após ser fechado. Para consultar sem bloquear, abra o `.csv` ou uma cópia.

## 1. Instalar as dependências

Requer Python 3.10+ ([python.org](https://www.python.org/downloads/), marcar "Add python.exe to PATH").

```powershell
cd "C:\caminho\do\projeto"
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m playwright install chromium
```

## 2. Configurar

**Credenciais**: copie `.env.example` para `.env` (`copy .env.example .env`) e preencha. O `.env` nunca é versionado:

```
EVO_USER="email@exemplo.com"
EVO_PASSWORD="senha"
```

(Os nomes `inputEmail` / `inputPassword` também são aceitos.)

Opção mais segura: guardar a senha no Gerenciador de Credenciais do Windows e deixar só o usuário no `.env`:

```powershell
.venv\Scripts\python main.py --set-password
```

**`config.json`**: pastas, horários (`start_time`, `end_time`, `interval_minutes`), modo da janela, timeouts e
seletores do EVO. `evo.checkin_url` pode ficar vazio: a URL é descoberta pelo menu e guardada em `_state.json`.

## 3. Primeira execução / autenticação

Rode com o navegador visível para acompanhar o login e a exportação:

```powershell
.venv\Scripts\python main.py --once --headed --verbose
```

Se algo não for encontrado, rode o diagnóstico:

```powershell
.venv\Scripts\python main.py --diagnose
```

Ele navega até a tela de Check-in com o navegador visível e grava em `_debug\` um print, o HTML e um
`*_diagnose.txt` com todos os `mat-icon` e botões visíveis. Compare com os seletores do `config.json`:

| Seletor | Valor padrão | Como conferir no DevTools (F12 → ícone de seta "selecionar elemento") |
|---|---|---|
| `login_user` / `login_password` | `#usuario` / `#senha` | confirmados |
| `login_button` | `button.evo-button.primary` | confirmado pela classe informada |
| `menu_*` | texto exato "Gerencial", "Agregadores", "Check-in" | clique no item do menu e veja o texto |
| `export_icon` | `<mat-icon>get_app</mat-icon>` dentro de `button.mat-icon-button` | confirmado; se mudar, veja o texto dentro de `<mat-icon>` |
| `export_confirm_button` | `button` com texto "Exportar" | confirmar na janela de confirmação |

Se o ícone mudar de nome, troque o texto em `config.json`, por exemplo:
`"export_icon": "button.mat-icon-button mat-icon.material-icons:text-is(\"novo_nome\")"`.

## 4. Executar manualmente

```powershell
.venv\Scripts\python main.py            # serviço do expediente (fica rodando até 21:00)
.venv\Scripts\python main.py --once     # uma exportação agora, janela fora da tela
```

## 5. Agendador de Tarefas do Windows

```powershell
powershell -ExecutionPolicy Bypass -File .\install_task.ps1
Start-ScheduledTask -TaskName "EVO Exportador Check-ins"   # iniciar agora
```

A tarefa usa `pythonw.exe` (sem janela) e roda com o usuário logado. Para remover:
`Unregister-ScheduledTask -TaskName "EVO Exportador Check-ins"`.

## 6. Testar a limpeza diária

```powershell
.venv\Scripts\python main.py --cleanup
```

Remove apenas `checkins.xlsx`, `checkins.csv`, seus `.part` e os arquivos de `_temp\`. Para simular a virada do
dia, edite `_state.json` e coloque uma data anterior em `last_run_date`; a próxima execução fará a limpeza e
registrará "Limpeza diária realizada" no log.

## 7. Verificar os logs

`C:\Academia\Checkins\automation.log`. Cada execução registra início/fim, número de registros, caminho dos
arquivos e, em falha, o tipo (`auth`, `navigation`, `download`, `connection`, `timeout`, `file`) e o print em `_debug\`.

```powershell
Get-Content C:\Academia\Checkins\automation.log -Tail 50 -Wait
```

## 8. Recuperar após uma falha

1. Leia as últimas linhas do log e o print mais recente em `_debug\`.
2. Falha de autenticação: confira `.env`/senha e rode `main.py --once --headed`.
3. Seletor não encontrado (EVO mudou a tela): `main.py --diagnose` e ajuste `config.json`.
4. Reiniciar o serviço: finalize `pythonw.exe` no Gerenciador de Tarefas (ou `Stop-ScheduledTask`) e rode
   `Start-ScheduledTask -TaskName "EVO Exportador Check-ins"`. Mesmo sem isso, o Agendador o reinicia em até 30 min.
5. Sessão/perfil corrompido: com o serviço parado, apague `_browser_profile\` (login será refeito sozinho).
