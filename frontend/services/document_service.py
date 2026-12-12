
from frontend.services.api_client import APIClient


class DocumentService:

    def __init__(self, api_client: APIClient):
        self.api_client = api_client

    def upload_document(
        self,
        access_token: str,
        filename: str,
        file_content: bytes,
    ) -> dict:

        response = self.api_client.request(
            method="POST",
            endpoint="/documents/upload",
            access_token=access_token,
            files={
                "file": (
                    filename,
                    file_content,
                    "application/pdf",
                )
            },
            timeout=(10, 600),
        )

        return response.json()
