
from frontend.services.api_client import APIClient


class UserService:

    def __init__(self, api_client: APIClient):
        self.api_client = api_client

    def create_user(
        self,
        name: str,
        email: str,
        password: str,
    ) -> dict:

        response = self.api_client.request(
            method="POST",
            endpoint="/users",
            json={
                "name": name,
                "email": email,
                "password": password,
            },
        )

        return response.json()
