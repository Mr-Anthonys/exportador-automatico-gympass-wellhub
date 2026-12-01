# Cria/atualiza a tarefa "EVO Exportador Check-ins" no Agendador de Tarefas do Windows.
#
# Como funciona:
#  - Dispara todo dia às 06:00 e repete a cada 30 min até 21:00, além de no logon.
#  - "IgnoreNew": se o serviço já estiver rodando, o novo disparo é ignorado
#    (e o lock interno do main.py garante isso também). Se o serviço tiver caído,
#    o próximo disparo o reinicia -> recuperação automática.
#  - O próprio main.py decide os horários exatos (06:05, 06:15, ..., 20:55) e encerra às 21:00.
#
# Uso (PowerShell, na pasta do projeto):  powershell -ExecutionPolicy Bypass -File .\install_task.ps1

$ErrorActionPreference = "Stop"
$TaskName   = "EVO Exportador Check-ins"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Pythonw    = Join-Path $ProjectDir ".venv\Scripts\pythonw.exe"

if (-not (Test-Path $Pythonw)) {
    throw "Não encontrei $Pythonw. Crie o ambiente virtual antes (veja o README)."
}

$action = New-ScheduledTaskAction -Execute $Pythonw -Argument "main.py" -WorkingDirectory $ProjectDir

$daily = New-ScheduledTaskTrigger -Daily -At "06:00"
$repeat = New-ScheduledTaskTrigger -Once -At "06:00" `
    -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Hours 15)
$daily.Repetition = $repeat.Repetition
$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"

$settings = New-ScheduledTaskSettingsSet `
    -MultipleInstances IgnoreNew `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 16)

$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($daily, $logon) `
    -Settings $settings -Principal $principal -Force | Out-Null

Write-Host "Tarefa '$TaskName' registrada. Projeto: $ProjectDir"
Write-Host "Para iniciar agora:  Start-ScheduledTask -TaskName '$TaskName'"
