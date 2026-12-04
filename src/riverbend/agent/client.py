"""The agent's only way to reach the scheduling API: typed calls over an httpx.Client."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx2 as httpx


class ApiProblem(Exception):
    """An API error response, or an unreachable API, as {code, message, next_step}."""

    def __init__(self, status: int, code: str, message: str, next_step: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.next_step = next_step

    def as_result(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message, "next_step": self.next_step}


@dataclass
class ApiClient:
    http: httpx.Client
    session_id: str

    def _call(
        self,
        method: str,
        path: str,
        *,
        params: Any = None,
        json: Any = None,
        key: str | None = None,
    ) -> Any:
        headers = {"X-Session-Id": self.session_id}
        if key is not None:
            headers["Idempotency-Key"] = key
        try:
            response = self.http.request(method, path, params=params, json=json, headers=headers)
        except httpx.HTTPError as error:
            raise ApiProblem(
                503, "api_unreachable", "The scheduling system is not reachable.",
                "Apologise and offer a staff handoff.",
            ) from error  # fmt: skip
        if response.status_code >= 400:
            try:
                body = response.json()
                raise ApiProblem(
                    response.status_code, body["code"], body["message"], body["next_step"]
                )
            except ValueError, KeyError:
                raise ApiProblem(
                    response.status_code, "api_error", "The scheduling system returned an error.",
                    "Apologise and offer a staff handoff.",
                ) from None  # fmt: skip
        return response.json()

    def types(self) -> list[dict[str, Any]]:
        return list(self._call("GET", "/appointment-types"))

    def clinic_info(self) -> dict[str, Any]:
        return dict(self._call("GET", "/clinic-info"))

    def insurance(self, plan: str) -> dict[str, Any]:
        return dict(self._call("GET", "/insurance", params={"plan": plan}))

    def availability(self, params: list[tuple[str, str]]) -> dict[str, Any]:
        return dict(self._call("GET", "/availability", params=params))

    def lookup(self, body: dict[str, Any]) -> dict[str, Any]:
        return dict(self._call("POST", "/appointment-lookup", json=body))

    def change(
        self, method: str, path: str, body: dict[str, Any] | None, *, dry_run: bool, key: str | None
    ) -> dict[str, Any]:
        params = {"dry_run": "true"} if dry_run else None
        return dict(self._call(method, path, params=params, json=body, key=key))

    def handoff(self, reason: str) -> dict[str, Any]:
        return dict(self._call("POST", "/handoff", json={"reason": reason}))
