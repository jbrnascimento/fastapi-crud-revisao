
import os

import requests


API_URL = os.getenv(
    "API_URL",
    "http://localhost:8001",
)


class APIClientError(Exception):
    """Erro de comunicação com a API."""


class APIClient:

    def __init__(self):
        self.base_url = API_URL.rstrip("/")

        self.session = requests.Session()

    
    def request(
        self,
        method: str,
        endpoint: str,
        access_token: str | None = None,
        **kwargs,
    ):
        url = f"{self.base_url}/{endpoint.lstrip('/')}"

        headers = kwargs.pop("headers", {})
        timeout = kwargs.pop("timeout", 30)

        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"

        try:
            response = self.session.request(
                method=method,
                url=url,
                headers=headers,
                timeout=timeout,
                **kwargs,
            )

            response.raise_for_status()
            return response

        except requests.RequestException as exc:
            raise APIClientError(
                f"Erro ao comunicar com a API: {exc}"
            ) from exc
