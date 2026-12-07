"""Minimal Metasploit RPC (msfrpcd) client and daemon lifecycle for persistent sessions.

Speaks msfrpcd's JSON-RPC-over-HTTP API using only the standard library. The HTTP transport is
injectable so the client can be unit-tested without a running Metasploit. Conventions follow
Metasploit 6.x (``auth.login`` returns a token sent back as ``Authorization: Bearer <token>``).
"""

from __future__ import annotations

import ipaddress
import json
import subprocess
import time
import urllib.request
from typing import Any, Callable

from aiszx.core.errors import AiszxError


class MsfRpcError(AiszxError):
    """msfrpcd is unreachable, misconfigured, or returned an error."""


_DEFAULT_MSF_PASSWORDS = {"aiszxen", "aiszxen-rpc"}


def _is_loopback(host: str) -> bool:
    if host.lower() in ("localhost", "127.0.0.1", "::1"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def default_transport(url: str, payload: dict, headers: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", "replace")
    return json.loads(body)


class MsfRpcClient:
    """Thin JSON-RPC client for a running msfrpcd daemon."""

    def __init__(self, *, host: str = "127.0.0.1", port: int = 55553, user: str = "msf",
                 password: str = "aiszxen", timeout: float = 30,
                 transport: Callable | None = None) -> None:
        self.base = f"http://{host}:{port}/api/"
        self.user = user
        self.password = password
        self.timeout = timeout
        self._transport = transport or default_transport
        self._token: str | None = None

    def _call(self, method: str, *params: Any) -> Any:
        payload = {"jsonrpc": "2.0", "method": method, "params": list(params), "id": 1}
        headers = {"Content-Type": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            result = self._transport(self.base, payload, headers, self.timeout)
        except OSError as exc:
            raise MsfRpcError(f"msfrpcd is not reachable at {self.base}: {exc}") from None
        if not isinstance(result, dict) or result.get("error"):
            raise MsfRpcError(f"msfrpcd error: {result.get('error') if isinstance(result, dict) else result}")
        return result.get("result")

    def login(self) -> str:
        self._token = self._call("auth.login", self.user, self.password)
        return self._token

    def list_sessions(self) -> dict[str, Any]:
        result = self._call("session.list")
        return result if isinstance(result, dict) else {}

    def create_console(self) -> dict:
        result = self._call("console.create")
        return result if isinstance(result, dict) else {}

    def write(self, console_id: str, command: str) -> None:
        self._call("console.write", console_id, command + "\n")

    def read(self, console_id: str) -> str:
        result = self._call("console.read", console_id)
        return result.get("data", "") if isinstance(result, dict) else ""

    def busy(self, console_id: str) -> bool:
        result = self._call("console.read", console_id)
        return bool(isinstance(result, dict) and result.get("busy"))

    def destroy(self, console_id: str) -> None:
        self._call("console.destroy", console_id)

    def run_console(self, commands: list[str], *, poll: float = 0.5, max_wait: float = 300) -> str:
        console = self.create_console()
        cid = console.get("id")
        if cid is None:
            raise MsfRpcError("msfrpcd did not return a console id")
        chunks: list[str] = []
        try:
            for command in commands:
                self.write(cid, command)
            deadline = time.monotonic() + max_wait
            while time.monotonic() < deadline:
                data = self.read(cid)
                if data:
                    chunks.append(data)
                if not self.busy(cid):
                    break
                time.sleep(poll)
        finally:
            self.destroy(cid)
        return "".join(chunks)


class MsfRpcServer:
    """Starts and owns an msfrpcd daemon for the lifetime of an offensive task."""

    def __init__(self, *, host: str = "127.0.0.1", port: int = 55553, user: str = "msf",
                 password: str = "aiszxen", msfrpcd: list[str] | None = None) -> None:
        self._host = host
        self._password = password
        self.client = MsfRpcClient(host=host, port=port, user=user, password=password)
        self._cmd = msfrpcd or ["msfrpcd", "-P", password, "-U", user, "-S",
                                "-a", host, "-p", str(port)]
        self._proc: subprocess.Popen | None = None

    def start(self) -> MsfRpcClient:
        if self._password in _DEFAULT_MSF_PASSWORDS and not _is_loopback(self._host):
            raise MsfRpcError(
                f"refusing to start msfrpcd on non-loopback {self._host!r} with a default password; "
                "set offensive.msfrpc.password to a unique value before exposing msfrpcd beyond localhost")
        if self._proc is None:
            self._proc = subprocess.Popen(self._cmd, stdin=subprocess.DEVNULL,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                self.client.login()
                return self.client
            except MsfRpcError:
                time.sleep(0.5)
        raise MsfRpcError("msfrpcd did not become ready within 60s")

    def stop(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait()
            self._proc = None
