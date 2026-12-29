# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Talks to a Turso database over HTTPS and looks like the part of sqlite3.Connection this app uses.

Protocol: https://docs.turso.tech/sdk/http/reference
"""
from __future__ import annotations

import http.client
import json
import re
import sqlite3
import threading
import time
from contextlib import suppress
from typing import Any, Iterable, Iterator
from urllib.parse import urlsplit

from core.errors import DatabaseUnavailable

TIMEOUT = 15
# Opening an HTTPS connection costs several round trips, so finished ones are kept for a moment.
KEEP_SECONDS = 20
_idle: dict[str, list[tuple[float, http.client.HTTPConnection]]] = {}
_lock = threading.Lock()


class Row:
    """Like sqlite3.Row: by name, by position, dict() and unpacking."""
    __slots__ = ("_names", "_values")

    def __init__(self, names: list[str], values: list):
        self._names, self._values = names, values

    def keys(self) -> list[str]:
        return self._names

    def __getitem__(self, key: int | slice | str):
        return self._values[self._names.index(key) if isinstance(key, str) else key]

    def __iter__(self) -> Iterator:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)


class Cursor:
    def __init__(self, result: dict):
        names = [c["name"] for c in result["cols"]]
        self._rows = iter([Row(names, [_from_wire(v) for v in row]) for row in result["rows"]])
        self.rowcount = result["affected_row_count"]
        self.lastrowid = int(result["last_insert_rowid"]) if result["last_insert_rowid"] is not None else None

    def fetchone(self) -> Row | None:
        return next(self._rows, None)

    def fetchall(self) -> list[Row]:
        return list(self._rows)

    def __iter__(self) -> Iterator[Row]:
        return self._rows


class Connection:
    def __init__(self, url: str, token: str):
        self._home = _origin(url)
        self._token = token
        self._seen: dict[str, dict] = {}
        self._end_stream()

    def execute(self, sql: str, params: Iterable | dict = ()) -> Cursor:
        """One page asks the same thing many times (who is this user?), and each trip is slow. So a
        connection, which lives for one page view, remembers its answers until something is changed.
        Inside a transaction every read is fresh, so checks made there stay reliable."""
        if self._open or not sql.lstrip().upper().startswith("SELECT"):
            return self.execute_all([(sql, params)])[0]
        key = json.dumps(_statement(sql, params))
        if key not in self._seen:
            self._seen[key] = self._send([(sql, params)])[0]
        return Cursor(self._seen[key])

    def executemany(self, sql: str, rows: Iterable[Iterable]) -> None:
        if statements := [(sql, row) for row in rows]:
            self.execute_all(statements)

    def execute_all(self, statements: list[tuple[str, Iterable | dict]]) -> list[Cursor]:
        """Many statements in one round trip. The server does not stop at an error, so change data
        this way only inside a transaction."""
        self._seen.clear()
        return [Cursor(r) for r in self._send(statements)]

    def _send(self, statements: list[tuple[str, Iterable | dict]]) -> list[dict]:
        first = statements[0][0].split(None, 1)[0].upper()
        if first == "BEGIN":
            self._open = True
        elif first in ("COMMIT", "ROLLBACK"):
            self._open = False
        requests = [{"type": "execute", "stmt": _statement(sql, params)} for sql, params in statements]
        # Outside a transaction nothing needs to stay open on the server.
        if not self._open:
            requests.append({"type": "close"})
        body = json.dumps({"baton": self._baton, "requests": requests}).encode()
        # Only these can be sent twice without changing anything twice.
        repeatable = self._baton is None and first in ("SELECT", "PRAGMA", "BEGIN")
        try:
            answer = self._post(body, repeatable)
        except DatabaseUnavailable:
            self._end_stream()
            raise
        if self._open:
            self._baton = answer["baton"]
            self._origin = _origin(answer["base_url"]) if answer.get("base_url") else self._origin
        else:
            self._end_stream()
        for result in answer["results"]:
            if result["type"] == "error":
                if first == "BEGIN":  # nothing was started, so there is nothing to roll back
                    self._end_stream()
                raise _error(result["error"])
        return [r["response"]["result"] for r in answer["results"][:len(statements)]]

    def close(self) -> None:
        if self._baton is not None:
            with suppress(sqlite3.Error, DatabaseUnavailable):
                self.execute("ROLLBACK")

    def _end_stream(self) -> None:
        self._baton: str | None = None
        self._open = False
        self._origin = self._home

    def _post(self, body: bytes, repeatable: bool) -> dict:
        headers = {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"}
        while True:
            line, reused = _take(self._origin)
            try:
                line.request("POST", "/v2/pipeline", body, headers)
                response = line.getresponse()
                status, text = response.status, response.read()
            except (OSError, http.client.HTTPException) as e:
                line.close()
                # The server may have dropped a kept connection; a new one shows if it is really down.
                if reused and repeatable:
                    continue
                raise DatabaseUnavailable("Database tidak bisa dihubungi. Coba lagi sebentar.") from e
            _give_back(self._origin, line)
            if status == 200:
                return json.loads(text)
            if status in (401, 403):
                raise DatabaseUnavailable("Token Turso salah atau kedaluwarsa. Periksa TURSO_AUTH_TOKEN.")
            raise DatabaseUnavailable(f"Database menolak permintaan (HTTP {status}). Coba lagi sebentar.")


def _origin(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme in ("libsql", "https") and parts.netloc:
        return f"https://{parts.netloc}"
    # The token must never travel unencrypted; plain http is only for a test server on this computer.
    if parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1"):
        return f"http://{parts.netloc}"
    raise DatabaseUnavailable("TURSO_DATABASE_URL harus diawali libsql:// atau https://.")


def _take(origin: str) -> tuple[http.client.HTTPConnection, bool]:
    with _lock:
        kept = _idle.setdefault(origin, [])
        while kept:
            since, line = kept.pop()
            if time.monotonic() - since < KEEP_SECONDS:
                return line, True
            line.close()
    parts = urlsplit(origin)
    kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    return kind(parts.hostname, parts.port, timeout=TIMEOUT), False


def _give_back(origin: str, line: http.client.HTTPConnection) -> None:
    with _lock:
        _idle[origin].append((time.monotonic(), line))


def _statement(sql: str, params: Iterable | dict) -> dict:
    if isinstance(params, dict):
        # sqlite3 ignores names the statement does not use; the server refuses them.
        used = set(re.findall(r":(\w+)", sql))
        return {"sql": sql, "named_args": [{"name": k, "value": _to_wire(v)} for k, v in params.items() if k in used]}
    return {"sql": sql, "args": [_to_wire(v) for v in params]}


def _to_wire(value: Any) -> dict:
    if value is None:
        return {"type": "null"}
    if isinstance(value, int):  # also bool
        return {"type": "integer", "value": str(int(value))}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    if isinstance(value, str):
        return {"type": "text", "value": value}
    raise TypeError(f"Unsupported parameter type: {type(value).__name__}")


def _from_wire(value: dict) -> Any:
    if value["type"] == "null":
        return None
    return int(value["value"]) if value["type"] == "integer" else value["value"]


def _error(error: dict) -> sqlite3.Error:
    # The same classes as sqlite3, so the rest of the app needs no difference.
    code, message = error.get("code") or "", error["message"]
    if "BLOCKED" in code or "BLOCKED" in message:
        return DatabaseUnavailable("Turso memblokir database, biasanya karena kuota habis. Periksa dashboard Turso.")
    if "CONSTRAINT" in code or "constraint failed" in message:
        return sqlite3.IntegrityError(message)
    return sqlite3.OperationalError(message)
