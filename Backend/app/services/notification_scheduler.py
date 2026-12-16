import asyncio
import logging

from app.core.supabase_client import supabase_db
from app.notifications.notification_service import process_deadline_reminders_and_overdue

logger = logging.getLogger(__name__)

CHECK_INTERVAL_SECONDS = 900  # 15 minutes


async def notification_background_loop() -> None:
    """Periodically run deadline reminder and overdue assignment checks in the background."""
    while True:
        try:
            summary = await asyncio.to_thread(process_deadline_reminders_and_overdue, supabase_db)
            logger.info("Background notification scan complete: %s", summary)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Background notification scan failed: %r", exc)

        await asyncio.sleep(CHECK_INTERVAL_SECONDS)
