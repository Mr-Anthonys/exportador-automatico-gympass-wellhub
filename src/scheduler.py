"""Agenda interna do expediente: execuções em horários fixos (06:05, 06:15, ... 20:55).

O Agendador de Tarefas do Windows só inicia este processo; quem dispara cada exportação
é este laço, para que o MESMO navegador e a MESMA aba sejam reutilizados o dia todo.
"""

from __future__ import annotations

import time as time_module
from datetime import datetime, timedelta
from typing import Callable

from .config import Config
from .logger import get_logger

MAX_SLEEP_CHUNK_S = 30


def day_slots(cfg: Config, day: datetime) -> list[datetime]:
    """Horários do dia: de start_time (inclusive) até end_time (exclusivo), a cada interval_minutes."""
    start = datetime.combine(day.date(), cfg.start_time)
    end = datetime.combine(day.date(), cfg.end_time)
    step = timedelta(minutes=cfg.interval_minutes)
    slots = []
    current = start
    while current < end:
        slots.append(current)
        current += step
    return slots


def next_slot(cfg: Config, now: datetime) -> datetime | None:
    """Próximo horário de hoje estritamente após 'now'; None se o expediente acabou."""
    for slot in day_slots(cfg, now):
        if slot > now:
            return slot
    return None


def _sleep_until(target: datetime) -> None:
    while True:
        remaining = (target - datetime.now()).total_seconds()
        if remaining <= 0:
            return
        time_module.sleep(min(remaining, MAX_SLEEP_CHUNK_S))


def run_daily_loop(cfg: Config, job: Callable[[], None]) -> None:
    """Executa 'job' em cada horário do expediente de hoje e retorna após end_time.

    As execuções são sequenciais: se uma demorar mais que o intervalo, os horários
    perdidos são ignorados e registrados no log (nunca há duas exportações simultâneas).
    """
    log = get_logger()
    now = datetime.now()

    if now.time() >= cfg.end_time:
        log.info("Fora do expediente (após %s). Nada a fazer hoje.", cfg.end_time.strftime("%H:%M"))
        return

    # 'cursor' = instante até o qual os horários já foram tratados (executados ou ignorados).
    cursor = now
    if now.time() < cfg.start_time:
        log.info("Aguardando o início do expediente às %s.", cfg.start_time.strftime("%H:%M"))
    elif cfg.run_immediately_on_start:
        log.info("Iniciado durante o expediente: executando agora.")
        job()

    while True:
        slot = next_slot(cfg, cursor)
        if slot is None:
            break

        now = datetime.now()
        if slot < now:
            missed = [s for s in day_slots(cfg, now) if cursor < s <= now]
            log.warning(
                "Execução(ões) de %s ignorada(s): a exportação anterior ainda estava em andamento.",
                ", ".join(s.strftime("%H:%M") for s in missed),
            )
            cursor = now
            continue

        log.debug("Próxima execução às %s", slot.strftime("%H:%M"))
        _sleep_until(slot)
        job()
        cursor = slot

    log.info("Expediente encerrado (%s).", cfg.end_time.strftime("%H:%M"))
