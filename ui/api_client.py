"""The only place in the UI that talks HTTP.

The UI is an ordinary client of the API: it imports nothing from app/ and
authenticates with the same X-API-Key header as any other caller.
"""

import os
from dataclasses import dataclass

import httpx
from dotenv import load_dotenv

DEFAULT_BASE_URL = "http://127.0.0.1:8000"

# The backend allows 120 seconds for a full four-agent run, so the UI must
# wait a little longer than that or it would report a failure while the
# server is still working.
GENERATE_TIMEOUT = 130.0
DEFAULT_TIMEOUT = 30.0

STATUS_MESSAGES = {
    401: "API key is missing or wrong. Check the sidebar.",
    403: "This key is not allowed to do that. The metrics need an admin key.",
    404: "Not found.",
    413: "That file is too large.",
    429: "Too many requests. Please wait a minute and try again.",
    500: "The server hit an unexpected error. Please try again.",
    502: "The AI service could not complete this request.",
    503: "Server is busy currently, please try again later.",
    504: "The request took too long, please try again.",
}


@dataclass
class ApiError(Exception):
    """A failed call, already turned into something a user can read."""

    message: str
    status_code: int | None = None
    request_id: str | None = None

    def __str__(self) -> str:
        return self.message


def env_base_url() -> str:
    return os.getenv("HIREREADY_API_URL", DEFAULT_BASE_URL).rstrip("/")


def env_api_key() -> str:
    """HIREREADY_API_KEY, or the first key from the server's own API_KEYS.

    The fallback keeps local use simple: .env already holds the keys the
    service accepts. At deployment the UI uses its own variable or the sidebar.
    """
    load_dotenv()
    key = os.getenv("HIREREADY_API_KEY", "").strip()
    if key:
        return key
    first, _, _ = os.getenv("API_KEYS", "").partition(",")
    return first.strip()


def env_admin_key() -> str:
    """The metrics endpoint needs its own key, kept apart from the usual one."""
    load_dotenv()
    key = os.getenv("HIREREADY_ADMIN_KEY", "").strip()
    if key:
        return key
    first, _, _ = os.getenv("ADMIN_API_KEYS", "").partition(",")
    return first.strip()


class ApiClient:
    """One method per endpoint. Every failure comes back as an ApiError."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = (base_url or env_base_url()).rstrip("/")
        self.api_key = api_key if api_key is not None else env_api_key()
        self._transport = transport

    # Requests

    def health(self) -> dict:
        return self._call("GET", "/health", authenticated=False)

    def generate_resume(self, profile: dict, job_description: str) -> dict:
        return self._call(
            "POST",
            "/api/v1/resume/generate",
            json={"profile": profile, "job_description": job_description},
            timeout=GENERATE_TIMEOUT,
        )

    def ingest(self, filename: str, content: bytes, doc_type: str) -> dict:
        return self._call(
            "POST",
            "/api/v1/documents/ingest",
            files={"file": (filename, content)},
            data={"doc_type": doc_type},
        )

    def list_documents(self) -> list[dict]:
        return self._call("GET", "/api/v1/documents")["documents"]

    def delete_document(self, document_id: str) -> dict:
        return self._call("DELETE", f"/api/v1/documents/{document_id}")

    def query(
        self,
        question: str,
        doc_type: str | None = None,
        top_k: int | None = None,
        history: list[dict] | None = None,
    ) -> dict:
        body: dict = {"question": question}
        if doc_type:
            body["doc_type"] = doc_type
        if top_k:
            body["top_k"] = top_k
        if history:
            body["history"] = history
        return self._call("POST", "/api/v1/documents/query", json=body)

    def metrics(self) -> dict:
        return self._call("GET", "/api/v1/metrics")

    # Plumbing

    def _call(
        self,
        method: str,
        path: str,
        *,
        authenticated: bool = True,
        timeout: float = DEFAULT_TIMEOUT,
        **kwargs,
    ) -> dict:
        if authenticated and not self.api_key:
            raise ApiError("No API key set. Enter it in the sidebar.")

        headers = {"X-API-Key": self.api_key} if authenticated else {}
        try:
            with httpx.Client(
                base_url=self.base_url, timeout=timeout, transport=self._transport
            ) as client:
                response = client.request(method, path, headers=headers, **kwargs)
        except httpx.TimeoutException as exc:
            raise ApiError("The request took too long, please try again.") from exc
        except httpx.RequestError as exc:
            raise ApiError(
                f"Cannot reach the API at {self.base_url}. Is the server running?"
            ) from exc

        if response.status_code >= 400:
            raise _error_from(response)
        try:
            return response.json()
        except ValueError as exc:
            # Usually the wrong address: a web page answered instead of the API.
            raise ApiError(
                f"{self.base_url} did not return JSON. "
                "Check the API URL: it should point at the API, not the UI.",
                status_code=response.status_code,
            ) from exc


def _error_from(response: httpx.Response) -> ApiError:
    """Prefers the API's own message, which is already written for a user."""
    message, request_id = "", None
    try:
        body = response.json()
    except ValueError:
        body = {}
    if isinstance(body, dict):
        message = str(body.get("error", ""))
        request_id = body.get("request_id")
        fields = body.get("fields")
        if fields:
            problems = ", ".join(
                f"{item.get('field')}: {item.get('problem')}" for item in fields
            )
            message = f"{message} ({problems})" if message else problems

    # Only the UI knows where the key is entered, so its own 401 text wins.
    if response.status_code == 401:
        message = STATUS_MESSAGES[401]
    if not message:
        message = STATUS_MESSAGES.get(
            response.status_code, f"Request failed with status {response.status_code}."
        )
    return ApiError(
        message=message, status_code=response.status_code, request_id=request_id
    )
