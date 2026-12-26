import json
import logging

from channels.generic.websocket import AsyncWebsocketConsumer

logger = logging.getLogger(__name__)


class QuizConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        """
        Handles the WebSocket connection.
        """
        self.joined_group = False
        self.session_id = self.scope["url_route"]["kwargs"]["session_id"]
        self.room_group_name = f"quiz_{self.session_id}"
        self.user = self.scope.get("user")

        # Reject if user is not authenticated
        if not self.user or not self.user.is_authenticated:
            logger.warning(
                "WS rejected (4001) unauthenticated user for session %s",
                self.session_id,
            )
            await self.close(code=4001)
            return

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name,
        )
        self.joined_group = True

        await self.accept()
        logger.info(
            "WS connected: user=%s session=%s channel=%s",
            self.user.id,
            self.session_id,
            self.channel_name,
        )

    async def disconnect(self, close_code):
        """
        Handles WebSocket disconnection.
        """
        if self.joined_group:
            try:
                await self.channel_layer.group_discard(
                    self.room_group_name,
                    self.channel_name,
                )
            except Exception:
                logger.exception(
                    "WS group_discard failed for session %s",
                    self.session_id,
                )
            finally:
                self.joined_group = False

        logger.info(
            "WS disconnected: session=%s code=%s",
            getattr(self, "session_id", None),
            close_code,
        )

    async def receive(self, text_data=None, bytes_data=None):
        """
        Handles client heartbeat pings to keep connections alive through proxies (e.g. Cloudflare/Render).
        """
        if not text_data:
            return
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return

        if data.get("type") == "ping":
            await self.send(text_data=json.dumps({"type": "pong"}))

    # ----------------------------------------------------
    # EVENT HANDLERS
    # These functions are triggered by your Views (via channel layer)
    # ----------------------------------------------------

    # Event 1: Participant Joined
    async def participant_joined(self, event):
        await self.send(text_data=json.dumps({
            "type": "participant_joined",
            "user_id": event["user_id"],
            "name": event["name"],
            "score": event["score"],
            "status": event["status"],
            "start_time": event["start_time"],
        }))

    # Event 2: Quiz Started
    async def quiz_started(self, event):
        await self.send(text_data=json.dumps({
            "type": "quiz_started",
        }))

    # Event 3: Participant Score Updated
    async def update_participant_score(self, event):
        await self.send(text_data=json.dumps({
            "type": "update_participant_score",
            "user_id": event["user_id"],
            "score": event["score"],
        }))

    # Event 4: Participant Status Updated
    async def update_participant_status(self, event):
        start_time_str = event.get("quiz_start_time")

        if event["status"] == "active":
            await self.send(text_data=json.dumps({
                "type": "update_participant_status",
                "user_id": event["user_id"],
                "status": event["status"],
                "quiz_start_time": start_time_str,
            }))
        else:
            await self.send(text_data=json.dumps({
                "type": "update_participant_status",
                "user_id": event["user_id"],
                "status": event["status"],
            }))

    # Event 5: Quiz Ended
    async def quiz_ended(self, event):
        await self.send(text_data=json.dumps({
            "type": "quiz_ended",
        }))
