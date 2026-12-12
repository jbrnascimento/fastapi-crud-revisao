
from frontend.services.api_client import (
    APIClient,
    APIClientError,
)


class AuthService:

    def __init__(self, api_client: APIClient):
        self.api_client = api_client

    def login(
        self,
        email: str,
        password: str,
    ) -> dict:

        try:
            response = self.api_client.request(
                method="POST",
                endpoint="/auth/token",
                data={
                    "username": email,
                    "password": password,
                },
            )

            return response.json()

        except APIClientError:
            raise

    def refresh(
        self,
        refresh_token: str,
    ) -> dict:

        try:
            response = self.api_client.request(
                method="POST",
                endpoint="/auth/refresh",
                json={
                    "refresh_token": refresh_token,
                },
            )

            return response.json()

        except APIClientError:
            raise

    def logout(
        self,
        refresh_token: str,
        access_token: str,
    ) -> None:

        self.api_client.request(
            method="POST",
            endpoint="/auth/logout",
            access_token=access_token,
            json={
                "refresh_token": refresh_token,
            },
        )
