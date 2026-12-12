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

    def list_documents(self, access_token: str) -> list[dict]:

        response = self.api_client.request(
            method="GET",
            endpoint="/documents",
            access_token=access_token,
        )

        return response.json()

    def delete_document(
        self,
        access_token: str,
        document_id: int,
    ) -> None:

        self.api_client.request(
            method="DELETE",
            endpoint=f"/documents/{document_id}",
            access_token=access_token,
        )