
import json
from collections.abc import Iterator

from frontend.services.api_client import APIClient


class ChatService:

    def __init__(self, api_client: APIClient):
        self.api_client = api_client

    def stream_chat(
        self,
        access_token: str,
        message: str,
        conversation_id: int | None = None,
    ) -> Iterator[dict]:

        payload = {
            "message": message,
            "conversation_id": conversation_id,
        }

        response = self.api_client.request(
            method="POST",
            endpoint="/ai/chat",
            access_token=access_token,
            json=payload,
            stream=True,
            timeout=(10, 600),
        )

        try:
            response.raise_for_status()

            # Recupera o ID da conversa pelo cabeçalho HTTP
            current_conversation_id = response.headers.get(
                "X-Conversation-ID"
            )

            if current_conversation_id:
                current_conversation_id = int(
                    current_conversation_id
                )

            yield {
                "event": "start",
                "data": None,
                "conversation_id": current_conversation_id,
            }

            event = None
            data_lines = []

            for line in response.iter_lines(
                decode_unicode=True,
                chunk_size=1,
            ):

                if line == "":
                    if event is not None and data_lines:

                        data = "\n".join(data_lines)

                        yield {
                            "event": event,
                            "data": json.loads(data),
                            "conversation_id": current_conversation_id,
                        }

                    event = None
                    data_lines = []
                    continue

                if line.startswith("event:"):
                    event = line[6:].strip()

                elif line.startswith("data:"):
                    data_lines.append(
                        line[5:].strip()
                    )

            # Processa um possível último evento sem linha em branco
            if event is not None and data_lines:

                data = "\n".join(data_lines)

                yield {
                    "event": event,
                    "data": json.loads(data),
                    "conversation_id": current_conversation_id,
                }

        finally:
            response.close()
