"""Focused regression tests for Stage A: reliable text-chat title generation in Open WebUI v0.13.5."""

from __future__ import annotations

import asyncio
import copy
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

PORTABLE_ROOT = Path(__file__).resolve().parent.parent
PATCHES_V0135 = PORTABLE_ROOT / "patches" / "v0.13.5"


def _dummy_decorator(*_args, **_kwargs):
    def _wrap(fn):
        return fn

    return _wrap


def _stub_module(registry: dict[str, types.ModuleType], name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    registry[name] = mod
    return mod


def _load_real_v0135_modules():
    """Load real patched `headers.py` and `middleware.py` under isolated `open_webui` stubs."""
    mods: dict[str, types.ModuleType] = {}

    class _DummyResponse:
        def __init__(self, content=None, status_code=200):
            self.content = content
            self.status_code = status_code

    class _DummyHTTPException(Exception):
        def __init__(self, status_code=400, detail=None):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

    class _Tasks:
        TITLE_GENERATION = "title_generation"
        FOLLOW_UP_GENERATION = "follow_up_generation"
        TAGS_GENERATION = "tags_generation"
        QUERY_GENERATION = "query_generation"
        IMAGE_PROMPT_GENERATION = "image_prompt_generation"
        TOOLS_FUNCTION_CALLING = "tools_function_calling"

    def _get_output_text(output):
        if not isinstance(output, list):
            return ""
        texts = []
        for item in output:
            if not isinstance(item, dict) or item.get("type") != "message":
                continue
            parts = item.get("content") or []
            if not isinstance(parts, list):
                continue
            joined = "".join(
                str(part.get("text"))
                for part in parts
                if isinstance(part, dict) and part.get("text") is not None
            )
            if joined and not joined.isspace():
                texts.append(joined)
        return "\n".join(texts)

    def _get_content_from_message(message):
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    return item.get("text")
        elif content:
            return content
        output_text = _get_output_text(message.get("output") if isinstance(message, dict) else None)
        return output_text or (content if isinstance(content, str) else None)

    def _get_message_list(messages_map, message_id):
        if not messages_map or message_id not in messages_map:
            return []
        chain = []
        visited = set()
        cur_id = message_id
        while cur_id and cur_id in messages_map and cur_id not in visited:
            visited.add(cur_id)
            msg = messages_map[cur_id]
            chain.append(msg)
            cur_id = msg.get("parentId")
        chain.reverse()
        return chain

    def _get_last_user_message_item(messages):
        for msg in reversed(messages or []):
            if isinstance(msg, dict) and msg.get("role") == "user":
                return msg
        return None

    def _get_last_user_message(messages):
        msg = _get_last_user_message_item(messages)
        if not msg:
            return None
        return _get_content_from_message(msg) or ""

    class _JSONCodec:
        JSONDecodeError = json.JSONDecodeError

        @staticmethod
        def loads(s):
            return json.loads(s)

    def _parse_follow_ups(text):
        start = text.find("{")
        end = text.rfind("}")
        if 0 <= start <= end:
            return json.loads(text[start : end + 1]).get("follow_ups", [])
        return []

    def _replace_skill_mentions_with_labels(text):
        return re.sub(r"\{\$@[^|}]+\|([^}]+)\}", r"@\1", str(text or ""))

    async def _default_async(*_args, **_kwargs):
        return None

    class _ChatsStub:
        get_messages_map_by_chat_id = staticmethod(_default_async)
        get_chat_title_by_id = staticmethod(_default_async)
        get_chat_by_id = staticmethod(_default_async)
        update_chat_title_by_id = staticmethod(_default_async)
        update_chat_tags_by_id = staticmethod(_default_async)
        upsert_message_to_chat_by_id_and_message_id = staticmethod(_default_async)

    class _ChatMessagesStub:
        has_queued_message = staticmethod(lambda *_a, **_kw: asyncio.sleep(0, result=False))

    class _ConfigStub:
        get = staticmethod(_default_async)

    class _EmptyStub:
        def __getattr__(self, name):
            return None

    _stub_module(mods, "jwt", encode=lambda *_a, **_kw: "stub-jwt")
    _stub_module(mods, "aiocache", cached=_dummy_decorator)
    _stub_module(mods, "fastapi", HTTPException=_DummyHTTPException, Request=object)
    _stub_module(mods, "fastapi.responses", HTMLResponse=_DummyResponse, JSONResponse=_DummyResponse)
    _stub_module(
        mods,
        "starlette.responses",
        JSONResponse=_DummyResponse,
        Response=_DummyResponse,
        StreamingResponse=_DummyResponse,
    )

    _stub_module(mods, "open_webui")
    _stub_module(mods, "open_webui.utils")
    _stub_module(mods, "open_webui.routers")
    _stub_module(mods, "open_webui.models")
    _stub_module(mods, "open_webui.retrieval")
    _stub_module(mods, "open_webui.socket")
    _stub_module(mods, "open_webui.utils.access_control")
    _stub_module(mods, "open_webui.utils.images")
    _stub_module(mods, "open_webui.utils.mcp")

    _stub_module(
        mods,
        "open_webui.config",
        CACHE_DIR="/tmp",
        CODE_INTERPRETER_BLOCKED_MODULES=[],
        CODE_INTERPRETER_PYODIDE_PROMPT="",
        DEFAULT_CODE_INTERPRETER_PROMPT="",
        DEFAULT_TOOLS_FUNCTION_CALLING_PROMPT_TEMPLATE="",
        DEFAULT_VOICE_MODE_PROMPT_TEMPLATE="",
    )
    _stub_module(mods, "open_webui.constants", TASKS=_Tasks)
    _stub_module(
        mods,
        "open_webui.env",
        BYPASS_MODEL_ACCESS_CONTROL=False,
        CHAT_RESPONSE_MAX_TOOL_CALL_ITERATIONS=5,
        CHAT_RESPONSE_STREAM_DELTA_CHUNK_SIZE=1,
        ENABLE_API_OUTLET_FILTERS=False,
        ENABLE_CHAT_RESPONSE_BASE64_IMAGE_URL_CONVERSION=False,
        ENABLE_CHAT_RESPONSE_STREAM_INPLACE_APPEND=False,
        ENABLE_FUNCTIONS=False,
        ENABLE_QUERIES_CACHE=False,
        ENABLE_REALTIME_CHAT_SAVE=False,
        ENABLE_RESPONSES_API_STATEFUL=False,
        ENABLE_TOOL_SERVERS=False,
        GLOBAL_LOG_LEVEL="INFO",
        RAG_SYSTEM_CONTEXT="",
        ENABLE_FORWARD_USER_INFO_HEADERS=False,
        FORWARD_SESSION_INFO_HEADER_CHAT_ID="X-OpenWebUI-Chat-Id",
        FORWARD_USER_INFO_HEADER_AUTH_TYPE="X-OpenWebUI-Auth-Type",
        FORWARD_USER_INFO_HEADER_JWT="X-OpenWebUI-User-JWT",
        FORWARD_USER_INFO_HEADER_JWT_EXPIRES_SECONDS=60,
        FORWARD_USER_INFO_HEADER_JWT_SECRET="",
        FORWARD_USER_INFO_HEADER_USER_EMAIL="X-OpenWebUI-User-Email",
        FORWARD_USER_INFO_HEADER_USER_ID="X-OpenWebUI-User-Id",
        FORWARD_USER_INFO_HEADER_USER_NAME="X-OpenWebUI-User-Name",
        FORWARD_USER_INFO_HEADER_USER_ROLE="X-OpenWebUI-User-Role",
    )
    _stub_module(mods, "open_webui.events", EVENTS=SimpleNamespace(), build_event=lambda *_a, **_kw: {}, publish_event=_default_async)
    _stub_module(mods, "open_webui.models.access_grants", AccessGrants=_EmptyStub())
    _stub_module(mods, "open_webui.models.chat_messages", ChatMessages=_ChatMessagesStub)
    _stub_module(mods, "open_webui.models.chats", Chats=_ChatsStub)
    _stub_module(mods, "open_webui.models.config", Config=_ConfigStub)
    _stub_module(mods, "open_webui.models.folders", Folders=_EmptyStub())
    _stub_module(mods, "open_webui.models.groups", Groups=_EmptyStub())
    _stub_module(mods, "open_webui.models.models", Models=_EmptyStub())
    _stub_module(mods, "open_webui.models.users", UserModel=object, Users=_EmptyStub())
    _stub_module(mods, "open_webui.retrieval.utils", filter_source_metadata=lambda x: x, get_sources_from_items=_default_async)
    _stub_module(mods, "open_webui.routers.images", CreateImageForm=object, EditImageForm=object, image_edits=_default_async, image_generations=_default_async)
    _stub_module(mods, "open_webui.routers.pipelines", get_sorted_filters=_default_async, process_pipeline_inlet_filter=_default_async, process_pipeline_outlet_filter=_default_async)
    _stub_module(mods, "open_webui.routers.retrieval", SearchForm=object, process_web_search=_default_async)
    _stub_module(
        mods,
        "open_webui.routers.tasks",
        generate_chat_tags=_default_async,
        generate_follow_ups=_default_async,
        generate_image_prompt=_default_async,
        generate_queries=_default_async,
        generate_title=_default_async,
    )
    _stub_module(mods, "open_webui.socket.main", get_event_call=_default_async, get_event_emitter=_default_async)
    _stub_module(mods, "open_webui.tasks", append_response_stream=_default_async, clear_response_stream=_default_async, save_response_stream=_default_async)
    _stub_module(mods, "open_webui.utils.access_control", has_permission=lambda *_a, **_kw: True)
    _stub_module(mods, "open_webui.utils.access_control.files", get_owner_accessible_folder_files=_default_async)
    _stub_module(mods, "open_webui.utils.access_control.folders", has_folder_access=lambda *_a, **_kw: True)
    _stub_module(mods, "open_webui.utils.ask_user", stage_ask_user_tool_calls=_default_async)
    _stub_module(mods, "open_webui.utils.audit", log_model_usage=_default_async)
    _stub_module(mods, "open_webui.utils.auth", get_verified_user_by_id=lambda *_a, **_kw: asyncio.sleep(0, result=True))
    _stub_module(mods, "open_webui.utils.aws", AWS_SIGV4=None)
    _stub_module(mods, "open_webui.utils.chat", generate_chat_completion=_default_async)
    _stub_module(
        mods,
        "open_webui.utils.chat_id",
        is_saved_chat_id=lambda cid: bool(cid) and not str(cid).startswith("local:"),
        is_temporary_chat_id=lambda cid: not cid or str(cid).startswith("local:"),
    )
    _stub_module(mods, "open_webui.utils.code_interpreter", execute_code_jupyter=_default_async)
    _stub_module(mods, "open_webui.utils.context_compaction", apply_summary_checkpoint=lambda *a, **kw: None, compact_messages=lambda *a, **kw: None, split_messages=lambda *a, **kw: ([], []))
    _stub_module(mods, "open_webui.utils.files", convert_markdown_base64_images=lambda x: x, get_file_url_from_base64=lambda *a, **kw: "", get_image_base64_from_url=lambda *a, **kw: "", get_image_url_from_base64=lambda *a, **kw: "")
    _stub_module(mods, "open_webui.utils.filter", FilterContext=object, get_filter_context=lambda *a, **kw: None, get_filter_functions=lambda *a, **kw: [], process_filter_functions=_default_async)
    _stub_module(mods, "open_webui.utils.images.connections", get_requested_image_model=lambda *a, **kw: None)
    _stub_module(mods, "open_webui.utils.json_codec", JSONCodec=_JSONCodec, dumps_bytes=lambda obj: json.dumps(obj).encode("utf-8"))
    _stub_module(mods, "open_webui.utils.machines", filter_user_terminal_tools=lambda *a, **kw: None, save_tool_result_to_machine=_default_async, upload_files_to_machine=_default_async, is_machine_ref=lambda *_: False, machine_id_of=lambda *_: None, strip_machine_prefix=lambda x: x)
    _stub_module(mods, "open_webui.utils.mcp.apps", MCPAppResult=object)
    _stub_module(mods, "open_webui.utils.memory", add_memory_context=_default_async, memory_context_enabled=lambda *_: False, recall_memories=_default_async, review_memory_after_turn=_default_async)
    _stub_module(
        mods,
        "open_webui.utils.misc",
        add_or_update_system_message=lambda *a, **kw: None,
        add_or_update_user_message=lambda *a, **kw: None,
        convert_output_to_messages=lambda *a, **kw: [],
        extract_urls=lambda *_: [],
        get_content_from_message=_get_content_from_message,
        get_last_assistant_message=lambda *a, **kw: None,
        get_last_tool_result=lambda *a, **kw: None,
        get_last_user_message=_get_last_user_message,
        get_last_user_message_item=_get_last_user_message_item,
        get_message_list=_get_message_list,
        get_output_text=_get_output_text,
        get_paired_tool_call_ids=lambda *a, **kw: [],
        get_reasoning_details=lambda *a, **kw: None,
        get_response_error_detail=lambda *a, **kw: None,
        get_system_message=lambda *a, **kw: None,
        get_tool_results=lambda *a, **kw: [],
        is_empty_reply=lambda *a, **kw: False,
        is_raster_image_content_type=lambda *a, **kw: False,
        merge_system_messages=lambda *a, **kw: [],
        prepend_to_first_user_message_content=lambda *a, **kw: None,
        set_last_user_message_content=lambda *a, **kw: None,
        strip_empty_content_blocks=lambda x: x,
    )
    _stub_module(mods, "open_webui.utils.models", check_model_access=_default_async)
    _stub_module(mods, "open_webui.utils.oauth", get_system_oauth_token=_default_async)
    _stub_module(mods, "open_webui.utils.payload", apply_params_to_form_data=lambda *a, **kw: None, apply_system_prompt_to_body=lambda *a, **kw: None)
    _stub_module(mods, "open_webui.utils.plugin", load_function_module_by_id=_default_async)
    _stub_module(mods, "open_webui.utils.response", convert_responses_stream_to_chat_completions=lambda *a, **kw: None, get_response_delta_key=lambda *_: "", get_response_usage=lambda *_: {}, handle_responses_streaming_event=lambda *a, **kw: None, merge_usage=lambda *a, **kw: {}, normalize_usage=lambda *a, **kw: {}, update_usage_snapshot=lambda *a, **kw: None)
    _stub_module(mods, "open_webui.utils.router_models", resolve_router_model=lambda *a, **kw: None)
    _stub_module(mods, "open_webui.utils.sanitize", sanitize_code=lambda x: x)
    _stub_module(
        mods,
        "open_webui.utils.skills",
        apply_skills_create_prompt=lambda *a, **kw: None,
        extract_skill_ids_from_messages=lambda *_: [],
        has_prior_user_message=lambda *_: False,
        replace_skill_mentions_with_labels=_replace_skill_mentions_with_labels,
        strip_skill_mentions=lambda x: x,
    )
    _stub_module(
        mods,
        "open_webui.utils.task",
        get_task_model_id=lambda *a, **kw: None,
        parse_follow_ups=_parse_follow_ups,
        rag_template=lambda *a, **kw: "",
        tools_function_calling_generation_template=lambda *a, **kw: "",
    )
    _stub_module(mods, "open_webui.utils.tool_approval", complete_tool_call=_default_async, pending_tool_calls=lambda *a, **kw: [])
    _stub_module(mods, "open_webui.utils.tool_calling", INCOMPLETE_CALL_ERROR="", add_tool_call_metadata=lambda *a, **kw: None, final_answer_payload=lambda *a, **kw: None, prepare_tool_call=lambda *a, **kw: None, recover_tool_calls=lambda *a, **kw: None, set_tool_call_metadata=lambda *a, **kw: None, split_tool_calls=lambda *a, **kw: ([], []), tool_repetition_error=lambda *a, **kw: "")
    _stub_module(mods, "open_webui.utils.tool_permissions", ToolApprovalRequired=Exception, get_tool_permissions_auto_config=lambda *a, **kw: None, requires_tool_approval=lambda *a, **kw: False, set_tool_approval_prompt=lambda *a, **kw: None)
    _stub_module(mods, "open_webui.utils.tool_search", apply_tool_search=lambda *a, **kw: None, resolve_tool_call=lambda *a, **kw: None, split_tool_call_batches=lambda *a, **kw: ([], []))
    _stub_module(mods, "open_webui.utils.tools", connect_mcp_server=_default_async, display_file=lambda *a, **kw: None, get_attached_knowledge=lambda *a, **kw: [], get_builtin_tool_spec=lambda *a, **kw: None, get_builtin_tools=lambda *a, **kw: {}, get_machine_tools=lambda *a, **kw: {}, get_tools=lambda *a, **kw: {}, get_updated_tool_function=lambda *a, **kw: None, is_file_context_enabled=lambda *a, **kw: False)

    saved = {}
    SENTINEL = object()
    for name, mod in mods.items():
        saved[name] = sys.modules.get(name, SENTINEL)
        sys.modules[name] = mod

    try:
        hdr_spec = importlib.util.spec_from_file_location("stage_a_headers", PATCHES_V0135 / "headers.py")
        hdr_mod = importlib.util.module_from_spec(hdr_spec)
        hdr_spec.loader.exec_module(hdr_mod)

        mw_spec = importlib.util.spec_from_file_location("stage_a_middleware", PATCHES_V0135 / "middleware.py")
        mw_mod = importlib.util.module_from_spec(mw_spec)
        mw_spec.loader.exec_module(mw_mod)
    finally:
        for name, orig in saved.items():
            if orig is SENTINEL:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = orig

    return hdr_mod, mw_mod, _DummyResponse


class _MockRequest:
    def __init__(self, *, metadata: dict, headers: dict, auth_type: str = "jwt"):
        self.state = SimpleNamespace(metadata=metadata, auth_type=auth_type)
        self.headers = headers
        self.cookies = {"owui_sess": "abc"}
        self.client = SimpleNamespace(host="127.0.0.1")
        self.app = SimpleNamespace(state=SimpleNamespace())


class TestStageATitleGenerationAndTaskIsolation(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.hdr_mod, cls.mw_mod, cls.DummyResponse = _load_real_v0135_modules()

    async def asyncSetUp(self):
        async def _noop(*_a, **_kw):
            return None

        mw = self.mw_mod
        mw.ChatMessages.has_queued_message = lambda *_a, **_kw: asyncio.sleep(0, result=False)
        mw.get_verified_user_by_id = lambda *_a, **_kw: asyncio.sleep(0, result=True)
        mw.Chats.get_messages_map_by_chat_id = _noop
        mw.Chats.get_chat_title_by_id = _noop
        mw.Chats.get_chat_by_id = _noop
        mw.Chats.update_chat_title_by_id = _noop
        mw.Chats.update_chat_tags_by_id = _noop
        mw.Chats.upsert_message_to_chat_by_id_and_message_id = _noop
        mw.generate_title = _noop
        mw.generate_follow_ups = _noop
        mw.generate_chat_tags = _noop
        mw.review_memory_after_turn = _noop

    def _make_user(self):
        return SimpleNamespace(id="user-1", name="Alice", email="alice@example.com", role="admin")

    async def test_headers_isolation_strips_voice_and_audio_for_tasks_only(self):
        req = _MockRequest(
            metadata={"request_id": "parent-meta-id"},
            headers={
                "x-request-id": "parent-hdr-99",
                "x-correlation-id": "corr-99",
                "user-agent": "pytest-browser",
            },
        )
        user = self._make_user()

        # Ordinary voice + native audio turn preserves voice & audio headers
        voice_headers, _ = await self.hdr_mod.get_headers_and_cookies(
            req,
            "http://gateway:8000/v1/chat/completions",
            metadata={
                "voice_mode": True,
                "voice_session_id": "vs_abc123",
                "audio_input_mode": "raw_audio",
                "audio_output_mode": "raw_audio",
            },
            user=user,
        )
        self.assertEqual(voice_headers.get("X-Voice-Mode"), "true")
        self.assertEqual(voice_headers.get("X-Voice-Session-Id"), "vs_abc123")
        self.assertEqual(voice_headers.get("X-Audio-Input-Mode"), "raw_audio")
        self.assertEqual(voice_headers.get("X-Audio-Output-Mode"), "raw_audio")
        self.assertEqual(voice_headers.get("X-Request-ID"), "vs_abc123--parent-hdr-99")

        # Background task turn NEVER forwards voice, audio, or parent request IDs
        task_headers, _ = await self.hdr_mod.get_headers_and_cookies(
            req,
            "http://gateway:8000/v1/chat/completions",
            metadata={
                "task": "title_generation",
                "voice_mode": True,
                "voice_session_id": "vs_abc123",
                "audio_input_mode": "raw_audio",
                "audio_output_mode": "raw_audio",
            },
            user=user,
        )
        self.assertEqual(task_headers.get("X-OpenWebUI-Task"), "title_generation")
        self.assertNotIn("X-Voice-Mode", task_headers)
        self.assertNotIn("X-Voice-Session-Id", task_headers)
        self.assertNotIn("X-Audio-Input-Mode", task_headers)
        self.assertNotIn("X-Audio-Output-Mode", task_headers)
        self.assertTrue(task_headers["X-Request-ID"].startswith("owui-"))
        self.assertNotIn("parent-hdr-99", task_headers["X-Request-ID"])
        self.assertNotIn("vs_abc123", task_headers["X-Request-ID"])

    async def test_precreated_chat_extracts_output_messages_runs_title_before_followups_and_isolates_metadata(self):
        mw = self.mw_mod
        hdr = self.hdr_mod
        mw.ChatMessages.has_queued_message = lambda *_a, **_kw: asyncio.sleep(0, result=False)
        mw.get_verified_user_by_id = lambda *_a, **_kw: asyncio.sleep(0, result=True)

        messages_map = {
            "u1": {
                "id": "u1",
                "parentId": None,
                "role": "user",
                "content": [
                    {"type": "input_text", "text": "Explain asyncio task groups in Python"},
                    {"type": "image_url", "image_url": {"url": "https://example.com/a.png"}},
                ],
            },
            "a1": {
                "id": "a1",
                "parentId": "u1",
                "role": "assistant",
                "model": "qwen3-omni-voice",
                "content": None,
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {"type": "output_text", "text": "Use asyncio.TaskGroup for structured concurrency."}
                        ],
                    }
                ],
            },
        }
        updated_titles = []
        emitted = []
        call_order = []
        captured_requests = {}

        async def _get_map(chat_id):
            return copy.deepcopy(messages_map)

        async def _update_title(chat_id, title, *, expected_title=None):
            updated_titles.append((chat_id, title, expected_title))
            return SimpleNamespace(id=chat_id, title=title)

        async def _emit(ev):
            emitted.append(ev)

        async def _fake_generate_title(request, form_data, user):
            call_order.append("title")
            captured_requests["title"] = (request, form_data)
            # Mutate proxy state like dispatch_chat_completion does
            request.state.bypass_filter = True
            return {
                "choices": [
                    {
                        "message": {
                            "content": '<think>Analyzing...</think>\n```json\n{"title": "Python Asyncio TaskGroup Guide"}\n```'
                        }
                    }
                ]
            }

        async def _fake_generate_follow_ups(request, form_data, user):
            call_order.append("follow_ups")
            captured_requests["follow_ups"] = (request, form_data)
            raise asyncio.CancelledError("client stopped follow-ups")

        async def _fake_generate_tags(request, form_data, user):
            call_order.append("tags")
            return {"choices": [{"message": {"content": '{"tags": ["python"]}'}}]}

        mw.Chats.get_messages_map_by_chat_id = _get_map
        mw.Chats.update_chat_title_by_id = _update_title
        mw.generate_title = _fake_generate_title
        mw.generate_follow_ups = _fake_generate_follow_ups
        mw.generate_chat_tags = _fake_generate_tags

        parent_req = _MockRequest(
            metadata={
                "chat_id": "chat-pre-1",
                "message_id": "a1",
                "session_id": "ws-1",
                "audio_output_mode": "raw_audio",
                "audio_input_mode": "raw_audio",
                "voice_session_id": "leaked-vsid",
                "features": {"native_audio_out": {"enabled": True, "format": "wav"}},
                "request_id": "parent-turn-req-1",
                "initial_output": [{"type": "message"}],
            },
            headers={
                "x-request-id": "parent-http-req-1",
                "x-audio-output-mode": "raw_audio",
                "x-audio-input-mode": "raw_audio",
                "x-voice-mode": "true",
                "x-voice-session-id": "leaked-vsid",
                "user-agent": "OpenWebUI-Test/1.0",
            },
        )
        ctx = {
            "request": parent_req,
            "form_data": {"model": "qwen3-omni-voice", "features": {"native_audio_out": {"enabled": True}}},
            "user": self._make_user(),
            "metadata": parent_req.state.metadata,
            "tasks": {
                "title_generation": True,
                "follow_up_generation": True,
                "tags_generation": True,
            },
            "event_emitter": _emit,
            "model": {"id": "qwen3-omni-voice", "owned_by": "openai"},
        }

        with self.assertRaises(asyncio.CancelledError):
            await mw.background_tasks_handler(ctx)

        # Title ran BEFORE follow_ups and persisted despite follow-up cancellation
        self.assertEqual(call_order, ["title", "follow_ups"])
        self.assertEqual(updated_titles, [("chat-pre-1", "Python Asyncio TaskGroup Guide", None)])
        self.assertIn({"type": "chat:title", "data": "Python Asyncio TaskGroup Guide"}, emitted)

        # Both user input_text and v0.13.5 assistant output_text were passed cleanly to generate_title
        title_req, title_form = captured_requests["title"]
        self.assertEqual(
            [m["content"] for m in title_form["messages"]],
            [
                "Explain asyncio task groups in Python",
                "Use asyncio.TaskGroup for structured concurrency.",
            ],
        )

        # Background request isolated metadata & headers AND left parent request untouched
        for leaked_key in (
            "audio_output_mode",
            "audio_input_mode",
            "voice_session_id",
            "features",
            "request_id",
            "initial_output",
        ):
            self.assertNotIn(leaked_key, title_req.state.metadata)
        self.assertEqual(title_req.state.metadata["session_id"], "ws-1")
        self.assertEqual(title_req.headers.get("user-agent"), "OpenWebUI-Test/1.0")
        self.assertIsNone(title_req.headers.get("x-audio-output-mode"))
        self.assertIsNone(title_req.headers.get("x-voice-mode"))
        self.assertIsNone(title_req.headers.get("x-request-id"))

        # Parent request state was never mutated by proxy overrides
        self.assertFalse(hasattr(parent_req.state, "bypass_filter"))
        self.assertEqual(parent_req.state.metadata["audio_output_mode"], "raw_audio")

        # End-to-end with headers.py: task request emits clean Gateway headers
        final_task_headers, _ = await hdr.get_headers_and_cookies(
            title_req,
            "http://gateway:8000/v1/chat/completions",
            metadata={**title_req.state.metadata, "task": "title_generation"},
            user=self._make_user(),
        )
        self.assertEqual(final_task_headers.get("X-OpenWebUI-Task"), "title_generation")
        self.assertNotIn("X-Audio-Output-Mode", final_task_headers)
        self.assertNotIn("X-Voice-Mode", final_task_headers)
        self.assertTrue(final_task_headers["X-Request-ID"].startswith("owui-"))

    async def test_followup_error_and_timeout_never_prevent_title_or_tags(self):
        mw = self.mw_mod
        messages_map = {
            "u1": {"id": "u1", "parentId": None, "role": "user", "content": "How does SQLite WAL mode work?"},
            "a1": {
                "id": "a1",
                "parentId": "u1",
                "role": "assistant",
                "model": "qwen3",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "WAL writes..." }]}],
            },
        }
        updated_titles = []
        updated_tags = []

        mw.Chats.get_messages_map_by_chat_id = lambda _cid: asyncio.sleep(0, result=copy.deepcopy(messages_map))
        mw.Chats.update_chat_title_by_id = lambda cid, t, *, expected_title=None: asyncio.sleep(
            0, result=updated_titles.append((cid, t)) or SimpleNamespace(id=cid, title=t)
        )
        mw.Chats.update_chat_tags_by_id = lambda cid, tags: asyncio.sleep(
            0, result=updated_tags.append((cid, tags)) or None
        )
        mw.generate_title = lambda *_a, **_kw: asyncio.sleep(
            0, result={"choices": [{"message": {"content": '{"title": "SQLite WAL Mode Overview"}'}}]}
        )

        async def _timeout_followups(*_a, **_kw):
            raise TimeoutError("upstream timeout")

        mw.generate_follow_ups = _timeout_followups
        mw.generate_chat_tags = lambda *_a, **_kw: asyncio.sleep(
            0, result={"choices": [{"message": {"content": '{"tags": ["sqlite", "wal"]}'}}]}
        )

        emitted = []
        parent_req = _MockRequest(metadata={"chat_id": "chat-2", "message_id": "a1"}, headers={})
        await mw.background_tasks_handler(
            {
                "request": parent_req,
                "form_data": {"model": "qwen3"},
                "user": self._make_user(),
                "metadata": parent_req.state.metadata,
                "tasks": {"title_generation": True, "follow_up_generation": True, "tags_generation": True},
                "event_emitter": lambda ev: asyncio.sleep(0, result=emitted.append(ev)),
                "model": {"id": "qwen3"},
            }
        )

        self.assertEqual(updated_titles, [("chat-2", "SQLite WAL Mode Overview")])
        self.assertEqual(updated_tags, [("chat-2", ["sqlite", "wal"])])
        self.assertIn({"type": "chat:title", "data": "SQLite WAL Mode Overview"}, emitted)
        self.assertIn({"type": "chat:tags", "data": ["sqlite", "wal"]}, emitted)

    async def test_robust_title_extraction_and_deterministic_fallback_variants(self):
        mw = self.mw_mod
        extract = mw._extract_title_from_llm_response
        self.assertEqual(
            extract({"choices": [{"message": {"content": '<think>x</think>\n{"title": "Docker Networking"}'}}]}),
            "Docker Networking",
        )
        self.assertEqual(
            extract({"choices": [{"message": {"content": '{"title": "Truncated Title Example'}}]}),
            "Truncated Title Example",
        )
        self.assertEqual(
            extract({"choices": [{"message": {"content": 'Title: "Plain Text Heading"'}}]}),
            "Plain Text Heading",
        )
        self.assertIsNone(extract({"choices": [{"message": {"content": '<think>unclosed thinking'}}]}))
        self.assertIsNone(extract({"choices": [{"message": {"content": '{"title": "New Chat"}'}}]}))
        self.assertIsNone(extract({"choices": [{"message": {"content": '{"error": "bad audio mode"}'}}]}))
        self.assertIsNone(extract({"choices": [{"message": {"content": "", "reasoning_content": "Let me think..."}}]}))
        self.assertIsNone(extract(self.DummyResponse({"error": "upstream"}, status_code=500)))

        # End-to-end handler fallback when generate_title returns JSONResponse(500) + leading system msg
        messages_map = {
            "s0": {"id": "s0", "parentId": None, "role": "system", "content": "You are a helpful assistant."},
            "u1": {"id": "u1", "parentId": "s0", "role": "user", "content": "Compare Postgres partitioning strategies"},
            "a1": {"id": "a1", "parentId": "u1", "role": "assistant", "model": "qwen3", "content": ""},
        }
        updated_titles = []
        mw.Chats.get_messages_map_by_chat_id = lambda _cid: asyncio.sleep(0, result=copy.deepcopy(messages_map))
        mw.Chats.get_chat_title_by_id = lambda _cid: asyncio.sleep(0, result="New Chat")
        mw.Chats.update_chat_title_by_id = lambda cid, t, *, expected_title=None: asyncio.sleep(
            0, result=updated_titles.append((cid, t, expected_title)) or SimpleNamespace(id=cid, title=t)
        )
        mw.generate_title = lambda *_a, **_kw: asyncio.sleep(0, result=self.DummyResponse({"error": "fail"}, status_code=500))

        parent_req = _MockRequest(metadata={"chat_id": "chat-fb", "message_id": "a1"}, headers={})
        emitted = []
        await mw.background_tasks_handler(
            {
                "request": parent_req,
                "form_data": {"model": "qwen3"},
                "user": self._make_user(),
                "metadata": parent_req.state.metadata,
                "tasks": {"title_generation": True},
                "event_emitter": lambda ev: asyncio.sleep(0, result=emitted.append(ev)),
                "model": {"id": "qwen3"},
            }
        )
        # Never picked system prompt and never left "New Chat"
        self.assertEqual(updated_titles, [("chat-fb", "Compare Postgres partitioning strategies", "New Chat")])
        self.assertIn({"type": "chat:title", "data": "Compare Postgres partitioning strategies"}, emitted)

    async def test_turn2_recovery_respects_existing_custom_title_and_recovers_new_chat(self):
        mw = self.mw_mod
        messages_map = {
            "u1": {"id": "u1", "parentId": None, "role": "user", "content": "Hi voice assistant"},
            "a1": {"id": "a1", "parentId": "u1", "role": "assistant", "model": "qwen3-omni", "output": [{"type": "message", "content": [{"type": "output_text", "text": "Hello!"}]}]},
            "u2": {"id": "u2", "parentId": "a1", "role": "user", "content": "Now explain Redis persistence in text"},
            "a2": {"id": "a2", "parentId": "u2", "role": "assistant", "model": "qwen3-omni", "output": [{"type": "message", "content": [{"type": "output_text", "text": "Redis uses RDB and AOF."}]}]},
        }
        mw.Chats.get_messages_map_by_chat_id = lambda _cid: asyncio.sleep(0, result=copy.deepcopy(messages_map))

        # 1) Turn 1 left "New Chat" -> Turn 2 recovers with expected_title="New Chat" CAS
        calls = []
        updated = []
        mw.Chats.get_chat_title_by_id = lambda _cid: asyncio.sleep(0, result="New Chat")
        mw.Chats.update_chat_title_by_id = lambda cid, t, *, expected_title=None: asyncio.sleep(
            0, result=updated.append((cid, t, expected_title)) or SimpleNamespace(id=cid, title=t)
        )
        mw.generate_title = lambda *_a, **_kw: asyncio.sleep(
            0, result=calls.append(1) or {"choices": [{"message": {"content": '{"title": "Redis Persistence Explained"}'}}]}
        )

        req = _MockRequest(metadata={"chat_id": "chat-turn2", "message_id": "a2"}, headers={})
        await mw.background_tasks_handler(
            {
                "request": req,
                "form_data": {"model": "qwen3-omni"},
                "user": self._make_user(),
                "metadata": req.state.metadata,
                "tasks": {"title_generation": True},
                "event_emitter": lambda _ev: asyncio.sleep(0),
                "model": {"id": "qwen3-omni"},
            }
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(updated, [("chat-turn2", "Redis Persistence Explained", "New Chat")])

        # 2) Chat already titled -> Turn 2+ skips without calling generate_title or overwriting
        calls.clear()
        updated.clear()
        mw.Chats.get_chat_title_by_id = lambda _cid: asyncio.sleep(0, result="User Custom Title")
        await mw.background_tasks_handler(
            {
                "request": req,
                "form_data": {"model": "qwen3-omni"},
                "user": self._make_user(),
                "metadata": req.state.metadata,
                "tasks": {"title_generation": True},
                "event_emitter": lambda _ev: asyncio.sleep(0),
                "model": {"id": "qwen3-omni"},
            }
        )
        self.assertEqual(calls, [])
        self.assertEqual(updated, [])

    async def test_voice_mode_suppression_is_preserved(self):
        mw = self.mw_mod
        calls = []
        mw.Chats.get_messages_map_by_chat_id = lambda _cid: asyncio.sleep(0, result=calls.append("map") or {})
        mw.generate_title = lambda *_a, **_kw: asyncio.sleep(0, result=calls.append("title") or {})
        mw.generate_follow_ups = lambda *_a, **_kw: asyncio.sleep(0, result=calls.append("follow") or {})

        for meta, form in (
            ({"chat_id": "c1", "message_id": "a1", "voice_mode": True}, {"model": "qwen3"}),
            ({"chat_id": "c1", "message_id": "a1", "features": {"voice": True}}, {"model": "qwen3"}),
            ({"chat_id": "c1", "message_id": "a1"}, {"model": "qwen3", "features": {"voice": True}}),
        ):
            req = _MockRequest(metadata=meta, headers={})
            await mw.background_tasks_handler(
                {
                    "request": req,
                    "form_data": form,
                    "user": self._make_user(),
                    "metadata": meta,
                    "tasks": {"title_generation": True, "follow_up_generation": True},
                    "event_emitter": lambda _ev: asyncio.sleep(0),
                    "model": {"id": "qwen3"},
                }
            )
        self.assertEqual(calls, [])

    def test_b1eqpyas_background_tasks_expression_covers_untitled_recovery(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node binary unavailable")

        b1_src = (PATCHES_V0135 / "B1EqPYAs.js").read_text(encoding="utf-8")
        marker = "background_tasks:{"
        idx = b1_src.index(marker)
        end_idx = b1_src.index("},`${gg}/api`", idx)
        bg_obj_expr = b1_src[idx + len("background_tasks:") : end_idx]

        js = f"""
const assert = require("assert");
function evalBg(opts) {{
  const N = () => opts.temp;
  const Pe = opts.chatId;
  const va = opts.userMsg;
  const Ce = opts.messages;
  const Ge = opts.assistantMsgId;
  const zn = (_c, _g) => opts.chain;
  const e = (x) => x;
  const ms = opts.branchParentId;
  const C = () => opts.chatTitle;
  const b = () => ({{ t: (s) => opts.localizedNewChat || s }});
  const c = () => opts.settings;
  return ({bg_obj_expr});
}}

// Turn 1 pre-created chat with empty client title
assert.deepStrictEqual(
  evalBg({{ temp: false, chatId: "c1", userMsg: {{ parentId: null }}, messages: {{}}, assistantMsgId: "a1", chain: [1, 2], branchParentId: null, chatTitle: "", settings: {{ title: {{ auto: true }}, autoTags: true, autoFollowUps: true }} }}),
  {{ title_generation: true, tags_generation: true, follow_up_generation: true }}
);

// Turn 2 on already-titled chat does NOT re-run title_generation
assert.deepStrictEqual(
  evalBg({{ temp: false, chatId: "c1", userMsg: {{ parentId: "a1" }}, messages: {{}}, assistantMsgId: "a2", chain: [1, 2, 3, 4], branchParentId: null, chatTitle: "Saved Title", settings: {{ title: {{ auto: true }}, autoTags: true, autoFollowUps: true }} }}),
  {{ follow_up_generation: true }}
);

// Turn 2 after voice/errored Turn 1 still stuck at "New Chat" triggers recovery while respecting settings
assert.deepStrictEqual(
  evalBg({{ temp: false, chatId: "c1", userMsg: {{ parentId: "a1" }}, messages: {{}}, assistantMsgId: "a2", chain: [1, 2, 3, 4], branchParentId: null, chatTitle: "New Chat", settings: {{ title: {{ auto: true }}, autoTags: false, autoFollowUps: true }} }}),
  {{ title_generation: true, tags_generation: false, follow_up_generation: true }}
);

// Localized "New Chat" still recovers on Turn 2
assert.deepStrictEqual(
  evalBg({{ temp: false, chatId: "c1", userMsg: {{ parentId: "a1" }}, messages: {{}}, assistantMsgId: "a2", chain: [1, 2, 3, 4], branchParentId: null, chatTitle: "Nouvelle discussion", localizedNewChat: "Nouvelle discussion", settings: {{ title: {{ auto: true }}, autoTags: true, autoFollowUps: true }} }}),
  {{ title_generation: true, tags_generation: true, follow_up_generation: true }}
);

// Auto title explicitly disabled is respected on Turn 2
assert.deepStrictEqual(
  evalBg({{ temp: false, chatId: "c1", userMsg: {{ parentId: "a1" }}, messages: {{}}, assistantMsgId: "a2", chain: [1, 2, 3, 4], branchParentId: null, chatTitle: "New Chat", settings: {{ title: {{ auto: false }}, autoTags: false, autoFollowUps: true }} }}),
  {{ title_generation: false, tags_generation: false, follow_up_generation: true }}
);

// Temporary chat omits title/tags
assert.deepStrictEqual(
  evalBg({{ temp: true, chatId: "", userMsg: {{ parentId: null }}, messages: {{}}, assistantMsgId: "a1", chain: [1, 2], branchParentId: null, chatTitle: "", settings: {{ title: {{ auto: true }}, autoTags: true, autoFollowUps: false }} }}),
  {{ follow_up_generation: false }}
);
"""
        proc = subprocess.run([node_bin, "-e", js], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, f"Node B1EqPYAs background_tasks test failed:\n{proc.stderr}\n{proc.stdout}")


if __name__ == "__main__":
    unittest.main()
