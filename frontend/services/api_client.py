import os

import requests


API_URL = os.getenv(
    "API_URL",
    "http://localhost:8001",
)


class APIClientError(Exception):
    """Erro de comunicação com a API."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _extract_detail(response: requests.Response) -> str | None:
    """Lê o motivo do erro no corpo da resposta da API (campo 'detail')."""
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        return None

    if isinstance(detail, str):
        return detail

    # Erros de validação (422) chegam como uma lista de problemas.
    if isinstance(detail, list):
        mensagens = [
            item.get("msg", "") for item in detail if isinstance(item, dict)
        ]
        mensagens = [m for m in mensagens if m]
        if mensagens:
            return "; ".join(mensagens)

    return None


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

        except requests.HTTPError as exc:
            status_code = exc.response.status_code if exc.response is not None else None
            detail = _extract_detail(exc.response) if exc.response is not None else None

            raise APIClientError(
                detail or f"Erro ao comunicar com a API: {exc}",
                status_code=status_code,
            ) from exc

        except requests.RequestException as exc:
            raise APIClientError(
                f"Não foi possível conectar à API: {exc}"
            ) from exc