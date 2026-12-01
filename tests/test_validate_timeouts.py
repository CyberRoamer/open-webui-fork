"""Deterministic unit and mock-HTTP tests for open-webui-portable/validate.py timeouts."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

PORTABLE_ROOT = Path(__file__).resolve().parent.parent
if str(PORTABLE_ROOT) not in sys.path:
    sys.path.insert(0, str(PORTABLE_ROOT))

import configure  # noqa: E402
import validate  # noqa: E402


class _ControlledHandler(BaseHTTPRequestHandler):
    """Thread-safe configurable HTTP mock handler for deterministic timeout tests."""

    delays: dict[str, float] = {}
    release_events: dict[str, threading.Event] = {}

    def log_message(self, format, *args):  # noqa: A002
        return

    def _maybe_delay(self, path: str) -> None:
        ev = self.release_events.get(path)
        if ev is not None:
            ev.wait(timeout=5.0)
        delay = self.delays.get(path, 0.0)
        if delay > 0:
            time.sleep(delay)

    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):  # noqa: N802
        self._maybe_delay(self.path)
        if self.path in ("/health/liveliness", "/health"):
            return self._send_json(200, {"status": True})
        if self.path == "/v1/models":
            auth = self.headers.get("Authorization", "")
            if auth != "Bearer sk-test-key":
                return self._send_json(401, {"error": "unauthorized"})
            return self._send_json(200, {"data": [{"id": "huihui-qwen3.8-27b-abliterated-q4_k_m"}]})
        if self.path == "/v1/audio/voices":
            return self._send_json(200, {"voices": [{"id": "alloy"}]})
        return self._send_json(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        if length:
            self.rfile.read(length)
        self._maybe_delay(self.path)
        if self.path == "/v1/chat/completions":
            return self._send_json(200, {"choices": [{"message": {"content": "OK"}}]})
        if self.path == "/v1/audio/transcriptions":
            return self._send_json(200, {"text": "Slow CPU STT succeeded."})
        if self.path == "/v1/audio/speech":
            wav = validate.generate_test_wav(duration_sec=0.2)
            try:
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(wav)))
                self.end_headers()
                self.wfile.write(wav)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        if self.path == "/v1/audio/speech-analysis":
            return self._send_json(200, {"mode": "speaking_practice", "transcript": "ok"})
        return self._send_json(404, {"error": "not found"})


def _make_handler(delays=None, release_events=None):
    class _BoundHandler(_ControlledHandler):
        pass

    _BoundHandler.delays = dict(delays or {})
    _BoundHandler.release_events = dict(release_events or {})
    return _BoundHandler


def _get_unused_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestValidateTimeouts(unittest.TestCase):
    def test_1_default_timeout_configuration_and_bounds(self):
        defaults = validate.ValidationTimeouts()
        self.assertEqual(defaults.connect_timeout, 5.0)
        self.assertEqual(defaults.health_timeout, 5.0)
        self.assertEqual(defaults.api_timeout, 15.0)
        self.assertEqual(defaults.tts_timeout, 30.0)
        self.assertEqual(defaults.stt_timeout, 90.0)
        self.assertEqual(defaults.llm_timeout, 300.0)
        self.assertGreater(defaults.llm_timeout, defaults.stt_timeout)
        self.assertGreater(defaults.stt_timeout, defaults.api_timeout)
        self.assertLessEqual(defaults.health_timeout, defaults.api_timeout)

        # Reject zero, negative, boolean, non-numeric, NaN, and infinite waits
        for bad in (0, 0.0, -5.0, float("inf"), float("-inf"), float("nan"), True, "abc", None):
            with self.assertRaises(ValueError):
                validate.ValidationTimeouts(llm_timeout=bad)  # type: ignore[arg-type]
            with self.assertRaises(ValueError):
                validate.ValidationTimeouts(connect_timeout=bad)  # type: ignore[arg-type]

        # Shared timeout helper check in configure.py (no duplicate defaults)
        self.assertIs(configure.ValidationTimeouts, validate.ValidationTimeouts)

    def test_2_cli_and_environment_overrides_and_precedence(self):
        with tempfile.TemporaryDirectory() as td:
            env_path = Path(td) / ".env"
            env_path.write_text(
                "\n".join([
                    "LITELLM_BASE_URL=http://127.0.0.1:4000",
                    "LITELLM_API_KEY=sk-from-dotenv",
                    "VALIDATE_CONNECT_TIMEOUT=2.5",
                    "VALIDATE_HEALTH_TIMEOUT=3.5",
                    "VALIDATE_API_TIMEOUT=12.0",
                    "VALIDATE_TTS_TIMEOUT=22.0",
                    "VALIDATE_STT_TIMEOUT=65.0",
                    "VALIDATE_LLM_TIMEOUT=140.0",
                ]),
                encoding="utf-8",
            )
            cfg = validate.parse_env_file(env_path)
            # os.environ overrides .env, CLI overrides os.environ
            resolved = validate.ValidationTimeouts.from_sources(
                env={"VALIDATE_LLM_TIMEOUT": "200.0", "VALIDATE_STT_TIMEOUT": "75.0"},
                env_config=cfg,
                overrides={"connect_timeout": 1.5, "llm_timeout": 240.0},
            )
            self.assertEqual(resolved.connect_timeout, 1.5)
            self.assertEqual(resolved.health_timeout, 3.5)
            self.assertEqual(resolved.api_timeout, 12.0)
            self.assertEqual(resolved.tts_timeout, 22.0)
            self.assertEqual(resolved.stt_timeout, 75.0)
            self.assertEqual(resolved.llm_timeout, 240.0)

            # configure.write_env_file preserves VALIDATE_* keys
            out_env = Path(td) / "written.env"
            configure.write_env_file(out_env, cfg)
            reparsed = validate.parse_env_file(out_env)
            self.assertEqual(reparsed["VALIDATE_LLM_TIMEOUT"], "140.0")
            self.assertEqual(reparsed["VALIDATE_CONNECT_TIMEOUT"], "2.5")

        # Invalid CLI timeout exits non-zero cleanly
        with self.assertRaises(SystemExit) as exit_ctx:
            validate.main(["--api-key", "sk-test", "--llm-timeout", "0"])
        self.assertEqual(exit_ctx.exception.code, 2)

    def test_3_connection_timeout_distinct_from_read_timeout(self):
        # Connect phase times out when socket.create_connection raises TimeoutError
        with patch("socket.create_connection", side_effect=TimeoutError("connect timed out")):
            with self.assertRaises(validate.ValidationConnectionTimeoutError) as ctx:
                validate.http_request(
                    "http://127.0.0.1:4000/v1/chat/completions",
                    method="POST",
                    data=b"{}",
                    connect_timeout=0.05,
                    read_timeout=30.0,
                    operation="Text Completion (POST /v1/chat/completions)",
                )
        err = ctx.exception
        self.assertEqual(err.phase, "connect")
        self.assertIn("Connection timed out", str(err))
        self.assertIn("connect_timeout=0.05s", str(err))
        self.assertIn("Text Completion", str(err))

        # WebSocket connect timeout also reports connect_timeout distinctly
        v = validate.Validator(
            litellm_url="http://127.0.0.1:4000",
            api_key="sk-test-key",
            timeouts=validate.ValidationTimeouts(connect_timeout=0.05, api_timeout=1.0),
        )
        with patch("socket.create_connection", side_effect=TimeoutError("ws connect timed out")):
            ok, detail = v.test_realtime_websocket()
        self.assertFalse(ok)
        self.assertIn("Connection timed out", detail)
        self.assertIn("connect_timeout=0.05s", detail)

    def test_4_and_5_slow_but_successful_text_completion_and_stt(self):
        # Server sleeps 0.25s on inference endpoints: exceeds connect_timeout (0.05s) and api_timeout (0.08s),
        # yet succeeds within llm_timeout (1.5s) and stt_timeout (1.5s) — proving separate phase & tier timeouts!
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            _make_handler(delays={"/v1/chat/completions": 0.25, "/v1/audio/transcriptions": 0.25}),
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base_url = f"http://127.0.0.1:{server.server_address[1]}"
            timeouts = validate.ValidationTimeouts(
                connect_timeout=0.05,
                health_timeout=0.2,
                api_timeout=0.08,
                tts_timeout=0.5,
                stt_timeout=1.5,
                llm_timeout=1.5,
            )
            v = validate.Validator(litellm_url=base_url, api_key="sk-test-key", timeouts=timeouts)

            ok_health, _ = v.test_routing_integrity()
            self.assertTrue(ok_health)

            ok_llm, llm_detail = v.test_text_completion()
            self.assertTrue(ok_llm, llm_detail)
            self.assertIn("OK", llm_detail)
            self.assertIn("read_timeout=1.5s", llm_detail)

            ok_stt, stt_detail = v.test_audio_stt()
            self.assertTrue(ok_stt, stt_detail)
            self.assertIn("Slow CPU STT succeeded.", stt_detail)
            self.assertIn("read_timeout=1.5s", stt_detail)
        finally:
            server.shutdown()
            server.server_close()

    def test_6_and_8_actual_inference_timeout_and_operation_diagnostics(self):
        gate_llm = threading.Event()
        gate_stt = threading.Event()
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            _make_handler(release_events={"/v1/chat/completions": gate_llm, "/v1/audio/transcriptions": gate_stt}),
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base_url = f"http://127.0.0.1:{server.server_address[1]}"
            timeouts = validate.ValidationTimeouts(
                connect_timeout=1.0,
                health_timeout=0.2,
                api_timeout=1.0,
                tts_timeout=0.5,
                stt_timeout=0.12,
                llm_timeout=0.12,
            )
            v = validate.Validator(litellm_url=base_url, api_key="sk-test-key", timeouts=timeouts)

            # Direct http_request raises ValidationReadTimeoutError (not ValidationConnectionError)
            with self.assertRaises(validate.ValidationReadTimeoutError) as llm_ctx:
                validate.http_request(
                    f"{base_url}/v1/chat/completions",
                    method="POST",
                    headers={"Authorization": "Bearer sk-test-key", "Content-Type": "application/json"},
                    data=b"{}",
                    connect_timeout=1.0,
                    read_timeout=0.10,
                    operation="Text Completion (POST /v1/chat/completions)",
                )
            self.assertEqual(llm_ctx.exception.phase, "read")
            self.assertIn("Response/read timed out", str(llm_ctx.exception))
            self.assertIn("Text Completion", str(llm_ctx.exception))

            ok_llm, llm_detail = v.test_text_completion()
            self.assertFalse(ok_llm)
            self.assertIn("Response/read timed out", llm_detail)
            self.assertIn("Text Completion", llm_detail)
            self.assertIn("read_timeout=0.12s", llm_detail)

            ok_stt, stt_detail = v.test_audio_stt()
            self.assertFalse(ok_stt)
            self.assertIn("Response/read timed out", stt_detail)
            self.assertIn("Audio STT", stt_detail)
            self.assertIn("read_timeout=0.12s", stt_detail)

            # run_all reports effective timeouts and failing operation clearly
            buf = io.StringIO()
            with patch("sys.stdout", buf):
                all_ok = v.run_all()
            out = buf.getvalue()
            self.assertFalse(all_ok)
            self.assertIn("Effective Timeouts:", out)
            self.assertIn("Text Completion (/v1/chat/completions)", out)
            self.assertIn("Audio STT Transcription (/v1/audio/transcriptions)", out)
            self.assertIn("Response/read timed out", out)

            # configure.validate_litellm_connectivity reuses validate timeouts/http_request cleanly
            cfg_buf = io.StringIO()
            with patch("sys.stdout", cfg_buf):
                cfg_ok = configure.validate_litellm_connectivity(base_url, "sk-test-key")
            self.assertTrue(cfg_ok)
            self.assertIn("Liveliness endpoint reachable", cfg_buf.getvalue())
            self.assertIn("Authentication successful", cfg_buf.getvalue())
        finally:
            gate_llm.set()
            gate_stt.set()
            server.shutdown()
            server.server_close()

    def test_7_connection_failure_distinct_from_timeout(self):
        dead_port = _get_unused_port()
        dead_url = f"http://127.0.0.1:{dead_port}"

        t0 = time.monotonic()
        with self.assertRaises(validate.ValidationConnectionError) as ctx:
            validate.http_request(
                f"{dead_url}/v1/chat/completions",
                method="POST",
                data=b"{}",
                connect_timeout=1.0,
                read_timeout=180.0,
                operation="Text Completion (POST /v1/chat/completions)",
            )
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 2.0)
        self.assertNotIsInstance(ctx.exception, validate.ValidationReadTimeoutError)
        self.assertNotIsInstance(ctx.exception, validate.ValidationConnectionTimeoutError)
        self.assertIn("Connection failed", str(ctx.exception))
        self.assertIn("Text Completion", str(ctx.exception))

        v = validate.Validator(
            litellm_url=dead_url,
            api_key="sk-test-key",
            timeouts=validate.ValidationTimeouts(connect_timeout=0.5, health_timeout=0.5, llm_timeout=180.0),
        )
        ok_health, health_detail = v.test_routing_integrity()
        self.assertFalse(ok_health)
        self.assertIn("Connection failed", health_detail)
        self.assertIn("LiteLLM Health Liveliness", health_detail)

        ok_ws, ws_detail = v.test_realtime_websocket()
        self.assertFalse(ok_ws)
        self.assertIn("Connection failed", ws_detail)
        self.assertIn("Realtime WebSocket Handshake", ws_detail)


if __name__ == "__main__":
    unittest.main()
