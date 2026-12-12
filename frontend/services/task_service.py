
from frontend.services.api_client import APIClient


class TaskService:

    def __init__(self, api_client: APIClient):
        self.api_client = api_client

    def create_task(
        self,
        access_token: str,
        title: str,
        description: str | None = None,
    ) -> dict:

        response = self.api_client.request(
            method="POST",
            endpoint="/tasks",
            access_token=access_token,
            json={
                "title": title,
                "description": description,
            },
        )

        return response.json()

    def list_tasks(
        self,
        access_token: str,
    ) -> list[dict]:

        response = self.api_client.request(
            method="GET",
            endpoint="/tasks",
            access_token=access_token,
        )

        return response.json()

    def get_task(
        self,
        access_token: str,
        task_id: int,
    ) -> dict:

        response = self.api_client.request(
            method="GET",
            endpoint=f"/tasks/{task_id}",
            access_token=access_token,
        )

        return response.json()

    def update_task(
        self,
        access_token: str,
        task_id: int,
        data: dict,
    ) -> dict:

        response = self.api_client.request(
            method="PATCH",
            endpoint=f"/tasks/{task_id}",
            access_token=access_token,
            json=data,
        )

        return response.json()

    def delete_task(
        self,
        access_token: str,
        task_id: int,
    ) -> None:

        self.api_client.request(
            method="DELETE",
            endpoint=f"/tasks/{task_id}",
            access_token=access_token,
        )
