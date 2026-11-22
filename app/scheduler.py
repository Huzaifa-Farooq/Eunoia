"""
Background jobs, run as their own process (not inside the FastAPI workers, so jobs
don't run once per worker):

    python -m app.scheduler                   # keeps running, fires jobs on time
    python -m app.scheduler --run-now daily   # send the daily reports once, now (for testing)
    python -m app.scheduler --run-now weekly

Jobs use the server's local time:
    daily   every day at 12:00 AM      → yesterday's report
    weekly  every Monday at 12:00 AM   → last Monday–Sunday
"""
import argparse

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.logging import get_logger
from app.db.session import SessionLocal
from app.services.email_report_service import EmailReportService, ReportKind


logger = get_logger(__name__)


def send_reports(kind: str) -> dict:
    db = SessionLocal()
    try:
        return EmailReportService(db).run(ReportKind(kind))
    finally:
        db.close()


def build_scheduler() -> BlockingScheduler:
    scheduler = BlockingScheduler(job_defaults={
        "coalesce": True,             # if the server was asleep, send once, not once per missed run
        "max_instances": 1,
        "misfire_grace_time": 3600,   # still send if we're up to an hour late
    })
    scheduler.add_job(send_reports, CronTrigger(hour=0, minute=0), args=["daily"], id="daily_reports")
    scheduler.add_job(send_reports, CronTrigger(day_of_week="mon", hour=0, minute=0), args=["weekly"], id="weekly_reports")
    return scheduler


def main() -> None:
    parser = argparse.ArgumentParser(description="Eunoia background jobs")
    parser.add_argument("--run-now", choices=["daily", "weekly"], help="send these reports once and exit")
    args = parser.parse_args()

    if args.run_now:
        print(send_reports(args.run_now))
        return

    scheduler = build_scheduler()
    for job in scheduler.get_jobs():
        logger.info("Scheduled {} (trigger: {})", job.id, job.trigger)
    logger.info("Scheduler started")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped")


if __name__ == "__main__":
    main()
