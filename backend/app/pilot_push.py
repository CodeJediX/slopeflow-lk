import asyncio
import logging
import os
import time

logger = logging.getLogger(__name__)


def build_sender():
    project = os.getenv("FIREBASE_PROJECT_ID")
    if not project:
        return None
    try:
        import firebase_admin
        from firebase_admin import messaging
    except ImportError as error:
        raise RuntimeError("Install requirements-google.txt to enable Firebase push") from error
    try:
        application = firebase_admin.get_app("floodsentinel")
    except ValueError:
        application = firebase_admin.initialize_app(options={"projectId": project}, name="floodsentinel")

    def send(item):
        if time.time() - item["created_at"] > 3600:
            return "EXPIRED"
        data = {key: str(item[key]) for key in (
            "alert_id", "user_id", "location_revision", "district", "town",
            "title", "message", "hazard_type", "severity", "created_at",
        )}
        try:
            messaging.send(messaging.Message(
                token=item["push_token"], data=data,
                android=messaging.AndroidConfig(priority="high", ttl=900),
            ), app=application)
        except (messaging.UnregisteredError, messaging.SenderIdMismatchError):
            return "INVALID"
        return "ACCEPTED"

    return send


async def deliver(store, send):
    while True:
        for item in await asyncio.to_thread(store.push_batch):
            try:
                state = await asyncio.to_thread(send, item)
            except Exception as error:
                logger.warning("Alert push retry (%s)", type(error).__name__)
                state = "PENDING"
            await asyncio.to_thread(store.push_result, item, state)
        await asyncio.sleep(1)
