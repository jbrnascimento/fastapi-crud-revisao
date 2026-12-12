
from frontend.services.api_client import APIClient


class HistoryService:

    def __init__(self, api_client: APIClient):
        self.api_client = api_client

    def list_conversations(
        self,
        access_token: str,
    ) -> list[dict]:

        response = self.api_client.request(
            method="GET",
            endpoint="/ai/conversations",
            access_token=access_token,
        )

        return response.json()

    def get_conversation(
        self,
        access_token: str,
        conversation_id: int,
    ) -> dict:

        response = self.api_client.request(
            method="GET",
            endpoint=f"/ai/conversations/{conversation_id}",
            access_token=access_token,
        )

        return response.json()

    def list_messages(
        self,
        access_token: str,
        conversation_id: int,
    ) -> list[dict]:

        response = self.api_client.request(
            method="GET",
            endpoint=(
                f"/ai/conversations/{conversation_id}/messages"
            ),
            access_token=access_token,
        )

        return response.json()

    def delete_conversation(
        self,
        access_token: str,
        conversation_id: int,
    ) -> None:

        self.api_client.request(
            method="DELETE",
            endpoint=f"/ai/conversations/{conversation_id}",
            access_token=access_token,
        )
