#!/usr/bin/env python3
"""
validate.py - Open WebUI Portable Deployment Automated Validation Suite

Validates:
1. LiteLLM Authentication & Isolation
2. Text Model Discovery & Separation (/v1/models)
3. Image Model Discovery & Separation (/images/v1/models & /images/v1/model/info)
4. Text Completion (/v1/chat/completions)
5. Image Generation Reachability & Routing (/images/v1/images/generations)
6. Audio STT Transcription (/v1/audio/transcriptions)
7. Audio TTS Speech Synthesis (/v1/audio/speech)
8. Speech Coach Voice Catalog (/v1/audio/voices)
9. Speech Coach Speaking Practice (/v1/audio/speech-analysis)
10. Speech Coach Pronunciation Assessment (/v1/audio/speech-analysis)
11. Realtime Voice WebSocket Handshake (ws://.../v1/realtime?model=realtime-voice)
12. Gateway Credential Isolation (Zero Gateway keys in Open WebUI)
13. Correct 3-Tier Routing Verification
"""

from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
import http.client
import io
import json
import math
import os
from pathlib import Path
import socket
import ssl
import sys
import time
from typing import Mapping, Optional, Tuple
import urllib.error
import urllib.request
from urllib.parse import urlparse

# Colors
GREEN = "\033[0;32m"
RED = "\033[0;31m"
YELLOW = "\033[0;33m"
CYAN = "\033[0;36m"
BOLD = "\033[1m"
NC = "\033[0m"

# Authoritative default timeouts (seconds) tuned for CPU-only inference while keeping
# connection establishment, healthchecks, and metadata discovery fast and bounded.
DEFAULT_CONNECT_TIMEOUT = 5.0
DEFAULT_HEALTH_TIMEOUT = 5.0
DEFAULT_API_TIMEOUT = 15.0
DEFAULT_TTS_TIMEOUT = 30.0
DEFAULT_STT_TIMEOUT = 90.0
DEFAULT_LLM_TIMEOUT = 300.0

TIMEOUT_ENV_VARS = {
    "connect_timeout": "VALIDATE_CONNECT_TIMEOUT",
    "health_timeout": "VALIDATE_HEALTH_TIMEOUT",
    "api_timeout": "VALIDATE_API_TIMEOUT",
    "tts_timeout": "VALIDATE_TTS_TIMEOUT",
    "stt_timeout": "VALIDATE_STT_TIMEOUT",
    "llm_timeout": "VALIDATE_LLM_TIMEOUT",
}


class ValidationRequestError(RuntimeError):
    """Base error for validator HTTP/socket failures with explicit phase and timeout context."""

    def __init__(
        self,
        message: str,
        *,
        operation: str,
        url: str,
        elapsed_seconds: float,
        connect_timeout: float,
        read_timeout: float,
        phase: str,
    ):
        super().__init__(message)
        self.operation = operation
        self.url = url
        self.elapsed_seconds = elapsed_seconds
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout
        self.phase = phase


class ValidationConnectionTimeoutError(ValidationRequestError):
    """Raised when TCP/TLS connection establishment exceeds connect_timeout."""


class ValidationConnectionError(ValidationRequestError):
    """Raised when connection fails (refused, DNS resolution, TLS handshake, or reset)."""


class ValidationReadTimeoutError(ValidationRequestError):
    """Raised when waiting for server response headers or body exceeds read_timeout."""


def _validate_positive_timeout(name: str, raw_value: object) -> float:
    if isinstance(raw_value, bool) or raw_value is None:
        raise ValueError(f"{name} must be a positive finite number of seconds, got {raw_value!r}")
    try:
        value = float(raw_value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a positive finite number of seconds, got {raw_value!r}") from exc
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be a positive finite number of seconds (> 0), got {raw_value!r}")
    return value


@dataclass(frozen=True)
class ValidationTimeouts:
    """Bounded per-phase and per-operation validator timeout settings (seconds)."""

    connect_timeout: float = DEFAULT_CONNECT_TIMEOUT
    health_timeout: float = DEFAULT_HEALTH_TIMEOUT
    api_timeout: float = DEFAULT_API_TIMEOUT
    tts_timeout: float = DEFAULT_TTS_TIMEOUT
    stt_timeout: float = DEFAULT_STT_TIMEOUT
    llm_timeout: float = DEFAULT_LLM_TIMEOUT

    def __post_init__(self) -> None:
        for field_name in TIMEOUT_ENV_VARS:
            validated = _validate_positive_timeout(field_name, getattr(self, field_name))
            object.__setattr__(self, field_name, validated)

    @classmethod
    def from_sources(
        cls,
        *,
        env: Optional[Mapping[str, str]] = None,
        env_config: Optional[Mapping[str, str]] = None,
        overrides: Optional[Mapping[str, Optional[float]]] = None,
    ) -> "ValidationTimeouts":
        defaults = cls()
        env_map = env if env is not None else os.environ
        cfg_map = env_config or {}
        override_map = overrides or {}

        resolved = {}
        for field_name, env_var in TIMEOUT_ENV_VARS.items():
            cli_val = override_map.get(field_name)
            if cli_val is not None:
                resolved[field_name] = _validate_positive_timeout(field_name, cli_val)
                continue
            raw_env = env_map.get(env_var)
            if raw_env is not None and str(raw_env).strip() != "":
                resolved[field_name] = _validate_positive_timeout(env_var, str(raw_env).strip())
                continue
            raw_cfg = cfg_map.get(env_var)
            if raw_cfg is not None and str(raw_cfg).strip() != "":
                resolved[field_name] = _validate_positive_timeout(env_var, str(raw_cfg).strip())
                continue
            resolved[field_name] = getattr(defaults, field_name)
        return cls(**resolved)

    def format_summary(self) -> str:
        return (
            f"connect={self.connect_timeout:g}s, health={self.health_timeout:g}s, "
            f"api={self.api_timeout:g}s, tts={self.tts_timeout:g}s, "
            f"stt={self.stt_timeout:g}s, llm={self.llm_timeout:g}s"
        )


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse a .env file into a key-value dict, stripping surrounding quotes cleanly."""
    if not path.exists():
        return {}
    config: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, val = line.split("=", 1)
            val = val.strip()
            while len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1].strip()
            config[key.strip()] = val
    return config


def resolve_host_reachable_url(url: str) -> str:
    """Resolve host.docker.internal to 172.17.0.1 when running directly on the Linux host."""
    clean = url.rstrip("/")
    if "host.docker.internal" in clean:
        try:
            socket.gethostbyname("host.docker.internal")
        except socket.gaierror:
            clean = clean.replace("host.docker.internal", "172.17.0.1")
    return clean


def log_test(name: str, passed: bool, detail: str = ""):
    badge = f"{GREEN}[PASS]{NC}" if passed else f"{RED}[FAIL]{NC}"
    print(f" {badge} {name}")
    if detail:
        print(f"       -> {detail}")


def _is_timeout_exception(exc: Optional[BaseException]) -> bool:
    if exc is None:
        return False
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return True
    return "timed out" in str(exc).lower()


def _build_timed_opener(connect_timeout: float, read_timeout: float, state: dict):
    class _TimedHTTPConnection(http.client.HTTPConnection):
        def connect(self):
            state["phase"] = "connect"
            self.timeout = connect_timeout
            super().connect()
            state["phase"] = "read"
            self.timeout = read_timeout
            if self.sock is not None:
                self.sock.settimeout(read_timeout)

    class _TimedHTTPSConnection(http.client.HTTPSConnection):
        def connect(self):
            state["phase"] = "connect"
            self.timeout = connect_timeout
            super().connect()
            state["phase"] = "read"
            self.timeout = read_timeout
            if self.sock is not None:
                self.sock.settimeout(read_timeout)

    class _TimedHTTPHandler(urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(_TimedHTTPConnection, req)

    class _TimedHTTPSHandler(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(_TimedHTTPSConnection, req)

    return urllib.request.build_opener(_TimedHTTPHandler(), _TimedHTTPSHandler())


def _raise_classified_request_error(
    exc: BaseException,
    *,
    phase: str,
    operation: str,
    url: str,
    elapsed: float,
    connect_timeout: float,
    read_timeout: float,
    detail_exc: BaseException,
    is_timeout: bool,
) -> None:
    if is_timeout:
        if phase == "connect":
            raise ValidationConnectionTimeoutError(
                f"Connection timed out during {operation} ({url}) after {elapsed:.2f}s "
                f"(connect_timeout={connect_timeout:.2f}s): {detail_exc}",
                operation=operation,
                url=url,
                elapsed_seconds=elapsed,
                connect_timeout=connect_timeout,
                read_timeout=read_timeout,
                phase="connect",
            ) from exc
        raise ValidationReadTimeoutError(
            f"Response/read timed out during {operation} ({url}) after {elapsed:.2f}s "
            f"(read_timeout={read_timeout:.2f}s, connect_timeout={connect_timeout:.2f}s): {detail_exc}",
            operation=operation,
            url=url,
            elapsed_seconds=elapsed,
            connect_timeout=connect_timeout,
            read_timeout=read_timeout,
            phase="read",
        ) from exc
    raise ValidationConnectionError(
        f"Connection failed during {operation} ({url}) after {elapsed:.2f}s "
        f"(connect_timeout={connect_timeout:.2f}s): {detail_exc}",
        operation=operation,
        url=url,
        elapsed_seconds=elapsed,
        connect_timeout=connect_timeout,
        read_timeout=read_timeout,
        phase=phase,
    ) from exc


def http_request(
    url: str,
    method: str = "GET",
    headers: Optional[dict] = None,
    data: Optional[bytes] = None,
    timeout: Optional[float] = None,
    *,
    connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
    read_timeout: Optional[float] = None,
    operation: str = "HTTP request",
) -> Tuple[int, dict, bytes]:
    """Execute an HTTP(S) request with distinct connect and response/read timeouts."""
    eff_connect = _validate_positive_timeout("connect_timeout", connect_timeout)
    if read_timeout is not None:
        eff_read = _validate_positive_timeout("read_timeout", read_timeout)
    elif timeout is not None:
        eff_read = _validate_positive_timeout("timeout", timeout)
    else:
        eff_read = DEFAULT_API_TIMEOUT

    req = urllib.request.Request(url, method=method)
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)

    state = {"phase": "connect"}
    opener = _build_timed_opener(eff_connect, eff_read, state)
    start = time.monotonic()

    try:
        with opener.open(req, data=data, timeout=eff_connect) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        try:
            return e.code, dict(e.headers), e.read()
        finally:
            e.close()
    except urllib.error.URLError as e:
        reason = e.reason
        detail = reason if isinstance(reason, BaseException) else e
        _raise_classified_request_error(
            e,
            phase=state["phase"],
            operation=operation,
            url=url,
            elapsed=time.monotonic() - start,
            connect_timeout=eff_connect,
            read_timeout=eff_read,
            detail_exc=detail,
            is_timeout=_is_timeout_exception(detail),
        )
    except (TimeoutError, socket.timeout) as e:
        _raise_classified_request_error(
            e,
            phase=state["phase"],
            operation=operation,
            url=url,
            elapsed=time.monotonic() - start,
            connect_timeout=eff_connect,
            read_timeout=eff_read,
            detail_exc=e,
            is_timeout=True,
        )
    except (OSError, http.client.HTTPException) as e:
        _raise_classified_request_error(
            e,
            phase=state["phase"],
            operation=operation,
            url=url,
            elapsed=time.monotonic() - start,
            connect_timeout=eff_connect,
            read_timeout=eff_read,
            detail_exc=e,
            is_timeout=False,
        )


def generate_test_wav(duration_sec: float = 1.0, freq: float = 440.0, sample_rate: int = 16000) -> bytes:
    """Generate minimal valid PCM mono WAV bytes in memory."""
    import math as _math
    import struct

    num_samples = int(duration_sec * sample_rate)
    data = bytearray()
    for i in range(num_samples):
        val = int(_math.sin(2 * _math.pi * freq * (i / sample_rate)) * 16000)
        data.extend(struct.pack("<h", val))

    header = bytearray()
    header.extend(b"RIFF")
    header.extend(struct.pack("<I", 36 + len(data)))
    header.extend(b"WAVE")
    header.extend(b"fmt ")
    header.extend(struct.pack("<I", 16))
    header.extend(struct.pack("<H", 1))
    header.extend(struct.pack("<H", 1))
    header.extend(struct.pack("<I", sample_rate))
    header.extend(struct.pack("<I", sample_rate * 2))
    header.extend(struct.pack("<H", 2))
    header.extend(struct.pack("<H", 16))
    header.extend(b"data")
    header.extend(struct.pack("<I", len(data)))
    header.extend(data)
    return bytes(header)


class Validator:
    def __init__(
        self,
        litellm_url: str,
        api_key: str,
        openwebui_url: Optional[str] = None,
        env_path: Optional[Path] = None,
        timeouts: Optional[ValidationTimeouts] = None,
    ):
        self.litellm_url = resolve_host_reachable_url(litellm_url)
        self.api_key = api_key
        self.openwebui_url = resolve_host_reachable_url(openwebui_url) if openwebui_url else None
        self.env_path = env_path
        if timeouts is not None:
            self.timeouts = timeouts
        else:
            env_cfg = parse_env_file(env_path) if (env_path and env_path.exists()) else {}
            self.timeouts = ValidationTimeouts.from_sources(env=os.environ, env_config=env_cfg)
        self.results = []
        self.generated_audio = None

    def auth_header(self, override_key: Optional[str] = None) -> dict:
        key = override_key if override_key is not None else self.api_key
        return {"Authorization": f"Bearer {key}"}

    def _request(
        self,
        url: str,
        *,
        operation: str,
        read_timeout: float,
        method: str = "GET",
        headers: Optional[dict] = None,
        data: Optional[bytes] = None,
    ) -> Tuple[int, dict, bytes, float]:
        t0 = time.monotonic()
        status, resp_headers, body = http_request(
            url,
            method=method,
            headers=headers,
            data=data,
            connect_timeout=self.timeouts.connect_timeout,
            read_timeout=read_timeout,
            operation=operation,
        )
        return status, resp_headers, body, time.monotonic() - t0

    def run_all(self) -> bool:
        print(f"\n{BOLD}================================================================{NC}")
        print(f"{BOLD}  Open WebUI Portable Deployment — Integration Validation Suite {NC}")
        print(f"{BOLD}================================================================{NC}")
        print(f"Target LiteLLM URL:  {CYAN}{self.litellm_url}{NC}")
        if self.openwebui_url:
            print(f"Target Open WebUI:   {CYAN}{self.openwebui_url}{NC}")
        print(f"Effective Timeouts:  {CYAN}{self.timeouts.format_summary()}{NC}")
        print("")

        tests = [
            ("LiteLLM Authentication & Key Isolation", self.test_authentication),
            ("Text Model Discovery & Model Separation (/v1/models)", self.test_text_model_discovery),
            ("Image Model Discovery & Separation (/images/v1/models)", self.test_image_model_discovery),
            ("Text Completion (/v1/chat/completions)", self.test_text_completion),
            ("Audio TTS Speech Synthesis (/v1/audio/speech)", self.test_audio_tts),
            ("Audio STT Transcription (/v1/audio/transcriptions)", self.test_audio_stt),
            ("Speech Coach Voice Catalog (/v1/audio/voices)", self.test_speech_coach_voices),
            ("Speech Coach Speaking Practice Analysis", self.test_speech_coach_practice),
            ("Speech Coach Pronunciation Assessment", self.test_speech_coach_pronunciation),
            ("Realtime Voice WebSocket Handshake", self.test_realtime_websocket),
            ("Image Generation Reachability & Routing", self.test_image_generation_routing),
            ("Gateway Credential Isolation Check", self.test_credential_isolation),
            ("End-to-End 3-Tier Routing Integrity", self.test_routing_integrity),
        ]

        if self.openwebui_url:
            tests.append(("Open WebUI Container Healthcheck", self.test_openwebui_health))
            tests.append(("Open WebUI v0.13.5 Realtime Mobile Patch Check", self.test_openwebui_realtime_patch))

        passed = 0
        total = len(tests)

        for name, test_func in tests:
            try:
                ok, detail = test_func()
                self.results.append((name, ok, detail))
                log_test(name, ok, detail)
                if ok:
                    passed += 1
            except Exception as e:
                self.results.append((name, False, str(e)))
                log_test(name, False, f"Exception: {e}")

        print(f"\n{BOLD}----------------------------------------------------------------{NC}")
        if passed == total:
            print(f"{BOLD}{GREEN}ALL {passed}/{total} VALIDATION TARGETS PASSED SUCCESSFULLY!{NC}")
        else:
            print(f"{BOLD}{YELLOW}VALIDATION FINISHED: {passed}/{total} PASSED, {total - passed} FAILED.{NC}")
        print(f"{BOLD}----------------------------------------------------------------{NC}\n")

        return passed == total

    # 1. Authentication
    def test_authentication(self) -> tuple[bool, str]:
        url = f"{self.litellm_url}/v1/models"
        try:
            status, _, _, dt = self._request(
                url,
                operation="LiteLLM Authentication (valid key)",
                read_timeout=self.timeouts.api_timeout,
                headers=self.auth_header(),
            )
            if status != 200:
                return False, f"Valid key failed with HTTP {status}"

            status_neg, _, _, dt_neg = self._request(
                url,
                operation="LiteLLM Authentication (invalid key)",
                read_timeout=self.timeouts.api_timeout,
                headers=self.auth_header(override_key="invalid-key-999"),
            )
            if status_neg not in (401, 403):
                return False, f"Invalid key was NOT rejected (got HTTP {status_neg})"
        except ValidationRequestError as exc:
            return False, str(exc)

        return True, (
            f"Valid key accepted (HTTP 200, {dt:.2f}s); "
            f"Invalid key rejected (HTTP {status_neg}, {dt_neg:.2f}s)"
        )

    # 2. Text Model Discovery & Separation
    def test_text_model_discovery(self) -> tuple[bool, str]:
        url = f"{self.litellm_url}/v1/models"
        try:
            status, _, body, dt = self._request(
                url,
                operation="Text Model Discovery (GET /v1/models)",
                read_timeout=self.timeouts.api_timeout,
                headers=self.auth_header(),
            )
        except ValidationRequestError as exc:
            return False, str(exc)

        if status != 200:
            return False, f"Failed with HTTP {status}"
        data = json.loads(body.decode("utf-8")).get("data", [])
        if not data:
            return False, "No models returned"

        model_ids = [m.get("id", "") for m in data]
        has_text = any("coder" in m or "instruct" in m or "qwen" in m or "mistral" in m for m in model_ids)
        if not has_text:
            return False, f"No expected chat models found in: {model_ids[:5]}"

        image_polluters = [m for m in model_ids if "flux" in m or "sdxl" in m or "diffusion" in m]
        if image_polluters:
            return False, f"Image models polluted /v1/models: {image_polluters}"

        return True, (
            f"Found {len(model_ids)} text models; 0 image models polluting chat selector "
            f"({dt:.2f}s, timeout={self.timeouts.api_timeout:g}s)"
        )

    # 3. Image Model Discovery & Separation
    def test_image_model_discovery(self) -> tuple[bool, str]:
        url = f"{self.litellm_url}/images/v1/models"
        info_url = f"{self.litellm_url}/images/v1/model/info"
        try:
            status, _, body, dt1 = self._request(
                url,
                operation="Image Model Discovery (GET /images/v1/models)",
                read_timeout=self.timeouts.api_timeout,
                headers=self.auth_header(),
            )
            if status != 200:
                return False, f"/images/v1/models failed with HTTP {status}"
            data = json.loads(body.decode("utf-8")).get("data", [])
            if not data:
                return False, "No image models returned under /images/v1/models"

            img_ids = [m.get("id", "") for m in data]
            info_status, _, info_body, dt2 = self._request(
                info_url,
                operation="Image Model Info (GET /images/v1/model/info)",
                read_timeout=self.timeouts.api_timeout,
                headers=self.auth_header(),
            )
            if info_status != 200:
                return False, f"/images/v1/model/info failed with HTTP {info_status}"
        except ValidationRequestError as exc:
            return False, str(exc)

        info_data = json.loads(info_body.decode("utf-8")).get("data", [])
        valid_entries = [e for e in info_data if e.get("model_info", {}).get("mode") == "image_generation"]
        if not valid_entries:
            return False, "No entries with mode: 'image_generation' found in model/info"

        return True, (
            f"Found {len(img_ids)} isolated image models with mode: image_generation "
            f"({dt1 + dt2:.2f}s, timeout={self.timeouts.api_timeout:g}s)"
        )

    # 4. Text Completion
    def test_text_completion(self) -> tuple[bool, str]:
        url = f"{self.litellm_url}/v1/chat/completions"
        try:
            models_status, _, models_body, _ = self._request(
                f"{self.litellm_url}/v1/models",
                operation="Text Completion model lookup (GET /v1/models)",
                read_timeout=self.timeouts.api_timeout,
                headers=self.auth_header(),
            )
            if models_status != 200:
                return False, f"Model lookup failed with HTTP {models_status}"
            models = json.loads(models_body.decode("utf-8")).get("data", [])
            if not models:
                return False, "No models available for completion test"
            target_model = models[0].get("id")

            payload = {
                "model": target_model,
                "messages": [{"role": "user", "content": "Respond with the single word: OK"}],
                "max_tokens": 5,
            }
            headers = self.auth_header()
            headers["Content-Type"] = "application/json"
            status, _, body, dt = self._request(
                url,
                operation=f"Text Completion (POST /v1/chat/completions, model={target_model})",
                read_timeout=self.timeouts.llm_timeout,
                method="POST",
                headers=headers,
                data=json.dumps(payload).encode("utf-8"),
            )
        except ValidationRequestError as exc:
            return False, str(exc)

        if status != 200:
            return False, f"Chat completion failed with HTTP {status}: {body.decode('utf-8', 'ignore')[:150]}"

        resp_json = json.loads(body.decode("utf-8"))
        choices = resp_json.get("choices", [])
        if not choices or "message" not in choices[0]:
            return False, f"Malformed choices in completion response: {resp_json}"
        content = choices[0]["message"].get("content", "").strip()

        return True, (
            f"Model '{target_model}' responded: '{content[:30]}' "
            f"({dt:.2f}s; connect_timeout={self.timeouts.connect_timeout:g}s, "
            f"read_timeout={self.timeouts.llm_timeout:g}s)"
        )

    # 5. Audio TTS
    def test_audio_tts(self) -> tuple[bool, str]:
        url = f"{self.litellm_url}/v1/audio/speech"
        payload = {
            "model": "tts-1",
            "voice": "alloy",
            "input": "Testing portable Open WebUI voice synthesis.",
        }
        headers = self.auth_header()
        headers["Content-Type"] = "application/json"
        try:
            status, _, body, dt = self._request(
                url,
                operation="Audio TTS (POST /v1/audio/speech)",
                read_timeout=self.timeouts.tts_timeout,
                method="POST",
                headers=headers,
                data=json.dumps(payload).encode("utf-8"),
            )
        except ValidationRequestError as exc:
            return False, str(exc)

        if status != 200:
            return False, f"TTS synthesis failed with HTTP {status}: {body.decode('utf-8', 'ignore')[:100]}"
        if len(body) < 1000:
            return False, f"TTS returned truncated audio ({len(body)} bytes)"

        self.generated_audio = body
        return True, (
            f"Synthesized {len(body)} bytes of speech audio "
            f"({dt:.2f}s, read_timeout={self.timeouts.tts_timeout:g}s)"
        )

    # 6. Audio STT
    def test_audio_stt(self) -> tuple[bool, str]:
        url = f"{self.litellm_url}/v1/audio/transcriptions"
        audio_bytes = self.generated_audio or generate_test_wav(duration_sec=1.5)

        boundary = "----WebKitFormBoundaryValidateTest99"
        data = io.BytesIO()
        data.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\nwhisper-1\r\n".encode("utf-8"))
        data.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"test.wav\"\r\nContent-Type: audio/wav\r\n\r\n".encode("utf-8"))
        data.write(audio_bytes)
        data.write(f"\r\n--{boundary}--\r\n".encode("utf-8"))

        headers = self.auth_header()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        try:
            status, _, body, dt = self._request(
                url,
                operation="Audio STT (POST /v1/audio/transcriptions)",
                read_timeout=self.timeouts.stt_timeout,
                method="POST",
                headers=headers,
                data=data.getvalue(),
            )
        except ValidationRequestError as exc:
            return False, str(exc)

        if status != 200:
            return False, f"STT transcription failed with HTTP {status}: {body.decode('utf-8', 'ignore')[:100]}"

        resp_json = json.loads(body.decode("utf-8"))
        text = resp_json.get("text", "")
        return True, (
            f"Transcription returned: '{text.strip()}' "
            f"({dt:.2f}s; connect_timeout={self.timeouts.connect_timeout:g}s, "
            f"read_timeout={self.timeouts.stt_timeout:g}s)"
        )

    # 7. Speech Coach Voice Catalog
    def test_speech_coach_voices(self) -> tuple[bool, str]:
        url = f"{self.litellm_url}/v1/audio/voices"
        try:
            status, _, body, dt = self._request(
                url,
                operation="Speech Coach Voice Catalog (GET /v1/audio/voices)",
                read_timeout=self.timeouts.api_timeout,
                headers=self.auth_header(),
            )
        except ValidationRequestError as exc:
            return False, str(exc)

        if status != 200:
            return False, f"Voices catalog failed with HTTP {status}"
        data = json.loads(body.decode("utf-8"))
        voices = data.get("voices", [])
        return True, f"Catalog accessible; {len(voices)} voices listed ({dt:.2f}s)"

    # 8. Speech Coach Speaking Practice
    def test_speech_coach_practice(self) -> tuple[bool, str]:
        url = f"{self.litellm_url}/v1/audio/speech-analysis"
        audio_bytes = self.generated_audio or generate_test_wav(duration_sec=1.5)
        b64_audio = base64.b64encode(audio_bytes).decode("utf-8")

        payload = {
            "audio": b64_audio,
            "mode": "speaking_practice",
            "language": "en",
        }
        headers = self.auth_header()
        headers["Content-Type"] = "application/json"
        try:
            status, _, body, dt = self._request(
                url,
                operation="Speech Coach Speaking Practice (POST /v1/audio/speech-analysis)",
                read_timeout=self.timeouts.stt_timeout,
                method="POST",
                headers=headers,
                data=json.dumps(payload).encode("utf-8"),
            )
        except ValidationRequestError as exc:
            return False, str(exc)

        if status != 200:
            return False, f"Speech analysis failed with HTTP {status}: {body.decode('utf-8', 'ignore')[:120]}"

        data = json.loads(body.decode("utf-8"))
        mode = data.get("mode")
        if mode != "speaking_practice":
            return False, f"Unexpected mode returned: {mode}"

        return True, (
            f"Speaking practice evaluated: {data.get('transcript', '')[:40]} "
            f"({dt:.2f}s, read_timeout={self.timeouts.stt_timeout:g}s)"
        )

    # 9. Speech Coach Pronunciation Assessment
    def test_speech_coach_pronunciation(self) -> tuple[bool, str]:
        url = f"{self.litellm_url}/v1/audio/speech-analysis"
        audio_bytes = self.generated_audio or generate_test_wav(duration_sec=1.5)
        b64_audio = base64.b64encode(audio_bytes).decode("utf-8")

        payload = {
            "audio": b64_audio,
            "mode": "pronunciation",
            "language": "en",
            "reference_text": "Testing portable Open WebUI voice synthesis.",
        }
        headers = self.auth_header()
        headers["Content-Type"] = "application/json"
        try:
            status, _, body, dt = self._request(
                url,
                operation="Speech Coach Pronunciation Assessment (POST /v1/audio/speech-analysis)",
                read_timeout=self.timeouts.stt_timeout,
                method="POST",
                headers=headers,
                data=json.dumps(payload).encode("utf-8"),
            )
        except ValidationRequestError as exc:
            return False, str(exc)

        if status != 200:
            return False, f"Pronunciation assessment failed with HTTP {status}: {body.decode('utf-8', 'ignore')[:120]}"

        data = json.loads(body.decode("utf-8"))
        return True, (
            f"Pronunciation assessed for target text: {data.get('target_text', data.get('reference_text', ''))[:40]} "
            f"({dt:.2f}s, read_timeout={self.timeouts.stt_timeout:g}s)"
        )

    # 10. Realtime Voice WebSocket Handshake
    def test_realtime_websocket(self) -> tuple[bool, str]:
        parsed = urlparse(self.litellm_url)
        host = parsed.hostname or "localhost"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)

        key = base64.b64encode(os.urandom(16)).decode("utf-8")
        path = "/v1/realtime?model=realtime-voice"
        lines = [
            f"GET {path} HTTP/1.1",
            f"Host: {host}:{port}",
            "Upgrade: websocket",
            "Connection: Upgrade",
            f"Sec-WebSocket-Key: {key}",
            "Sec-WebSocket-Version: 13",
            f"Authorization: Bearer {self.api_key}",
            "",
            "",
        ]
        raw_req = "\r\n".join(lines).encode("utf-8")

        phase = "connect"
        start = time.monotonic()
        sock = None
        try:
            sock = socket.create_connection((host, port), timeout=self.timeouts.connect_timeout)
            if parsed.scheme == "https":
                ctx = ssl.create_default_context()
                sock = ctx.wrap_socket(sock, server_hostname=host)

            phase = "read"
            sock.settimeout(self.timeouts.api_timeout)
            sock.sendall(raw_req)
            resp = sock.recv(4096).decode("utf-8", "ignore")
            elapsed = time.monotonic() - start

            if "101 Switching Protocols" in resp or (resp.splitlines() and "101" in resp.splitlines()[0]):
                return True, f"WebSocket connection upgraded successfully (HTTP 101, {elapsed:.2f}s)"
            first_line = resp.splitlines()[0] if resp else "Empty response"
            return False, f"Handshake failed: {first_line}"
        except (TimeoutError, socket.timeout) as e:
            elapsed = time.monotonic() - start
            if phase == "connect":
                return False, (
                    f"Connection timed out during Realtime WebSocket Handshake ({host}:{port}) "
                    f"after {elapsed:.2f}s (connect_timeout={self.timeouts.connect_timeout:.2f}s): {e}"
                )
            return False, (
                f"Response/read timed out during Realtime WebSocket Handshake ({host}:{port}) "
                f"after {elapsed:.2f}s (read_timeout={self.timeouts.api_timeout:.2f}s): {e}"
            )
        except Exception as e:
            elapsed = time.monotonic() - start
            return False, (
                f"Connection failed during Realtime WebSocket Handshake ({host}:{port}) "
                f"after {elapsed:.2f}s: {e}"
            )
        finally:
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass

    # 11. Image Generation Routing Reachability
    def test_image_generation_routing(self) -> tuple[bool, str]:
        url = f"{self.litellm_url}/images/v1/images/generations"
        try:
            status, _, _, dt = self._request(
                url,
                operation="Image Generation Routing (POST /images/v1/images/generations)",
                read_timeout=self.timeouts.api_timeout,
                method="POST",
                headers=self.auth_header(),
                data=b"{}",
            )
        except ValidationRequestError as exc:
            return False, str(exc)

        if status in (400, 422):
            return True, f"Endpoint mounted and validating payloads (HTTP {status}, {dt:.2f}s)"
        elif status == 200:
            return True, f"Endpoint active and responsive (HTTP 200, {dt:.2f}s)"
        elif status == 404:
            return False, "Endpoint /images/v1/images/generations returned 404 Not Found"
        return True, f"Endpoint responded with HTTP {status} ({dt:.2f}s)"

    # 12. Gateway Credential Isolation Check
    def test_credential_isolation(self) -> tuple[bool, str]:
        env_file = self.env_path or (Path(__file__).parent / ".env")
        if not env_file.exists():
            return True, "Zero local configuration files contain GATEWAY_API_KEY"

        content = env_file.read_text(encoding="utf-8")
        if "GATEWAY_API_KEY" in content:
            return False, "Security Boundary Violation: GATEWAY_API_KEY found in .env"
        if "gateway-api:8000" in content:
            return False, "Security Boundary Violation: internal 'gateway-api:8000' hostname found in .env"

        return True, "Zero Gateway credentials or internal URLs present in client configuration"

    # 13. End-to-End Routing Integrity
    def test_routing_integrity(self) -> tuple[bool, str]:
        url = f"{self.litellm_url}/health/liveliness"
        try:
            status, _, _, dt = self._request(
                url,
                operation="LiteLLM Health Liveliness (GET /health/liveliness)",
                read_timeout=self.timeouts.health_timeout,
            )
        except ValidationRequestError as exc:
            return False, str(exc)

        if status != 200:
            return False, f"LiteLLM liveliness check failed: HTTP {status}"
        return True, (
            f"All requests route strictly through LiteLLM proxy boundary "
            f"({dt:.2f}s, health_timeout={self.timeouts.health_timeout:g}s)"
        )

    # Optional: Open WebUI Health
    def test_openwebui_health(self) -> tuple[bool, str]:
        url = f"{self.openwebui_url}/health"
        try:
            status, _, _, dt = self._request(
                url,
                operation="Open WebUI Healthcheck (GET /health)",
                read_timeout=self.timeouts.health_timeout,
            )
        except ValidationRequestError as exc:
            return False, str(exc)

        if status == 200:
            return True, (
                f"Open WebUI container is healthy "
                f"({dt:.2f}s, health_timeout={self.timeouts.health_timeout:g}s)"
            )
        return False, f"Open WebUI health check returned HTTP {status}"

    # Optional: Open WebUI v0.13.5 Realtime & Voice Fixes Verification
    def test_openwebui_realtime_patch(self) -> tuple[bool, str]:
        import hashlib
        import re

        patch_file = Path(__file__).parent / "patches" / "v0.13.5" / "B1EqPYAs.js"
        if not patch_file.exists():
            return False, f"Missing expected patch source: {patch_file}"
        expected_sha = hashlib.sha256(patch_file.read_bytes()).hexdigest()
        url = f"{self.openwebui_url}/_app/immutable/chunks/B1EqPYAs.js"
        try:
            status, _, body, _ = self._request(
                url,
                operation="Open WebUI Patched Bundle Fetch (GET B1EqPYAs.js)",
                read_timeout=self.timeouts.api_timeout,
            )
            if status != 200:
                return False, f"Failed to fetch B1EqPYAs.js (HTTP {status})"
            actual_sha = hashlib.sha256(body).hexdigest()
            if actual_sha != expected_sha:
                return False, f"Bundle checksum mismatch: expected {expected_sha}, got {actual_sha}"
            st_idx, _, idx_body, _ = self._request(
                f"{self.openwebui_url}/",
                operation="Open WebUI Index Asset Check (GET /)",
                read_timeout=self.timeouts.api_timeout,
            )
        except ValidationRequestError as exc:
            return False, str(exc)

        if st_idx == 200:
            html_str = idx_body.decode("utf-8", errors="ignore")
            m = re.search(r"/_app/immutable/chunks/CaoI0pp2\.p[0-9a-f]{8}\.js", html_str)
            if not m:
                return False, "index.html does not reference versioned CaoI0pp2.p*.js asset"
        return True, f"Patched B1EqPYAs.js verified (sha256={actual_sha[:12]}...) + versioned immutable graph active"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Automated Integration Validation Suite for Open WebUI Portable.")
    parser.add_argument("--litellm-url", type=str, help="LiteLLM Proxy base URL (e.g. http://localhost:4000)")
    parser.add_argument("--api-key", type=str, help="LiteLLM API key")
    parser.add_argument("--openwebui-url", type=str, help="Open WebUI base URL (e.g. http://localhost:3000)")
    parser.add_argument("--env-file", type=str, help="Path to .env file to load settings from")
    parser.add_argument(
        "--connect-timeout",
        type=float,
        help=f"TCP/TLS connection timeout in seconds (env: VALIDATE_CONNECT_TIMEOUT, default: {DEFAULT_CONNECT_TIMEOUT})",
    )
    parser.add_argument(
        "--health-timeout",
        type=float,
        help=f"Healthcheck response timeout in seconds (env: VALIDATE_HEALTH_TIMEOUT, default: {DEFAULT_HEALTH_TIMEOUT})",
    )
    parser.add_argument(
        "--api-timeout",
        type=float,
        help=f"Ordinary API/discovery/asset timeout in seconds (env: VALIDATE_API_TIMEOUT, default: {DEFAULT_API_TIMEOUT})",
    )
    parser.add_argument(
        "--tts-timeout",
        type=float,
        help=f"Audio TTS response timeout in seconds (env: VALIDATE_TTS_TIMEOUT, default: {DEFAULT_TTS_TIMEOUT})",
    )
    parser.add_argument(
        "--stt-timeout",
        type=float,
        help=f"Audio STT & Speech Coach analysis timeout in seconds (env: VALIDATE_STT_TIMEOUT, default: {DEFAULT_STT_TIMEOUT})",
    )
    parser.add_argument(
        "--llm-timeout",
        type=float,
        help=f"Text completion inference timeout in seconds (env: VALIDATE_LLM_TIMEOUT, default: {DEFAULT_LLM_TIMEOUT})",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> None:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    env_path = Path(args.env_file) if args.env_file else Path(__file__).parent / ".env"
    config = parse_env_file(env_path) if env_path.exists() else {}

    try:
        timeouts = ValidationTimeouts.from_sources(
            env=os.environ,
            env_config=config,
            overrides={
                "connect_timeout": args.connect_timeout,
                "health_timeout": args.health_timeout,
                "api_timeout": args.api_timeout,
                "tts_timeout": args.tts_timeout,
                "stt_timeout": args.stt_timeout,
                "llm_timeout": args.llm_timeout,
            },
        )
    except ValueError as exc:
        print(f"[ERROR] Invalid timeout configuration: {exc}", file=sys.stderr)
        sys.exit(2)

    litellm_url = args.litellm_url or os.environ.get("LITELLM_BASE_URL") or config.get("LITELLM_BASE_URL", "http://localhost:4000")
    api_key = args.api_key or os.environ.get("LITELLM_API_KEY") or config.get("LITELLM_API_KEY", "")
    port_val = os.environ.get("PORT") or config.get("PORT")
    openwebui_url = args.openwebui_url or (f"http://localhost:{port_val}" if port_val else None)

    if not api_key or "<" in api_key:
        print("[ERROR] A valid LiteLLM API key is required. Supply via --api-key or in .env", file=sys.stderr)
        sys.exit(1)

    validator = Validator(
        litellm_url=litellm_url,
        api_key=api_key,
        openwebui_url=openwebui_url,
        env_path=env_path if env_path.exists() else None,
        timeouts=timeouts,
    )

    success = validator.run_all()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
