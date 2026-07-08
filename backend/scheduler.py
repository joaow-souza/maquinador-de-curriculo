import logging
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)
_scheduler: BackgroundScheduler = None
_last_run: datetime = None
_next_run: datetime = None
_job_callback = None


def set_callback(fn):
    global _job_callback
    _job_callback = fn


def _run_job():
    global _last_run
    _last_run = datetime.utcnow()
    logger.info(f"[SCHEDULER] Executando busca automática às {_last_run.isoformat()}")
    if _job_callback:
        try:
            _job_callback()
        except Exception as e:
            logger.error(f"[SCHEDULER] Erro na execução: {e}")


def start(interval_hours: int = 6):
    global _scheduler, _next_run
    if _scheduler and _scheduler.running:
        logger.info("[SCHEDULER] Já está rodando")
        return

    _scheduler = BackgroundScheduler()
    _scheduler.add_job(
        _run_job,
        trigger=IntervalTrigger(hours=interval_hours),
        id="busca_vagas",
        replace_existing=True,
    )
    _scheduler.start()
    job = _scheduler.get_job("busca_vagas")
    if job:
        _next_run = job.next_run_time
    logger.info(f"[SCHEDULER] Iniciado — intervalo: {interval_hours}h, próxima execução: {_next_run}")


def stop():
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("[SCHEDULER] Parado")


def status() -> dict:
    running = bool(_scheduler and _scheduler.running)
    next_run = None
    if running:
        job = _scheduler.get_job("busca_vagas")
        if job and job.next_run_time:
            next_run = job.next_run_time.isoformat()
    return {
        "running": running,
        "last_run": _last_run.isoformat() if _last_run else None,
        "next_run": next_run,
    }
