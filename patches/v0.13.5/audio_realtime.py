"""Authenticated, constrained WebSocket transport for Bridge calls."""

import asyncio
import base64
import contextlib
import hashlib
import logging
import os
import re
import sys
import time
from typing import Any, Optional
import uuid
import weakref
from urllib.parse import quote, urlencode, urlsplit, urlunsplit

import aiohttp
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPAuthorizationCredentials
from open_webui.utils.machines import machine_id_of
from open_webui.config import BYPASS_ADMIN_ACCESS_CONTROL, DEFAULT_REALTIME_CALL_PROMPT_TEMPLATE
from open_webui.env import (
    AIOHTTP_CLIENT_SESSION_SSL,
    BYPASS_MODEL_ACCESS_CONTROL,
    ENABLE_FORWARD_USER_INFO_HEADERS,
)


def _model_list_timeout_seconds() -> float:
    env_mod = sys.modules.get('open_webui.env')
    val = getattr(env_mod, 'AIOHTTP_CLIENT_TIMEOUT_MODEL_LIST', 5) if env_mod else 5
    try:
        return max(1.0, float(val))
    except (TypeError, ValueError):
        return 5.0
from open_webui.models.chats import Chats
from open_webui.models.config import Config
from open_webui.models.models import Models, ModelVoice
from open_webui.utils.access_control import has_permission
from open_webui.utils.auth import get_verified_user_by_token
from open_webui.utils.headers import get_microsoft_entra_id_access_token, include_user_info_headers
from open_webui.utils.json_codec import JSONCodec
from open_webui.utils.models import check_model_access, get_all_models
from open_webui.utils.session_pool import get_session
from open_webui.utils.voice_avatar import avatar_animation_tools

router = APIRouter()
log = logging.getLogger(__name__)

# Messages are bounded before JSON parsing. Audio appends contain at most one second.
MAX_EVENT_BYTES = 512 * 1024
CALL_STATUSES = {
    'working': 'I am working on your request.',
    'approval': 'Please review the approval or question in chat. I will wait for you there.',
    'deferred': 'Please complete the required settings or confirmation in chat, then try again.',
}

DIRECT_REALTIME_CALL_PROMPT = (
    'You are the assistant in this live voice call, speaking directly with the user. '
    'Answer questions and requests directly in brief, natural spoken sentences without internal monologue, '
    'thinking tags, markdown formatting, or unsupported tool calls. '
    'If an essential choice or detail is genuinely unclear or missing, call the ask_user tool with concise questions '
    'and crisp spoken options rather than guessing.'
)

AVATAR_CALL_INSTRUCTIONS = """
Your avatar is your visible presence in this call. Use play_animation directly for available gestures.
Treat gestures as your actions and converse naturally without narrating their implementation. Ground acknowledgments in the tool's actual result.
"""

_STT_LANG_RE = re.compile(r'^[a-z]{2,8}(?:[-_][a-z0-9]{2,8})?$')
_STT_MODEL_RE = re.compile(r'^[a-zA-Z0-9._-]{1,64}$')
_VOICE_MODEL_RE = re.compile(r'^[a-zA-Z0-9._:@/-]{1,200}$')
_TTS_ENGINE_RE = re.compile(r'^[a-zA-Z0-9_-]{1,64}$')
_TTS_VOICE_RE = re.compile(r'^[a-zA-Z0-9._:@/-]{1,128}$')

_DEFAULT_LOAD_TIMEOUT_S = 240.0
_DEFAULT_LOAD_POLL_INTERVAL_S = 0.5
_LOOP_STATE: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def _get_loop_state() -> dict:
    loop = asyncio.get_running_loop()
    state = _LOOP_STATE.get(loop)
    if state is None:
        state = {
            'prepare_lock': asyncio.Lock(),
            'inflight_loads': {},
            'active_calls': {},
        }
        _LOOP_STATE[loop] = state
    return state


def _load_timeout_seconds() -> float:
    try:
        val = float(os.environ.get('REALTIME_LOAD_TIMEOUT_SECONDS', _DEFAULT_LOAD_TIMEOUT_S))
    except (TypeError, ValueError):
        val = _DEFAULT_LOAD_TIMEOUT_S
    return min(600.0, max(1.0, val))


def _load_poll_interval_seconds() -> float:
    try:
        val = float(os.environ.get('REALTIME_LOAD_POLL_INTERVAL_SECONDS', _DEFAULT_LOAD_POLL_INTERVAL_S))
    except (TypeError, ValueError):
        val = _DEFAULT_LOAD_POLL_INTERVAL_S
    return min(5.0, max(0.05, val))


class RealtimePreparationError(Exception):
    """Structured error raised during Gateway availability/readiness preparation."""

    def __init__(self, code: str, message: str, status_code: int = 503, model: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.model = model

ASK_USER_REALTIME_TOOL = {
    'type': 'function',
    'name': 'ask_user',
    'description': (
        'Ask the user 1 to 3 concise clarifying questions with crisp options that can be answered by voice.'
    ),
    'parameters': {
        'type': 'object',
        'properties': {
            'questions': {
                'type': 'array',
                'minItems': 1,
                'maxItems': 3,
                'items': {
                    'type': 'object',
                    'properties': {
                        'id': {'type': 'string'},
                        'header': {'type': 'string'},
                        'question': {'type': 'string'},
                        'options': {
                            'type': 'array',
                            'items': {
                                'type': 'object',
                                'properties': {
                                    'label': {'type': 'string'},
                                    'description': {'type': 'string'},
                                },
                                'required': ['label'],
                            },
                        },
                        'allow_other': {'type': 'boolean'},
                    },
                    'required': ['question'],
                },
            },
            'allow_other': {'type': 'boolean'},
            'timeout_ms': {'type': 'integer'},
        },
        'required': ['questions'],
    },
}


RECOVERABLE_PROVIDER_ERROR_CODES = {
    'response_cancel_not_active',
    'stt_timeout',
    'stt_transcription_failed',
    'transcription_failed',
    'transcription_timeout',
    'transcription_queue_full',
}

class CallProtocol:
    """Connection-local IDs and the client command allowlist; never forwards arbitrary session settings."""

    def __init__(self, gestures=(), enable_ask_user=False, transcription_model=None, audio_output_mode=None):
        self.gesture_names = {gesture.name for gesture in gestures}
        self.animation_tools = avatar_animation_tools(gestures) if gestures else []
        self.enable_ask_user = bool(enable_ask_user)
        self.transcription_model = transcription_model or 'whisper-1'
        self.audio_output_mode = (
            audio_output_mode if audio_output_mode in {'raw_audio', 'tts_pipeline'} else None
        )
        self.animation_calls = {}
        self.animation_seen = set()
        self.animation_responses = set()
        self.ask_user_calls = set()
        self.pending_ask_user_call_id = None
        self.response_metadata = {}
        self.finished_responses = set()
        self.transcripts = set()
        self.requested = set()
        self.functions = set()
        self.results = {}
        self.audio = {}
        self.responses = set()
        self.context_revision = 0
        self.synced_prefix_items = []  # [(prefix_item_id, role, content), ...]

    def observe(self, event):
        kind = event.get('type')
        if kind in {
            'conversation.item.input_audio_transcription.completed',
            'conversation.item.input_audio_transcription.failed',
        }:
            if kind.endswith('.completed') and event.get('transcript', '').strip():
                self.transcripts.add(event['item_id'])
            else:
                # Rejected turns must leave the provider's history as well as the chat.
                return {'type': 'conversation.item.delete', 'item_id': event['item_id']}
        elif kind == 'response.created':
            self.responses.add(event['response']['id'])
            self.response_metadata[event['response']['id']] = event['response'].get('metadata') or {}
        elif kind == 'response.done':
            self.finished_responses.add(event['response']['id'])
        elif kind == 'ask_user.requested':
            if isinstance(event.get('call_id'), str):
                self.ask_user_calls.add(event['call_id'])
                self.pending_ask_user_call_id = event['call_id']
        elif kind in {'ask_user.resolved', 'ask_user.cancelled'}:
            if event.get('call_id') == self.pending_ask_user_call_id:
                self.pending_ask_user_call_id = None
        elif kind == 'response.output_item.done':
            item = event.get('item', {})
            if item.get('type') == 'function_call' and item.get('status') == 'completed':
                if item.get('name') == 'ask_user' and isinstance(item.get('call_id'), str):
                    self.ask_user_calls.add(item['call_id'])
                    self.pending_ask_user_call_id = item['call_id']
                    return
                elif item.get('name') == 'play_animation':
                    if item['call_id'] in self.animation_seen:
                        return
                    if len(self.animation_seen) >= 4096:
                        raise ValueError('Call limit reached. Start a new call.')
                    try:
                        args = JSONCodec.loads(item.get('arguments', ''))
                        valid = isinstance(args, dict) and set(args) == {'name'} and args['name'] in self.gesture_names
                    except (ValueError, TypeError):
                        valid = False
                    event['animation_valid'] = bool(valid)
                    self.animation_seen.add(item['call_id'])
                    self.animation_calls[item['call_id']] = (event['response_id'], valid)
                    self.animation_responses.add(event['response_id'])
                    return
                if item.get('name') != 'generate_chat_completion':
                    raise ValueError('Unexpected voice function')
                args = JSONCodec.loads(item.get('arguments', ''))
                if not isinstance(args, dict) or set(args) != {'request'} or not isinstance(args['request'], str):
                    raise ValueError('Invalid voice function arguments')
                if not 0 < len(args['request'].strip()) <= 32000:
                    raise ValueError('Invalid voice function request')
                self.functions.add(item['call_id'])
        elif kind == 'response.output_audio.delta':
            key = (event['item_id'], event['content_index'])
            pcm = base64.b64decode(event['delta'], validate=True)
            if len(pcm) % 2:
                raise ValueError('Invalid provider PCM')
            self.audio[key] = self.audio.get(key, 0) + len(pcm) // 2
        if max(len(self.transcripts), len(self.responses), len(self.audio), len(self.functions)) > 4096:
            raise ValueError('Call limit reached. Start a new call.')

    def command(self, event):
        if not isinstance(event, dict):
            raise ValueError('Invalid call command')
        kind = event.get('type')
        if kind == 'input_audio_buffer.append' and set(event) == {'type', 'audio'}:
            pcm = base64.b64decode(event['audio'], validate=True)
            if not pcm or len(pcm) > 48000 or len(pcm) % 2:
                raise ValueError('Invalid microphone audio')
            return event
        if kind in {'input_audio_buffer.commit', 'input_audio_buffer.clear'} and set(event) == {'type'}:
            return event
        if kind == 'response.cancel' and set(event) == {'type', 'response_id'}:
            if event['response_id'] not in self.responses:
                raise ValueError('Unknown response')
            return event
        if kind == 'conversation.item.truncate' and set(event) == {'type', 'item_id', 'content_index', 'audio_end_ms'}:
            samples = self.audio.get((event['item_id'], event['content_index']))
            end = event['audio_end_ms']
            if samples is None or type(end) is not int or not 0 <= end <= samples * 1000 // 24000:
                raise ValueError('Invalid playback position')
            return event
        if kind == 'bridge.context' and set(event) == {'type', 'messages'}:
            messages = event['messages']
            if not isinstance(messages, list) or len(messages) > 100:
                raise ValueError('Invalid call history')
            size = 0
            canonical_prefix = []
            for idx, message in enumerate(messages):
                if (
                    not isinstance(message, dict)
                    or not {'role', 'content'}.issubset(message)
                    or not set(message).issubset({'id', 'role', 'content'})
                ):
                    raise ValueError('Invalid history message')
                role, content = message['role'], message['content']
                if role not in {'user', 'assistant'} or not isinstance(content, str) or len(content) > 32000:
                    raise ValueError('Invalid history message')
                clean_content = content.strip()
                if not clean_content:
                    continue
                size += len(clean_content)
                digest = hashlib.sha256(f'{idx}:{role}:{clean_content}'.encode('utf-8')).hexdigest()[:8]
                canonical_prefix.append((f'prefix_{idx}_{digest}', role, clean_content))
            if size > 64000:
                raise ValueError('Call history is too large')
            if canonical_prefix == self.synced_prefix_items:
                return []
            items = [
                {'type': 'conversation.item.delete', 'item_id': old_id}
                for old_id, _old_role, _old_content in self.synced_prefix_items
                if old_id not in {pid for pid, _, _ in canonical_prefix}
            ]
            existing_ids = {old_id for old_id, _, _ in self.synced_prefix_items}
            for prefix_id, role, clean_content in canonical_prefix:
                if prefix_id in existing_ids:
                    continue
                items.append(
                    {
                        'type': 'conversation.item.create',
                        'item': {
                            'id': prefix_id,
                            'type': 'message',
                            'role': role,
                            'content': [{'type': 'input_text', 'text': clean_content}],
                        },
                    }
                )
            self.synced_prefix_items = canonical_prefix
            self.context_revision += 1
            return items
        def _norm_lang_code(raw_val: object, err_msg: str) -> str:
            raw = str(raw_val or '').strip().lower()
            if not raw or raw in {'auto', 'detect', 'automatic'}:
                return 'auto'
            if _STT_LANG_RE.fullmatch(raw):
                return raw
            raise ValueError(err_msg)

        if kind == 'bridge.stt_language' and set(event) <= {'type', 'language', 'enforce'}:
            stt_lang = _norm_lang_code(event.get('language'), 'Invalid STT language code')
            tx = {'model': self.transcription_model, 'language': stt_lang}
            if 'enforce' in event:
                tx['enforce'] = bool(event.get('enforce')) and stt_lang != 'auto'
            return {
                'type': 'session.update',
                'session': {'audio': {'input': {'transcription': tx}}},
            }
        if kind == 'bridge.stt_model' and set(event) <= {'type', 'stt_model'}:
            raw_model = str(event.get('stt_model') or '').strip()
            if not raw_model:
                self.transcription_model = 'whisper-1'
                tx_model = 'whisper-1'
            elif _STT_MODEL_RE.fullmatch(raw_model):
                self.transcription_model = raw_model
                tx_model = raw_model
            else:
                raise ValueError('Invalid STT model')
            return {
                'type': 'session.update',
                'session': {'audio': {'input': {'transcription': {'model': tx_model}}}},
            }
        if (
            (kind == 'bridge.tts_language' and set(event) <= {'type', 'language', 'enforce'})
            or (
                kind == 'bridge.tts_config'
                and set(event) <= {'type', 'tts_preset', 'tts_engine', 'tts_voice', 'language', 'enforce', 'tts_speed', 'tts_pitch'}
            )
        ):
            out_cfg = {}
            if kind == 'bridge.tts_config':
                if 'tts_preset' in event:
                    p_val = str(event.get('tts_preset') or '').strip()
                    if not p_val or p_val.lower() in {'auto', 'default'}:
                        out_cfg['preset'] = 'auto'
                    elif _VOICE_MODEL_RE.fullmatch(p_val):
                        out_cfg['preset'] = p_val
                    else:
                        raise ValueError('Invalid TTS preset')
                if 'tts_engine' in event:
                    e_val = str(event.get('tts_engine') or '').strip().lower()
                    if not e_val or e_val in {'auto', 'default'}:
                        out_cfg['engine'] = 'auto'
                    elif _TTS_ENGINE_RE.fullmatch(e_val):
                        out_cfg['engine'] = e_val
                    else:
                        raise ValueError('Invalid TTS engine')
                if 'tts_voice' in event:
                    v_raw = event.get('tts_voice')
                    v_val = str(v_raw or '').strip() if v_raw is not None else ''
                    if not v_val or v_val.lower() in {'auto', 'default'}:
                        out_cfg['voice'] = 'auto'
                    elif _TTS_VOICE_RE.fullmatch(v_val):
                        out_cfg['voice'] = v_val
                    else:
                        raise ValueError('Invalid TTS voice')
                if 'tts_speed' in event:
                    sp_raw = event.get('tts_speed')
                    if sp_raw is None or (isinstance(sp_raw, str) and sp_raw.strip().lower() in {'', 'auto', 'default'}):
                        out_cfg['speed'] = 'auto'
                    else:
                        if isinstance(sp_raw, bool):
                            raise ValueError('Invalid TTS speed')
                        try:
                            sp_val = float(sp_raw)
                        except (TypeError, ValueError):
                            raise ValueError('Invalid TTS speed')
                        if not (0.25 <= sp_val <= 4.0):
                            raise ValueError('Invalid TTS speed')
                        out_cfg['speed'] = round(sp_val, 3)
                if 'tts_pitch' in event:
                    pt_raw = event.get('tts_pitch')
                    if pt_raw is None or (isinstance(pt_raw, str) and pt_raw.strip().lower() in {'', 'auto', 'default'}):
                        out_cfg['pitch'] = 'auto'
                    else:
                        if isinstance(pt_raw, bool):
                            raise ValueError('Invalid TTS pitch')
                        try:
                            pt_val = float(pt_raw)
                        except (TypeError, ValueError):
                            raise ValueError('Invalid TTS pitch')
                        if not (0.5 <= pt_val <= 2.0):
                            raise ValueError('Invalid TTS pitch')
                        out_cfg['pitch'] = round(pt_val, 3)
            if kind == 'bridge.tts_language' or 'language' in event:
                out_cfg['language'] = _norm_lang_code(event.get('language'), 'Invalid TTS language code')
            if 'enforce' in event and self.audio_output_mode != 'raw_audio':
                out_cfg['enforce'] = bool(event.get('enforce')) and out_cfg.get('language') != 'auto'
            if self.audio_output_mode == 'raw_audio':
                for ext_k in ('preset', 'engine', 'speed', 'pitch', 'enforce'):
                    out_cfg.pop(ext_k, None)
            if not out_cfg:
                return []
            return {
                'type': 'session.update',
                'session': {'audio': {'output': out_cfg}},
            }
        if kind == 'bridge.native_audio_config' and set(event) <= {'type', 'voice', 'native_voice', 'language', 'format'}:
            nat_out_cfg = {}
            raw_v_key = 'native_voice' if 'native_voice' in event else ('voice' if 'voice' in event else None)
            if raw_v_key is not None:
                v_raw = event.get(raw_v_key)
                v_val = str(v_raw or '').strip() if v_raw is not None else ''
                if not v_val or v_val.lower() in {'auto', 'default'}:
                    nat_out_cfg['voice'] = 'default'
                elif _TTS_VOICE_RE.fullmatch(v_val):
                    nat_out_cfg['voice'] = v_val
                else:
                    raise ValueError('Invalid native audio voice')
            if 'language' in event:
                nat_out_cfg['language'] = _norm_lang_code(event.get('language'), 'Invalid native audio language code')
            if 'format' in event:
                fmt_val = str(event.get('format') or '').strip().lower()
                if fmt_val in {'wav', 'mp3', 'opus', 'flac', 'aac', 'pcm', 'pcm16'}:
                    nat_out_cfg['format'] = fmt_val
            if not nat_out_cfg:
                return []
            return {
                'type': 'session.update',
                'session': {'audio': {'output': nat_out_cfg}},
            }
        if kind == 'bridge.audio_input_mode' and set(event) <= {'type', 'mode'}:
            raw_mode = str(event.get('mode') or '').strip().lower()
            if raw_mode not in {'raw_audio', 'transcript_only'}:
                raise ValueError('Invalid audio input mode')
            return {
                'type': 'session.update',
                'session': {'audio': {'input': {'mode': raw_mode}}},
            }
        if kind == 'bridge.audio_output_mode' and set(event) <= {'type', 'mode'}:
            raw_mode = str(event.get('mode') or '').strip().lower()
            if raw_mode not in {'raw_audio', 'tts_pipeline'}:
                raise ValueError('Invalid audio output mode')
            self.audio_output_mode = raw_mode
            return {
                'type': 'session.update',
                'session': {'audio': {'output': {'mode': raw_mode}}},
            }
        if kind == 'bridge.ask_user.submit' and set(event) == {'type', 'call_id', 'status', 'answers'}:
            call_id = event.get('call_id')
            if not isinstance(call_id, str) or call_id not in self.ask_user_calls:
                raise ValueError('Unknown ask_user call')
            if event['status'] not in {'answered', 'cancelled'} or not isinstance(event['answers'], dict):
                raise ValueError('Invalid ask_user payload')
            return [
                {
                    'type': 'conversation.item.create',
                    'item': {
                        'type': 'function_call_output',
                        'call_id': call_id,
                        'output': JSONCodec.dumps({'status': event['status'], 'answers': event['answers']}),
                    },
                },
                {'type': 'response.create', 'response': {'metadata': {'ask_user_call_id': call_id}}},
            ]
        if kind == 'bridge.ask_user.cancel' and set(event) == {'type', 'call_id'}:
            call_id = event.get('call_id')
            if not isinstance(call_id, str) or call_id not in self.ask_user_calls:
                raise ValueError('Unknown ask_user call')
            return {'type': 'ask_user.cancel', 'call_id': call_id}
        if kind == 'bridge.animation.result' and set(event) == {'type', 'call_id', 'status'}:
            pending = self.animation_calls.pop(event['call_id'], None)
            if pending is None or event['status'] not in {'started', 'busy', 'unavailable', 'cancelled'}:
                raise ValueError('Invalid animation result')
            status = event['status'] if pending[1] else 'unavailable'
            return {
                'type': 'conversation.item.create',
                'item': {
                    'type': 'function_call_output',
                    'call_id': event['call_id'],
                    'output': JSONCodec.dumps(
                        {
                            'status': status,
                            'effect': {
                                'started': 'The requested gesture has started and is visible to the user.',
                                'busy': (
                                    'An earlier gesture is still being performed. This additional request was skipped '
                                    'to avoid overlap. This is not a playback failure and does not cancel the earlier gesture.'
                                ),
                                'unavailable': (
                                    'This request could not start. This result does not change the outcome '
                                    'of any earlier gesture that already started.'
                                ),
                                'cancelled': 'This request was skipped because its response was interrupted.',
                            }[status],
                        }
                    ),
                },
            }
        if kind == 'bridge.animation.respond' and set(event) == {'type', 'response_id'}:
            response_id = event['response_id']
            if (
                response_id not in self.animation_responses
                or response_id not in self.finished_responses
                or any(p[0] == response_id for p in self.animation_calls.values())
            ):
                raise ValueError('Animation response is not ready')
            self.animation_responses.remove(response_id)
            metadata = {
                k: v
                for k, v in self.response_metadata.get(response_id, {}).items()
                if k in {'input_item_id', 'call_id'}
            }
            # A gesture cannot cause a chain of gesture-only replies.
            return {
                'type': 'response.create',
                'response': {
                    'metadata': metadata,
                    'tools': [],
                    'tool_choice': 'none',
                },
            }
        if kind == 'bridge.result' and set(event) == {'type', 'call_id', 'status', 'answer'}:
            if event['call_id'] not in self.functions:
                raise ValueError('Unknown or resolved function call')
            if event['status'] not in {'completed', 'failed', 'cancelled', 'deferred'}:
                raise ValueError('Invalid function result')
            if not isinstance(event['answer'], str) or len(event['answer']) > 100000:
                raise ValueError('Invalid function answer')
            self.functions.remove(event['call_id'])
            self.results[event['call_id']] = event['status']
            return {
                'type': 'conversation.item.create',
                'item': {
                    'type': 'function_call_output',
                    'call_id': event['call_id'],
                    'output': JSONCodec.dumps({'status': event['status'], 'answer': event['answer']}),
                },
            }
        if kind == 'bridge.respond':
            if set(event) == {'type', 'item_id'}:
                item_id = event['item_id']
                if item_id not in self.transcripts or item_id in self.requested:
                    raise ValueError('Unknown or already answered input')
                self.requested.add(item_id)
                resp_meta = {'input_item_id': item_id}
                if self.pending_ask_user_call_id:
                    resp_meta['ask_user_call_id'] = self.pending_ask_user_call_id
                return {'type': 'response.create', 'response': {'metadata': resp_meta}}
            if set(event) == {'type', 'call_id'}:
                # Results can be spoken once; the client cannot inject response instructions.
                call_id = event['call_id']
                if call_id in self.functions or f'result:{call_id}' not in self.requested:
                    raise ValueError('Function result is not ready')
                self.requested.remove(f'result:{call_id}')
                failed = self.results.pop(call_id) == 'failed'
                return {
                    'type': 'response.create',
                    'response': {
                        'tools': [] if failed else self.animation_tools,
                        'tool_choice': 'auto' if self.animation_tools and not failed else 'none',
                        **(
                            {
                                'instructions': (
                                    'Briefly tell the user the request failed, in their language. No retry is running. '
                                    'Tell them they can ask you to retry, then stop. Do not claim work is continuing '
                                    'or invent a cause.'
                                )
                            }
                            if failed
                            else {}
                        ),
                        'metadata': {'call_id': call_id},
                    },
                }
        if kind == 'bridge.status' and set(event) == {'type', 'status'} and event['status'] in CALL_STATUSES:
            return {
                'type': 'response.create',
                'response': {
                    'conversation': 'none',
                    'input': [],
                    'tools': [],
                    'tool_choice': 'none',
                    'instructions': f"Say this briefly in the user's language: {CALL_STATUSES[event['status']]}",
                    'metadata': {'status': event['status']},
                },
            }
        raise ValueError('Unsupported call command')


def _is_custom_gateway_url(base_url: str) -> bool:
    clean = (base_url or '').strip().rstrip('/')
    return bool(clean and not clean.startswith('https://api.openai.com'))


def _build_gateway_headers(
    api_key: str,
    provider: str = 'openai',
    request_id: Optional[str] = None,
) -> dict[str, str]:
    headers: dict[str, str] = {}
    if api_key:
        headers['api-key' if provider == 'azure' else 'Authorization'] = (
            api_key if provider == 'azure' else f'Bearer {api_key}'
        )
    if request_id:
        headers['X-Request-ID'] = request_id
    return headers


def _http_to_ws_url(base_url: str, path_suffix: str, query_params: dict[str, str]) -> str:
    url = urlsplit(base_url)
    valid_url = (
        url.scheme in {'http', 'https'}
        and url.hostname
        and not (url.username or url.password or url.query or url.fragment)
    )
    if valid_url:
        try:
            url.port
        except ValueError:
            valid_url = False
    if not valid_url:
        raise ValueError('Invalid Realtime provider URL')
    return urlunsplit(
        (
            'wss' if url.scheme == 'https' else 'ws',
            url.netloc,
            url.path.rstrip('/') + path_suffix,
            urlencode(query_params),
            '',
        )
    )


async def _resolve_gateway_http_config(config: Optional[dict] = None) -> dict[str, str]:
    if config is None:
        config = await Config.get_many(
            'audio.realtime.provider',
            'audio.realtime.auth_type',
            'audio.realtime.openai.api_base_url',
            'audio.realtime.openai.api_key',
            'audio.realtime.model',
            'audio.stt.openai.api_base_url',
            'audio.stt.openai.api_key',
            'audio.tts.openai.api_base_url',
            'audio.tts.openai.api_key',
        )
    base_url = (
        (config.get('audio.realtime.openai.api_base_url') or '')
        or (config.get('audio.stt.openai.api_base_url') or '')
        or (config.get('audio.tts.openai.api_base_url') or '')
    ).strip().rstrip('/')
    api_key = (
        (config.get('audio.realtime.openai.api_key') or '')
        or (config.get('audio.stt.openai.api_key') or '')
        or (config.get('audio.tts.openai.api_key') or '')
    ).strip()
    return {
        'base_url': base_url,
        'api_key': api_key,
        'provider': str(config.get('audio.realtime.provider') or 'openai').strip().lower(),
        'configured_model': str(config.get('audio.realtime.model') or '').strip(),
    }


async def _resolve_shared_gateway_http_config(request: Optional[Any] = None, config: Optional[dict] = None) -> dict[str, str]:
    gw = await _resolve_gateway_http_config(config)
    if gw['base_url']:
        return gw
    if request is not None:
        try:
            app_cfg = getattr(getattr(request, 'app', None), 'state', None)
            cfg_obj = getattr(app_cfg, 'config', None)
            urls = list(getattr(cfg_obj, 'OPENAI_API_BASE_URLS', None) or [])
            keys = list(getattr(cfg_obj, 'OPENAI_API_KEYS', None) or [])
            for idx, u in enumerate(urls):
                clean_u = str(u or '').strip().rstrip('/')
                if clean_u:
                    k = str(keys[idx] or '').strip() if idx < len(keys) else ''
                    return {**gw, 'base_url': clean_u, 'api_key': k or gw['api_key']}
        except Exception:
            pass
    env_url = os.environ.get('OPENAI_API_BASE_URL', '').strip().rstrip('/')
    env_key = os.environ.get('OPENAI_API_KEY', '').strip()
    if env_url:
        return {**gw, 'base_url': env_url, 'api_key': gw['api_key'] or env_key}
    return gw


def _match_openwebui_model_to_gateway_id(ow_id: str, gw_id: str, *, owned_by: str = '') -> bool:
    ow_low = str(ow_id or '').strip().lower()
    gw_low = str(gw_id or '').strip().lower()
    if not ow_low or not gw_low:
        return False
    if ow_low.startswith('agent:') or str(owned_by or '').strip().lower() == 'machine':
        return False
    return ow_low == gw_low or ow_low.endswith(f'.{gw_low}') or ow_low.endswith(f'/{gw_low}')


def _preset_base_model_id(row: dict) -> str:
    info = row.get('info') if isinstance(row.get('info'), dict) else {}
    base_id = row.get('base_model_id') or (info.get('base_model_id') if isinstance(info, dict) else None)
    return str(base_id or '').strip()


def _is_hidden_model_row(row: dict) -> bool:
    info = row.get('info') if isinstance(row.get('info'), dict) else {}
    meta = info.get('meta') if isinstance(info, dict) and isinstance(info.get('meta'), dict) else {}
    return bool(meta.get('hidden'))


async def _resolve_user_voice_model_access(request: Any, user: Any) -> Optional[dict]:
    """Resolve Open WebUI's active + RBAC-filtered models for `user`, matching `/api/models`."""
    if user is None or request is None:
        return None
    ow_models_mod = sys.modules.get('open_webui.utils.models')
    get_all_fn = getattr(ow_models_mod, 'get_all_models', None) or get_all_models
    get_filtered_fn = getattr(ow_models_mod, 'get_filtered_models', None)
    if get_filtered_fn is None:
        try:
            from open_webui.utils.models import get_filtered_models as _gfm
            get_filtered_fn = _gfm
        except Exception:
            get_filtered_fn = None

    all_models = await get_all_fn(request, refresh=False, user=user)
    non_filter = [
        m
        for m in (all_models or [])
        if isinstance(m, dict)
        and m.get('id')
        and not (
            'pipeline' in m
            and isinstance(m.get('pipeline'), dict)
            and m['pipeline'].get('type') == 'filter'
        )
    ]
    deduped = list({m['id']: m for m in non_filter}.values())
    filtered = await get_filtered_fn(deduped, user) if callable(get_filtered_fn) else deduped
    access_rows = [m for m in (filtered or []) if isinstance(m, dict) and m.get('id')]
    visible_rows = [m for m in access_rows if not _is_hidden_model_row(m)]
    return {
        'user': user,
        'access_rows': access_rows,
        'visible_rows': visible_rows,
    }


def _resolve_gateway_id_in_user_rows(
    selector: str,
    rows: list[dict],
    access_rows: list[dict],
    user: Any = None,
) -> Optional[str]:
    """Return canonical gateway model ID if `selector` is accessible/visible inside `rows`."""
    want = str(selector or '').strip()
    if not want:
        return None
    is_admin_bypass = bool(
        BYPASS_MODEL_ACCESS_CONTROL
        or (str(getattr(user, 'role', '') or '').lower() == 'admin' and BYPASS_ADMIN_ACCESS_CONTROL)
    )
    # 1. Direct match on row id or provider-prefixed row id
    for row in rows:
        ow_id = str(row.get('id') or '').strip()
        owned_by = str(row.get('owned_by') or '')
        if _match_openwebui_model_to_gateway_id(ow_id, want, owned_by=owned_by):
            base_id = _preset_base_model_id(row)
            if not base_id or is_admin_bypass or any(
                _match_openwebui_model_to_gateway_id(str(ar.get('id') or ''), base_id, owned_by=str(ar.get('owned_by') or ''))
                for ar in access_rows
            ):
                return base_id or want
    # 2. Custom preset row whose base_model_id matches `want` (only when base model is also accessible)
    for row in rows:
        base_id = _preset_base_model_id(row)
        if not base_id:
            continue
        if _match_openwebui_model_to_gateway_id(base_id, want):
            if is_admin_bypass or any(
                _match_openwebui_model_to_gateway_id(str(ar.get('id') or ''), base_id, owned_by=str(ar.get('owned_by') or ''))
                for ar in access_rows
            ):
                return want
    # 3. Caller passed a custom preset ID -> map to its base_model_id if accessible
    want_low = want.lower()
    for row in rows:
        ow_id = str(row.get('id') or '').strip()
        if ow_id.lower() != want_low:
            continue
        base_id = _preset_base_model_id(row)
        if not base_id:
            return want
        if is_admin_bypass or any(
            _match_openwebui_model_to_gateway_id(str(ar.get('id') or ''), base_id, owned_by=str(ar.get('owned_by') or ''))
            for ar in access_rows
        ):
            return base_id
    return None


def _apply_user_access_to_readiness_payload(
    data: dict,
    access: dict,
    *,
    requested_model: Optional[str] = None,
) -> dict:
    user = access.get('user')
    access_rows = access.get('access_rows') or []
    visible_rows = access.get('visible_rows') or []

    raw_eligible = data.get('eligible_models')
    filtered_eligible = []
    if isinstance(raw_eligible, list):
        for item in raw_eligible:
            if not isinstance(item, dict):
                continue
            eid = str(item.get('id') or '').strip()
            if eid and _resolve_gateway_id_in_user_rows(eid, visible_rows, access_rows, user=user):
                filtered_eligible.append(item)
    data['eligible_models'] = filtered_eligible
    visible_ids_low = {str(item.get('id') or '').strip().lower() for item in filtered_eligible}

    raw_active = str(data.get('active_model') or '').strip()
    active_access_ok = bool(
        raw_active and _resolve_gateway_id_in_user_rows(raw_active, access_rows, access_rows, user=user)
    )
    active_visible_ok = bool(raw_active and raw_active.lower() in visible_ids_low)
    if raw_active and not active_access_ok:
        data['active_model'] = None
        data['resident'] = {
            'model': None,
            'canonical_model': None,
            'engine': None,
            'is_eligible_text_llm': False,
        }

    raw_transition = str(data.get('transition_target_model') or '').strip()
    if raw_transition and not _resolve_gateway_id_in_user_rows(raw_transition, access_rows, access_rows, user=user):
        data['transition_target_model'] = None

    req_clean = str(requested_model or '').strip()
    req_access_ok = True
    if req_clean:
        req_access_ok = bool(
            _resolve_gateway_id_in_user_rows(req_clean, access_rows, access_rows, user=user)
        )
        if not req_access_ok:
            data['selected_model'] = None
            data['ready'] = False
            data['loading'] = False
            data['switch_required'] = False
            data['load_required'] = False
            data['status'] = 'model_access_denied'
            data['progress'] = {
                'stage': 'forbidden',
                'message': 'You do not have access to the selected model.',
            }
            return data

    cur_sel = str(data.get('selected_model') or '').strip()
    if cur_sel and not _resolve_gateway_id_in_user_rows(cur_sel, access_rows, access_rows, user=user):
        data['selected_model'] = None

    if not filtered_eligible:
        data['ready'] = False
        data['loading'] = False
        data['selected_model'] = None
        data['switch_required'] = False
        data['load_required'] = False
        data['status'] = 'no_accessible_models'
        data['progress'] = {
            'stage': 'unavailable',
            'message': 'No voice-eligible models are available to your account.',
        }
    elif raw_active and not active_visible_ok and not (
        req_clean and req_access_ok and req_clean.lower() == raw_active.lower()
    ):
        data['ready'] = False
        if not data.get('transition_target_model'):
            data['loading'] = False
        data['switch_required'] = True
        data['load_required'] = True
        data['status'] = 'selection_required'
        data['progress'] = {
            'stage': 'selection_required',
            'message': 'Select a model and click Start',
        }
    return data


async def fetch_shared_voice_llm_readiness(
    *,
    model: Optional[str] = None,
    mode: str = 'standard',
    voice_model_id: Optional[str] = None,
    request: Optional[Any] = None,
    config: Optional[dict] = None,
    request_id: Optional[str] = None,
    user: Optional[Any] = None,
) -> dict:
    gw = await _resolve_shared_gateway_http_config(request=request, config=config)
    base_url = gw['base_url']
    if not base_url:
        return {
            'llm_selection_supported': False,
            'mode': mode,
            'ready': False,
            'loading': False,
            'status': 'unavailable',
            'eligible_models': [],
            'selected_model': model,
            'active_model': None,
            'resident': {'model': None, 'canonical_model': None, 'engine': None, 'is_eligible_text_llm': False},
            'error': {'message': 'Gateway API base URL is not configured.', 'code': 'gateway_unconfigured', 'status_code': 503},
        }
    if base_url.lower().startswith(('https://api.openai.com', 'http://api.openai.com')):
        return {'_legacy_gateway': True, 'llm_selection_supported': False, 'mode': mode, 'ready': True, 'eligible_models': []}
    access = await _resolve_user_voice_model_access(request, user)
    headers: dict[str, str] = {}
    if gw['api_key']:
        headers['Authorization'] = f"Bearer {gw['api_key']}"
    if request_id:
        headers['X-Request-ID'] = request_id
    query_parts = [('mode', (mode or 'standard').strip().lower())]
    if model and str(model).strip():
        query_parts.append(('model', str(model).strip()))
    if voice_model_id and str(voice_model_id).strip():
        query_parts.append(('voice_model_id', str(voice_model_id).strip()))
    url = f"{base_url}/audio/voice/readiness?{urlencode(query_parts)}"
    session = await get_session()
    try:
        async with asyncio.timeout(10):
            async with session.get(url, headers=headers, ssl=AIOHTTP_CLIENT_SESSION_SSL) as resp:
                if resp.status in (404, 405, 501):
                    return {'_legacy_gateway': True, 'llm_selection_supported': False, 'mode': mode, 'ready': True, 'eligible_models': []}
                data = await resp.json()
                if isinstance(data, dict):
                    if 'status' not in data and 'eligible_models' not in data:
                        return {'_legacy_gateway': True, 'llm_selection_supported': False, 'mode': mode, 'ready': True, 'eligible_models': []}
                    data.setdefault('llm_selection_supported', True)
                    if access is not None:
                        _apply_user_access_to_readiness_payload(data, access, requested_model=model)
                    return data
                return {
                    'mode': mode,
                    'ready': False,
                    'status': 'unavailable',
                    'eligible_models': [],
                    'error': {'message': f'Gateway returned HTTP {resp.status}', 'code': 'gateway_error', 'status_code': resp.status},
                }
    except Exception as exc:
        return {
            'mode': mode,
            'ready': False,
            'loading': False,
            'status': 'unavailable',
            'eligible_models': [],
            'selected_model': model,
            'active_model': None,
            'resident': {'model': None, 'canonical_model': None, 'engine': None, 'is_eligible_text_llm': False},
            'error': {'message': f'Unable to reach AI Gateway readiness endpoint: {exc}', 'code': 'gateway_unreachable', 'status_code': 502},
        }


async def prepare_shared_voice_llm(
    *,
    model: Optional[str] = None,
    mode: str = 'standard',
    voice_model_id: Optional[str] = None,
    tts_vram: Optional[bool] = None,
    stt_vram: Optional[bool] = None,
    session_id: Optional[str] = None,
    client_id: Optional[str] = None,
    action: Optional[str] = None,
    tts_engine: Optional[str] = None,
    tts_variant: Optional[str] = None,
    stt_model: Optional[str] = None,
    request: Optional[Any] = None,
    config: Optional[dict] = None,
    request_id: Optional[str] = None,
    user: Optional[Any] = None,
) -> tuple[int, dict]:
    gw = await _resolve_shared_gateway_http_config(request=request, config=config)
    base_url = gw['base_url']
    if not base_url:
        return 503, {
            'mode': mode,
            'ready': False,
            'loading': False,
            'status': 'unavailable',
            'error': {'message': 'Gateway API base URL is not configured.', 'code': 'gateway_unconfigured', 'status_code': 503},
        }
    action_clean = str(action or '').strip().lower()
    if action_clean != 'release' and not base_url.lower().startswith(('https://api.openai.com', 'http://api.openai.com')):
        access = await _resolve_user_voice_model_access(request, user)
        if access is not None:
            req_m = str(model or '').strip()
            if req_m:
                resolved_gw_model = _resolve_gateway_id_in_user_rows(
                    req_m,
                    access['access_rows'],
                    access['access_rows'],
                    user=user,
                )
                if not resolved_gw_model:
                    return 403, {
                        'mode': mode,
                        'ready': False,
                        'loading': False,
                        'status': 'model_access_denied',
                        'error': {
                            'message': 'You do not have access to the selected model.',
                            'code': 'model_access_denied',
                            'status_code': 403,
                        },
                    }
                model = resolved_gw_model
            else:
                rd_snap = await fetch_shared_voice_llm_readiness(
                    mode=mode,
                    voice_model_id=voice_model_id,
                    request=request,
                    config=config,
                    request_id=request_id,
                    user=user,
                )
                if not rd_snap.get('_legacy_gateway') and not (
                    rd_snap.get('selected_model') or rd_snap.get('active_model')
                ):
                    return 403, {
                        'mode': mode,
                        'ready': False,
                        'loading': False,
                        'status': rd_snap.get('status') or 'model_access_denied',
                        'error': {
                            'message': (rd_snap.get('progress') or {}).get('message')
                            or 'No accessible conversational model is active for your account.',
                            'code': 'model_access_denied',
                            'status_code': 403,
                        },
                    }
    headers: dict[str, str] = {'Content-Type': 'application/json'}
    if gw['api_key']:
        headers['Authorization'] = f"Bearer {gw['api_key']}"
    if request_id:
        headers['X-Request-ID'] = request_id
    payload: dict[str, Any] = {'mode': (mode or 'standard').strip().lower()}
    if model and str(model).strip():
        payload['model'] = str(model).strip()
    if voice_model_id and str(voice_model_id).strip():
        payload['voice_model_id'] = str(voice_model_id).strip()
    if tts_vram is not None:
        payload['tts_vram'] = bool(tts_vram)
    if stt_vram is not None:
        payload['stt_vram'] = bool(stt_vram)
    if session_id and str(session_id).strip():
        payload['session_id'] = str(session_id).strip()
    if client_id and str(client_id).strip():
        payload['client_id'] = str(client_id).strip()
    if action and str(action).strip():
        payload['action'] = str(action).strip().lower()
    if tts_engine and str(tts_engine).strip():
        payload['tts_engine'] = str(tts_engine).strip().lower()
    if tts_variant and str(tts_variant).strip():
        payload['tts_variant'] = str(tts_variant).strip()
    if stt_model and str(stt_model).strip():
        payload['stt_model'] = str(stt_model).strip()
    session = await get_session()
    try:
        async with asyncio.timeout(240):
            async with session.post(
                f"{base_url}/audio/voice/prepare",
                headers=headers,
                json=payload,
                ssl=AIOHTTP_CLIENT_SESSION_SSL,
            ) as resp:
                data = await resp.json()
                if isinstance(data, dict):
                    return resp.status, data
                return resp.status, {
                    'mode': mode,
                    'ready': False,
                    'status': 'failed',
                    'error': {'message': f'Gateway prepare returned HTTP {resp.status}', 'code': 'load_failed', 'status_code': resp.status},
                }
    except Exception as exc:
        return 502, {
            'mode': mode,
            'ready': False,
            'loading': False,
            'status': 'unavailable',
            'error': {'message': f'Unable to reach AI Gateway prepare endpoint: {exc}', 'code': 'gateway_unreachable', 'status_code': 502},
        }


async def ensure_shared_voice_llm_ready(
    *,
    model: Optional[str] = None,
    mode: str = 'realtime',
    voice_model_id: Optional[str] = None,
    tts_vram: Optional[bool] = None,
    stt_vram: Optional[bool] = None,
    session_id: Optional[str] = None,
    client_id: Optional[str] = None,
    config: Optional[dict] = None,
    request_id: Optional[str] = None,
    on_state=None,
    timeout_s: Optional[float] = None,
    poll_interval_s: Optional[float] = None,
) -> dict:
    async def _emit(state_name: str, payload: Optional[dict] = None, detail: Optional[str] = None) -> None:
        if on_state is not None:
            res = on_state(state_name, payload or {}, detail)
            if asyncio.iscoroutine(res):
                await res

    st = await fetch_shared_voice_llm_readiness(
        model=model,
        mode=mode,
        voice_model_id=voice_model_id,
        config=config,
        request_id=request_id,
    )
    if st.get('_legacy_gateway'):
        return st
    v_sess = st.get('voice_session') if isinstance(st.get('voice_session'), dict) else None
    clean_sid = str(session_id or '').strip()
    v_sess_matches = bool(
        v_sess is not None
        and v_sess.get('status') == 'active'
        and (not clean_sid or not v_sess.get('session_id') or v_sess.get('session_id') == clean_sid)
        and (tts_vram is None or v_sess.get('tts_vram_requested') == tts_vram)
        and (stt_vram is None or v_sess.get('stt_vram_requested') == stt_vram)
    )
    needs_realtime_vram_prepare = (mode or '').strip().lower() == 'realtime' and (
        tts_vram is not None or stt_vram is not None
    ) and not v_sess_matches
    if st.get('ready') is True and not needs_realtime_vram_prepare:
        await _emit('model_ready', st, (st.get('progress') or {}).get('message'))
        return st

    status_name = str(st.get('status') or '')
    if status_name in ('failed', 'unavailable') and not st.get('loading'):
        err = st.get('error') if isinstance(st.get('error'), dict) else {}
        msg = str(err.get('message') or 'Selected conversational model is unavailable.')
        code = 'model_unavailable' if status_name == 'unavailable' else 'load_failed'
        await _emit(code, st, msg)
        raise RealtimePreparationError(code, msg, status_code=int(err.get('status_code') or 503), model=st)

    if not st.get('selected_model'):
        msg = 'Select an eligible conversational LLM before starting voice mode.'
        await _emit('model_unavailable', st, msg)
        raise RealtimePreparationError('model_unavailable', msg, status_code=400, model=st)

    await _emit('loading_model', st, (st.get('progress') or {}).get('message') or f"Preparing LLM '{st['selected_model']}'...")
    code_http, prep = await prepare_shared_voice_llm(
        model=st['selected_model'],
        mode=mode,
        voice_model_id=voice_model_id,
        tts_vram=tts_vram,
        stt_vram=stt_vram,
        session_id=clean_sid or None,
        client_id=str(client_id or '').strip() or None,
        config=config,
        request_id=request_id,
    )
    if prep.get('ready') is True:
        await _emit('model_ready', prep, (prep.get('progress') or {}).get('message'))
        return prep
    if code_http >= 400 or prep.get('status') in ('failed', 'unavailable'):
        err = prep.get('error') if isinstance(prep.get('error'), dict) else {}
        msg = str(err.get('message') or f"Failed to load conversational model '{st['selected_model']}'.")
        await _emit('load_failed', prep, msg)
        raise RealtimePreparationError('load_failed', msg, status_code=int(err.get('status_code') or code_http or 503), model=prep)

    eff_timeout = _load_timeout_seconds() if timeout_s is None else float(timeout_s)
    eff_poll = _load_poll_interval_seconds() if poll_interval_s is None else float(poll_interval_s)
    deadline = time.monotonic() + eff_timeout
    latest = prep
    while time.monotonic() < deadline:
        await asyncio.sleep(min(eff_poll, max(0.01, deadline - time.monotonic())))
        latest = await fetch_shared_voice_llm_readiness(
            model=st['selected_model'],
            mode=mode,
            voice_model_id=voice_model_id,
            config=config,
            request_id=request_id,
        )
        if latest.get('ready') is True:
            await _emit('model_ready', latest, (latest.get('progress') or {}).get('message'))
            return latest
        latest_st = str(latest.get('status') or '')
        if latest_st in ('failed', 'unavailable'):
            err = latest.get('error') if isinstance(latest.get('error'), dict) else {}
            msg = str(err.get('message') or f"Conversational model '{st['selected_model']}' failed to become ready.")
            await _emit('load_failed', latest, msg)
            raise RealtimePreparationError('load_failed', msg, status_code=int(err.get('status_code') or 503), model=latest)
        await _emit('loading_model', latest, (latest.get('progress') or {}).get('message'))

    msg = f"Timed out waiting for conversational model '{st['selected_model']}' to become ready."
    await _emit('load_failed', latest, msg)
    raise RealtimePreparationError('load_failed', msg, status_code=504, model=latest)


def _normalize_gateway_voice_model(raw: dict) -> dict:
    if not isinstance(raw, dict):
        return {}
    vm_id = str(raw.get('voice_model_id') or raw.get('id') or '').strip()
    if not vm_id:
        return {}
    exec_type = str(raw.get('execution_type') or '')
    modes = [str(m) for m in (raw.get('supported_modes') or []) if str(m).strip()]
    if 'realtime_compatible' in raw:
        realtime_compat = bool(raw.get('realtime_compatible'))
    else:
        realtime_compat = ('realtime' in modes) and (exec_type not in {'standalone_stt', 'standalone_tts'})

    rt_in = raw.get('runtime') if isinstance(raw.get('runtime'), dict) else {}
    runtime = dict(rt_in)
    for key in (
        'lifecycle_state',
        'health_status',
        'health_reason',
        'last_error_code',
        'loaded_revision_id',
        'active_revision_id',
        'active_sessions',
        'max_concurrent_sessions',
        'available_slots',
        'draining',
        'ready',
    ):
        if key not in runtime and key in raw:
            runtime[key] = raw[key]

    lifecycle_state = str(runtime.get('lifecycle_state') or 'unloaded').lower()
    health_status = str(runtime.get('health_status') or ('healthy' if raw.get('activation_allowed', True) else 'unhealthy')).lower()
    draining = bool(runtime.get('draining', False))
    max_sessions = int(runtime.get('max_concurrent_sessions') or 0)
    avail_slots_raw = runtime.get('available_slots')
    avail_slots = int(avail_slots_raw) if avail_slots_raw is not None else max_sessions

    avail_status = str(raw.get('availability_status') or '').strip().lower()
    if not avail_status:
        if not realtime_compat:
            avail_status = 'incompatible'
        elif raw.get('is_approved') is False:
            avail_status = 'pending_approval'
        elif raw.get('is_enabled') is False:
            avail_status = 'disabled'
        elif raw.get('hardware_constrained') or raw.get('compatibility_tier') == 'hardware_constrained':
            avail_status = 'hardware_constrained'
        elif draining:
            avail_status = 'draining'
        elif raw.get('activation_allowed') is False or raw.get('compatibility_tier') == 'unavailable':
            avail_status = 'unavailable'
        else:
            avail_status = 'available'

    available = bool(raw['available']) if 'available' in raw else (avail_status == 'available')
    avail_reason = raw.get('availability_reason')
    if not avail_reason and not available:
        reasons = raw.get('compatibility_reasons') or []
        if reasons and isinstance(reasons, list):
            avail_reason = '; '.join(str(r) for r in reasons if r)
        elif not realtime_compat:
            avail_reason = f"Preset '{vm_id}' ({exec_type or 'non-realtime'}) does not support realtime Live Mode."
        else:
            avail_reason = f"Preset '{vm_id}' is {avail_status.replace('_', ' ')}."

    has_slot = max_sessions == 0 or avail_slots > 0
    is_ready = bool(
        available
        and realtime_compat
        and not draining
        and runtime.get('ready') is True
        and lifecycle_state in {'ready', 'active'}
        and health_status in {'healthy', 'ready'}
        and has_slot
    )
    runtime['lifecycle_state'] = lifecycle_state
    runtime['health_status'] = health_status
    runtime['draining'] = draining
    runtime['max_concurrent_sessions'] = max_sessions
    runtime['available_slots'] = avail_slots
    runtime['ready'] = is_ready

    return {
        'id': vm_id,
        'voice_model_id': vm_id,
        'display_name': str(raw.get('display_name') or raw.get('name') or vm_id),
        'description': raw.get('description'),
        'execution_type': exec_type,
        'supported_modes': modes,
        'aliases': [str(a) for a in (raw.get('aliases') or []) if str(a).strip()],
        'is_default_standard': bool(raw.get('is_default_standard')),
        'is_default_realtime': bool(raw.get('is_default_realtime')),
        'is_approved': bool(raw.get('is_approved', True)),
        'is_enabled': bool(raw.get('is_enabled', True)),
        'compatibility_tier': str(raw.get('compatibility_tier') or ''),
        'activation_allowed': bool(raw.get('activation_allowed', available)),
        'compatibility_reasons': list(raw.get('compatibility_reasons') or []),
        'hardware_constrained': bool(raw.get('hardware_constrained', avail_status == 'hardware_constrained')),
        'realtime_compatible': realtime_compat,
        'available': available,
        'selectable': bool(available and realtime_compat),
        'availability_status': avail_status,
        'availability_reason': avail_reason,
        'default_voice': str(raw.get('default_voice') or ''),
        'ready': is_ready,
        'runtime': runtime,
    }


def _match_catalog_model(raw_models: list[dict], selector: str) -> Optional[dict]:
    clean = (selector or '').strip()
    if not clean:
        return None
    for item in raw_models:
        if item.get('voice_model_id') == clean or item.get('id') == clean:
            return item
    for item in raw_models:
        if clean in (item.get('aliases') or []):
            return item
    return None


async def fetch_gateway_realtime_catalog(
    config: Optional[dict] = None,
    request_id: Optional[str] = None,
) -> dict:
    """Fetch authoritative Gateway realtime presets and live runtime state."""
    gw = await _resolve_gateway_http_config(config)
    base_url = gw['base_url']
    api_key = gw['api_key']
    configured_model = gw['configured_model']

    if not _is_custom_gateway_url(base_url):
        return {
            'models': [],
            'raw_models': [],
            'default_model': configured_model or None,
            'configured_model': configured_model or None,
            'source': 'direct_provider',
            'gateway_error': None,
        }

    headers = _build_gateway_headers(api_key, gw['provider'], request_id=request_id)
    timeout = aiohttp.ClientTimeout(total=_model_list_timeout_seconds())
    session = await get_session()
    raw_entries: Optional[list] = None
    default_rt: Optional[str] = None
    source = 'gateway'

    try:
        async with session.get(
            f'{base_url}/audio/capabilities',
            headers=headers,
            ssl=AIOHTTP_CLIENT_SESSION_SSL,
            timeout=timeout,
        ) as resp:
            if resp.status < 400:
                data = await resp.json()
                if isinstance(data, dict) and isinstance(data.get('voice_models'), list):
                    raw_entries = data['voice_models']
                    default_rt = data.get('default_realtime_model')
            elif resp.status in {401, 403}:
                return {
                    'models': [],
                    'raw_models': [],
                    'default_model': None,
                    'configured_model': configured_model or None,
                    'source': 'gateway_unreachable',
                    'gateway_error': 'Gateway rejected audio registry credentials.',
                }

        if raw_entries is None:
            async with session.get(
                f'{base_url}/audio/models?include_incompatible=true&include_disabled=true',
                headers=headers,
                ssl=AIOHTTP_CLIENT_SESSION_SSL,
                timeout=timeout,
            ) as resp:
                if resp.status >= 400:
                    return {
                        'models': [],
                        'raw_models': [],
                        'default_model': None,
                        'configured_model': configured_model or None,
                        'source': 'gateway_unreachable',
                        'gateway_error': f'Gateway audio registry returned HTTP {resp.status}.',
                    }
                data = await resp.json()
                if isinstance(data, dict):
                    raw_entries = list(data.get('models') or data.get('data') or [])
                elif isinstance(data, list):
                    raw_entries = data
                else:
                    raw_entries = []
    except Exception as exc:
        log.warning('Failed to fetch Gateway realtime catalog from %s: %s', base_url, type(exc).__name__)
        return {
            'models': [],
            'raw_models': [],
            'default_model': None,
            'configured_model': configured_model or None,
            'source': 'gateway_unreachable',
            'gateway_error': 'Unable to reach Gateway audio registry.',
        }

    raw_models = [n for n in (_normalize_gateway_voice_model(item) for item in (raw_entries or [])) if n]
    compatible_models = [m for m in raw_models if m['realtime_compatible']]

    default_model: Optional[str] = None
    if default_rt:
        matched_def = _match_catalog_model(compatible_models, str(default_rt))
        if matched_def and matched_def['available']:
            default_model = matched_def['voice_model_id']
    if not default_model and configured_model:
        matched_cfg = _match_catalog_model(compatible_models, configured_model)
        if matched_cfg and matched_cfg['available']:
            default_model = matched_cfg['voice_model_id']
    if not default_model:
        for item in compatible_models:
            if item.get('is_default_realtime') and item.get('available'):
                default_model = item['voice_model_id']
                break
    if not default_model:
        for item in compatible_models:
            if item.get('available'):
                default_model = item['voice_model_id']
                break

    return {
        'models': compatible_models,
        'raw_models': raw_models,
        'default_model': default_model,
        'configured_model': configured_model or None,
        'source': source,
        'gateway_error': None,
    }


def _extract_error_info(payload) -> tuple[str, str]:
    if isinstance(payload, dict):
        err = payload.get('error')
        if isinstance(err, dict):
            return str(err.get('code') or ''), str(err.get('message') or '')
        if isinstance(payload.get('detail'), str):
            return str(payload.get('code') or ''), payload['detail']
        if isinstance(payload.get('message'), str):
            return str(payload.get('code') or ''), payload['message']
    return '', ''


async def resolve_realtime_model_readiness(
    selector: Optional[str] = None,
    config: Optional[dict] = None,
    request_id: Optional[str] = None,
) -> dict:
    """Resolve selector/alias/default against Gateway registry with authoritative readiness."""
    catalog = await fetch_gateway_realtime_catalog(config=config, request_id=request_id)
    source = catalog['source']
    clean_selector = str(selector).strip() if selector and str(selector).strip() else None

    if source == 'direct_provider':
        eff_id = clean_selector or catalog.get('configured_model')
        if not eff_id:
            return {
                'resolved': False,
                'found': False,
                'source': source,
                'realtime_compatible': False,
                'available': False,
                'selectable': False,
                'ready': False,
                'availability_status': 'unavailable',
                'availability_reason': 'Configure the Realtime model.',
                'error_code': 'model_unavailable',
                'runtime': {'lifecycle_state': 'unloaded', 'ready': False},
            }
        return {
            'id': eff_id,
            'voice_model_id': eff_id,
            'display_name': eff_id,
            'resolved': True,
            'found': True,
            'source': source,
            'realtime_compatible': True,
            'available': True,
            'selectable': True,
            'availability_status': 'available',
            'availability_reason': None,
            'ready': True,
            'error_code': None,
            'runtime': {'lifecycle_state': 'ready', 'health_status': 'healthy', 'ready': True},
        }

    if source == 'gateway_unreachable':
        return {
            'id': clean_selector or catalog.get('configured_model') or '',
            'voice_model_id': clean_selector or catalog.get('configured_model') or '',
            'resolved': False,
            'found': False,
            'source': source,
            'realtime_compatible': False,
            'available': False,
            'selectable': False,
            'ready': False,
            'availability_status': 'unavailable',
            'availability_reason': catalog.get('gateway_error') or 'Unable to reach Gateway audio registry.',
            'error_code': 'model_unavailable',
            'runtime': {'lifecycle_state': 'unknown', 'health_status': 'unhealthy', 'ready': False},
        }

    raw_models = catalog['raw_models']
    match = None
    if clean_selector:
        match = _match_catalog_model(raw_models, clean_selector)
    else:
        cfg_model = catalog.get('configured_model')
        if cfg_model:
            candidate = _match_catalog_model(raw_models, cfg_model)
            if candidate and candidate.get('realtime_compatible'):
                match = candidate
        if match is None and catalog.get('default_model'):
            match = _match_catalog_model(raw_models, catalog['default_model'])

    if match is None:
        target_label = clean_selector or catalog.get('configured_model') or 'realtime'
        return {
            'id': target_label,
            'voice_model_id': target_label,
            'resolved': False,
            'found': False,
            'source': source,
            'realtime_compatible': False,
            'available': False,
            'selectable': False,
            'ready': False,
            'availability_status': 'unavailable',
            'availability_reason': f"Realtime model '{target_label}' is not available in the Gateway audio registry.",
            'error_code': 'model_unavailable',
            'runtime': {'lifecycle_state': 'unloaded', 'health_status': 'unknown', 'ready': False},
        }

    result = dict(match)
    result['runtime'] = dict(match['runtime'])
    result['resolved'] = True
    result['found'] = True
    result['source'] = source

    runtime = result['runtime']
    max_sess = int(runtime.get('max_concurrent_sessions') or 0)
    avail_slots = int(runtime.get('available_slots') or 0)
    if result['available'] and max_sess > 0 and avail_slots <= 0:
        result['available'] = False
        result['selectable'] = False
        result['ready'] = False
        runtime['ready'] = False
        result['availability_status'] = 'unavailable'
        result['availability_reason'] = (
            f"Realtime model '{result['voice_model_id']}' currently has no free session slots."
        )

    result['error_code'] = None if result['available'] and result['realtime_compatible'] else 'model_unavailable'
    return result


async def _trigger_gateway_load_once(
    base_url: str,
    api_key: str,
    voice_model_id: str,
    provider: str = 'openai',
    request_id: Optional[str] = None,
) -> dict:
    headers = _build_gateway_headers(api_key, provider, request_id=request_id)
    timeout = aiohttp.ClientTimeout(total=15)
    session = await get_session()

    load_url = f'{base_url}/audio/models/{quote(voice_model_id, safe="")}/load?mode=realtime'
    fallback_to_ws = False
    async with session.post(
        load_url,
        headers=headers,
        ssl=AIOHTTP_CLIENT_SESSION_SSL,
        timeout=timeout,
    ) as resp:
        payload = None
        with contextlib.suppress(Exception):
            payload = await resp.json()
        if resp.status in {200, 202}:
            return payload if isinstance(payload, dict) else {'ready': False, 'lifecycle_state': 'loading'}

        err_code, err_msg = _extract_error_info(payload)
        if resp.status == 404 and err_code != 'model_not_found':
            # Proxy (e.g. LiteLLM) may not map /v1/audio/models/{id}/load directly; fall back to WS intent=prepare.
            fallback_to_ws = True
        elif resp.status in {401, 403}:
            raise RealtimePreparationError(
                'session_failed',
                err_msg or 'Gateway rejected realtime load authorization.',
                status_code=resp.status,
            )
        elif err_code in {
            'capability_unsupported',
            'model_not_found',
            'model_disabled',
            'model_pending_approval',
            'hardware_constrained',
            'voice_model_draining',
            'unavailable',
        }:
            raise RealtimePreparationError(
                'model_unavailable',
                err_msg or f"Realtime model '{voice_model_id}' is unavailable.",
                status_code=resp.status,
            )
        else:
            raise RealtimePreparationError(
                'load_failed',
                err_msg or f"Gateway failed to start loading '{voice_model_id}' (HTTP {resp.status}).",
                status_code=resp.status,
            )

    if not fallback_to_ws:
        return {'ready': False, 'lifecycle_state': 'loading'}

    ws_url = _http_to_ws_url(base_url, '/realtime', {'model': voice_model_id, 'intent': 'prepare'})
    try:
        ws_conn = await session.ws_connect(
            ws_url,
            headers=headers,
            ssl=AIOHTTP_CLIENT_SESSION_SSL,
            timeout=timeout,
        )
    except aiohttp.WSServerHandshakeError as exc:
        if exc.status in {401, 403}:
            raise RealtimePreparationError(
                'session_failed',
                'Gateway rejected realtime prepare authentication.',
                status_code=exc.status,
            ) from None
        raise RealtimePreparationError(
            'load_failed',
            f"Gateway realtime prepare handshake failed (HTTP {exc.status}).",
            status_code=exc.status,
        ) from None

    try:
        async with ws_conn:
            async with asyncio.timeout(10):
                frame = await ws_conn.receive_json()
            if isinstance(frame, dict) and frame.get('type') == 'voice.lifecycle':
                return frame
            err_code, err_msg = _extract_error_info(frame)
            raise RealtimePreparationError(
                'load_failed',
                err_msg or f"Gateway prepare failed for '{voice_model_id}'.",
                status_code=503,
            )
    except RealtimePreparationError:
        raise
    except Exception as exc:
        raise RealtimePreparationError(
            'load_failed',
            f"Gateway realtime prepare interrupted for '{voice_model_id}'.",
            status_code=503,
        ) from exc


async def request_gateway_model_load(
    base_url: str,
    api_key: str,
    voice_model_id: str,
    provider: str = 'openai',
    request_id: Optional[str] = None,
) -> dict:
    """Singleflight deduplicated Gateway load trigger per (base_url, voice_model_id)."""
    state = _get_loop_state()
    key = (base_url.rstrip('/'), voice_model_id)
    async with state['prepare_lock']:
        task = state['inflight_loads'].get(key)
        if task is None or task.done():
            task = asyncio.create_task(
                _trigger_gateway_load_once(
                    base_url=base_url,
                    api_key=api_key,
                    voice_model_id=voice_model_id,
                    provider=provider,
                    request_id=request_id,
                )
            )
            state['inflight_loads'][key] = task

            def _cleanup(_t, k=key, st=state):
                if st['inflight_loads'].get(k) is _t:
                    st['inflight_loads'].pop(k, None)

            task.add_done_callback(_cleanup)
    return await asyncio.shield(task)


async def ensure_realtime_model_ready(
    selector: Optional[str] = None,
    config: Optional[dict] = None,
    request_id: Optional[str] = None,
    on_state=None,
    timeout_s: Optional[float] = None,
    poll_interval_s: Optional[float] = None,
    chat_model: Optional[str] = None,
    tts_vram: Optional[bool] = None,
    stt_vram: Optional[bool] = None,
    session_id: Optional[str] = None,
    client_id: Optional[str] = None,
) -> dict:
    """Resolve, load if necessary, and wait for confirmed Gateway runtime readiness."""

    async def _emit(state_name: str, payload: Optional[dict] = None, detail: Optional[str] = None) -> None:
        if on_state is not None:
            res = on_state(state_name, payload or {}, detail)
            if asyncio.iscoroutine(res):
                await res

    gw = await _resolve_gateway_http_config(config)
    await _emit('checking_availability', {'voice_model_id': selector or gw['configured_model']})

    status_info = await resolve_realtime_model_readiness(selector, config=config, request_id=request_id)
    if status_info.get('source') == 'direct_provider':
        await _emit('model_ready', status_info)
        return status_info

    if (
        not status_info.get('found')
        or not status_info.get('realtime_compatible')
        or not status_info.get('available')
    ):
        msg = status_info.get('availability_reason') or 'Selected realtime voice model is unavailable.'
        err = RealtimePreparationError('model_unavailable', msg, status_code=503, model=status_info)
        await _emit('model_unavailable', status_info, msg)
        raise err

    if not status_info.get('ready'):
        voice_model_id = status_info['voice_model_id']
        await _emit('loading_model', status_info)

        load_res = await request_gateway_model_load(
            base_url=gw['base_url'],
            api_key=gw['api_key'],
            voice_model_id=voice_model_id,
            provider=gw['provider'],
            request_id=request_id,
        )

        if isinstance(load_res, dict) and load_res.get('ready') is True:
            refreshed = await resolve_realtime_model_readiness(voice_model_id, config=config, request_id=request_id)
            if refreshed.get('ready'):
                status_info = refreshed
            else:
                status_info = refreshed
        if not status_info.get('ready'):
            eff_timeout = _load_timeout_seconds() if timeout_s is None else float(timeout_s)
            eff_poll = _load_poll_interval_seconds() if poll_interval_s is None else float(poll_interval_s)
            deadline = time.monotonic() + eff_timeout
            latest = status_info

            while time.monotonic() < deadline:
                await asyncio.sleep(min(eff_poll, max(0.01, deadline - time.monotonic())))
                latest = await resolve_realtime_model_readiness(voice_model_id, config=config, request_id=request_id)
                if latest.get('ready'):
                    status_info = latest
                    break
                rt = latest.get('runtime') or {}
                lc_state = str(rt.get('lifecycle_state') or '').lower()
                h_status = str(rt.get('health_status') or '').lower()
                if lc_state == 'failed' or h_status == 'failed':
                    msg = str(rt.get('health_reason') or rt.get('last_error_code') or f"Model '{voice_model_id}' failed to load.")
                    err = RealtimePreparationError('load_failed', msg, status_code=503, model=latest)
                    await _emit('load_failed', latest, msg)
                    raise err
                if not latest.get('available') or not latest.get('realtime_compatible'):
                    msg = str(latest.get('availability_reason') or f"Model '{voice_model_id}' became unavailable.")
                    err = RealtimePreparationError('model_unavailable', msg, status_code=503, model=latest)
                    await _emit('model_unavailable', latest, msg)
                    raise err
                await _emit('loading_model', latest)
            else:
                rt = latest.get('runtime') or {}
                lc_state = str(rt.get('lifecycle_state') or 'unknown')
                msg = f"Timed out waiting for realtime model '{voice_model_id}' to become ready (state={lc_state})."
                err = RealtimePreparationError('load_failed', msg, status_code=504, model=latest)
                await _emit('load_failed', latest, msg)
                raise err

    if chat_model and status_info.get('execution_type') != 'native_audio':
        await ensure_shared_voice_llm_ready(
            model=chat_model,
            mode='realtime',
            voice_model_id=status_info.get('voice_model_id'),
            tts_vram=tts_vram,
            stt_vram=stt_vram,
            session_id=session_id,
            client_id=client_id,
            config=config,
            request_id=request_id,
            on_state=on_state,
            timeout_s=timeout_s,
            poll_interval_s=poll_interval_s,
        )

    await _emit('model_ready', status_info)
    return status_info


async def _get_realtime_connection(
    config: dict,
    model_override: Optional[str] = None,
    extra_params: Optional[dict[str, str]] = None,
) -> tuple[str, dict[str, str]]:
    provider = config.get('audio.realtime.provider', 'openai')
    auth_type = config.get('audio.realtime.auth_type', 'api_key')
    if provider not in {'openai', 'azure'} or auth_type not in {'api_key', 'microsoft_entra_id'}:
        raise ValueError('Unsupported Realtime provider or authentication method')
    if provider != 'azure' and auth_type == 'microsoft_entra_id':
        raise ValueError('Microsoft Entra ID requires the Azure OpenAI Realtime provider')

    model = (model_override or config.get('audio.realtime.model') or '').strip()
    if not model:
        raise ValueError('Configure the Realtime model')
    q_params = {'model': model}
    if extra_params:
        q_params.update(extra_params)
    ws_url = _http_to_ws_url(
        config.get('audio.realtime.openai.api_base_url') or '',
        '/realtime',
        q_params,
    )

    if auth_type == 'microsoft_entra_id':
        try:
            token = await asyncio.to_thread(get_microsoft_entra_id_access_token)
        except Exception:
            raise ValueError('Unable to obtain a Microsoft Entra ID token for Realtime calls') from None
        if not token:
            raise ValueError('Unable to obtain a Microsoft Entra ID token for Realtime calls')
        headers = {'Authorization': f'Bearer {token}'}
    else:
        key = config.get('audio.realtime.openai.api_key')
        if not key:
            raise ValueError('Configure the Realtime API key')
        headers = {'api-key': key} if provider == 'azure' else {'Authorization': f'Bearer {key}'}
    return ws_url, headers


@router.websocket('/realtime')
async def realtime_call(ws: WebSocket):
    await ws.accept()
    upstream = None
    tasks = []
    user = None
    conn_token = uuid.uuid4().hex
    active_user_id = None
    error_code = 'session_failed'
    voice_session_id = ''
    client_id = ''
    config: dict = {}
    req_id = ''
    is_gateway_session = False
    shared_llm_prepared = False
    conflict_rejected = False
    try:
        async with asyncio.timeout(10):
            raw = await ws.receive_text()
        if len(raw) > 8192:
            raise ValueError('Invalid authentication message')
        auth = JSONCodec.loads(raw)
        if not isinstance(auth, dict) or auth.get('type') != 'auth' or not isinstance(auth.get('token'), str):
            raise ValueError('Authentication required')
        token = auth['token']
        redis = getattr(ws.app.state, 'redis', None)
        user = await get_verified_user_by_token(token, redis)
        if not user:
            raise ValueError('Authentication expired or invalid')

        call_id = str(auth.get('call_id') or '').strip()[:128]
        voice_session_id = str(auth.get('session_id') or ws.headers.get('x-voice-session-id') or auth.get('call_id') or '').strip()[:128]
        client_id = str(auth.get('client_id') or ws.headers.get('x-voice-client-id') or '').strip()[:128]
        loop_state = _get_loop_state()
        active_calls = loop_state['active_calls']
        existing_call = active_calls.get(user.id)
        if existing_call and not existing_call['task'].done():
            await asyncio.sleep(0.1)
            existing_call = active_calls.get(user.id)
        if existing_call and not existing_call['task'].done():
            same_call_owner = bool(
                (client_id and existing_call.get('client_id') == client_id)
                or (voice_session_id and existing_call.get('session_id') == voice_session_id)
            )
            can_supersede = bool(
                existing_call.get('phase') in ('preparing', 'connecting')
                or same_call_owner
                or auth.get('supersede')
            )
            if can_supersede:
                log.info(
                    'Superseding in-flight/same-client realtime call: user_id=%s phase=%s old_sid=%s new_sid=%s',
                    user.id,
                    existing_call.get('phase'),
                    existing_call.get('session_id'),
                    voice_session_id,
                )
                existing_call['superseded'] = True
                old_task = existing_call.get('task')
                old_ws = existing_call.get('ws')
                if old_task is not None and not old_task.done():
                    old_task.cancel()
                if old_ws is not None:
                    with contextlib.suppress(Exception):
                        await old_ws.close(code=1000, reason='superseded')
                if old_task is not None:
                    with contextlib.suppress(BaseException):
                        await asyncio.wait_for(asyncio.shield(old_task), timeout=5.0)
                existing_call = active_calls.get(user.id)
        if existing_call and not existing_call['task'].done():
            raise RealtimePreparationError(
                'session_failed',
                'A Live Mode session is already active or initializing.',
                status_code=409,
            )
        active_user_id = user.id
        active_calls[active_user_id] = {
            'conn_token': conn_token,
            'call_id': call_id,
            'session_id': voice_session_id,
            'client_id': client_id,
            'ws': ws,
            'phase': 'preparing',
            'task': asyncio.current_task(),
        }

        config = await Config.get_many(
            'audio.realtime.enabled',
            'audio.realtime.provider',
            'audio.realtime.auth_type',
            'audio.realtime.openai.api_base_url',
            'audio.realtime.openai.api_key',
            'audio.realtime.model',
            'audio.realtime.voice',
            'audio.realtime.transcription_model',
            'audio.realtime.input_params',
            'audio.realtime.prompt_template',
            'user.permissions',
        )
        if not config.get('audio.realtime.enabled'):
            raise ValueError('Realtime calls are disabled')
        if user.role != 'admin' and not await has_permission(user.id, 'chat.call', config.get('user.permissions', {})):
            raise ValueError('Call permission denied')
        chat_id = auth.get('chat_id')
        if chat_id:
            if not isinstance(chat_id, str):
                raise ValueError('Invalid chat')
            chat = await Chats.get_chat_by_id(chat_id)
            if not chat or chat.user_id != user.id:
                raise ValueError('Chat not found')
        model_id = auth.get('model_id')
        if not isinstance(model_id, str) or not model_id.strip():
            raise ValueError('Select a chat model')
        model_id = model_id.strip()
        if any(ch in model_id for ch in ('\r', '\n', '\x00')):
            raise ValueError('Invalid chat model')
        agent_model = model_id.startswith('agent:')
        if agent_model:
            from open_webui.utils.agents.discovery import get_models as get_agent_models

            machine_id = machine_id_of(auth)
            if not isinstance(machine_id, str) or not machine_id:
                raise ValueError('Select a machine to call an agent')
            parts = model_id.split(':', 3)
            if len(parts) != 4:
                raise ValueError('Invalid agent model')
            # Match HTTP chat authentication for machine connections using session auth.
            ws.state.token = HTTPAuthorizationCredentials(scheme='Bearer', credentials=token)
            candidates = await get_agent_models(
                ws, user, {'machine_id': machine_id, 'chat_id': chat_id}, provider=parts[2]
            )
            model = next((item for item in candidates if item['id'] == model_id), None)
            if model is None:
                raise ValueError('Agent model is unavailable on the selected machine')
        else:
            if not ws.app.state.MODELS:
                await get_all_models(ws, user=user)
            model = ws.app.state.MODELS.get(model_id)
            if not model:
                raise ValueError('Bridge requires a server-configured chat model')
        model_info = await Models.get_model_by_id(model_id)
        if (
            not agent_model
            and not BYPASS_MODEL_ACCESS_CONTROL
            and (user.role != 'admin' or not BYPASS_ADMIN_ACCESS_CONTROL)
        ):
            try:
                await check_model_access(user, model, model_info=model_info)
            except Exception:
                raise ValueError('Chat model access denied') from None

        selected_chat_model = model_id
        if not agent_model:
            base_model_id = getattr(model_info, 'base_model_id', None) if model_info else None
            if not base_model_id and isinstance(model, dict):
                base_model_id = model.get('base_model_id')
            if isinstance(base_model_id, str) and base_model_id.strip():
                selected_chat_model = base_model_id.strip()
        if any(ch in selected_chat_model for ch in ('\r', '\n', '\x00')):
            raise ValueError('Invalid chat model')

        caps = auth.get('capabilities')
        ask_user_enabled = bool(auth.get('ask_user') or (isinstance(caps, list) and 'ask_user' in caps))
        raw_stt_lang = str(auth.get('stt_language') or '').strip().lower()
        stt_language = (
            raw_stt_lang
            if raw_stt_lang
            and raw_stt_lang not in {'auto', 'detect', 'automatic'}
            and _STT_LANG_RE.fullmatch(raw_stt_lang)
            else None
        )
        stt_enforce = bool(auth.get('stt_enforce')) and bool(stt_language)
        raw_tts_lang = str(auth.get('tts_language') or '').strip().lower()
        tts_language = (
            raw_tts_lang
            if raw_tts_lang
            and raw_tts_lang not in {'auto', 'detect', 'automatic'}
            and _STT_LANG_RE.fullmatch(raw_tts_lang)
            else 'auto'
        )
        tts_enforce = bool(auth.get('tts_enforce')) and tts_language != 'auto'
        raw_tts_preset = str(auth.get('tts_preset') or '').strip()
        if not raw_tts_preset or raw_tts_preset.lower() in {'auto', 'default'}:
            tts_preset = None
        elif _VOICE_MODEL_RE.fullmatch(raw_tts_preset):
            tts_preset = raw_tts_preset
        else:
            raise ValueError('Invalid TTS preset')

        raw_tts_engine = str(auth.get('tts_engine') or '').strip().lower()
        if not raw_tts_engine or raw_tts_engine in {'auto', 'default'}:
            tts_engine = None
        elif _TTS_ENGINE_RE.fullmatch(raw_tts_engine):
            tts_engine = raw_tts_engine
        else:
            raise ValueError('Invalid TTS engine')

        raw_tts_voice = auth.get('tts_voice')
        tts_voice_provided = 'tts_voice' in auth and raw_tts_voice is not None
        tts_voice_override = None
        tts_voice_auto = False
        if tts_voice_provided:
            if not isinstance(raw_tts_voice, str) or any(ch in raw_tts_voice for ch in ('\r', '\n', '\x00')):
                raise ValueError('Invalid TTS voice')
            clean_tts_voice = raw_tts_voice.strip()
            if not clean_tts_voice or clean_tts_voice.lower() in {'auto', 'default'}:
                tts_voice_auto = True
            elif _TTS_VOICE_RE.fullmatch(clean_tts_voice):
                tts_voice_override = clean_tts_voice
            else:
                raise ValueError('Invalid TTS voice')

        raw_tts_speed = auth.get('tts_speed')
        tts_speed_val = None
        if 'tts_speed' in auth and raw_tts_speed is not None:
            if not (isinstance(raw_tts_speed, str) and raw_tts_speed.strip().lower() in {'', 'auto', 'default'}):
                if isinstance(raw_tts_speed, bool):
                    raise ValueError('Invalid TTS speed')
                try:
                    sp_f = float(raw_tts_speed)
                except (TypeError, ValueError):
                    raise ValueError('Invalid TTS speed')
                if not (0.25 <= sp_f <= 4.0):
                    raise ValueError('Invalid TTS speed')
                tts_speed_val = round(sp_f, 3)

        raw_tts_pitch = auth.get('tts_pitch')
        tts_pitch_val = None
        if 'tts_pitch' in auth and raw_tts_pitch is not None:
            if not (isinstance(raw_tts_pitch, str) and raw_tts_pitch.strip().lower() in {'', 'auto', 'default'}):
                if isinstance(raw_tts_pitch, bool):
                    raise ValueError('Invalid TTS pitch')
                try:
                    pt_f = float(raw_tts_pitch)
                except (TypeError, ValueError):
                    raise ValueError('Invalid TTS pitch')
                if not (0.5 <= pt_f <= 2.0):
                    raise ValueError('Invalid TTS pitch')
                tts_pitch_val = round(pt_f, 3)

        raw_stt_model = str(auth.get('stt_model') or ws.headers.get('x-stt-model') or '').strip()
        stt_model = raw_stt_model if (raw_stt_model and _STT_MODEL_RE.fullmatch(raw_stt_model)) else None
        raw_audio_in_mode = str(auth.get('audio_input_mode') or ws.headers.get('x-audio-input-mode') or '').strip().lower()
        audio_input_mode = (
            raw_audio_in_mode if raw_audio_in_mode in {'raw_audio', 'transcript_only'} else None
        )
        raw_audio_out_mode = str(auth.get('audio_output_mode') or ws.headers.get('x-audio-output-mode') or '').strip().lower()
        audio_output_mode = (
            raw_audio_out_mode if raw_audio_out_mode in {'raw_audio', 'tts_pipeline'} else None
        )
        raw_native_voice = auth.get('native_voice')
        native_voice_provided = 'native_voice' in auth and raw_native_voice is not None
        native_voice_override = None
        if native_voice_provided:
            if not isinstance(raw_native_voice, str) or any(ch in raw_native_voice for ch in ('\r', '\n', '\x00')):
                raise ValueError('Invalid native audio voice')
            clean_native_voice = raw_native_voice.strip()
            if clean_native_voice and clean_native_voice.lower() not in {'auto', 'default'}:
                if not _TTS_VOICE_RE.fullmatch(clean_native_voice):
                    raise ValueError('Invalid native audio voice')
                native_voice_override = clean_native_voice
        raw_native_lang = str(auth.get('native_language') or '').strip().lower()
        native_language_provided = 'native_language' in auth and auth.get('native_language') is not None
        if not raw_native_lang or raw_native_lang in {'auto', 'detect', 'automatic'}:
            native_language = 'auto'
        elif _STT_LANG_RE.fullmatch(raw_native_lang):
            native_language = raw_native_lang
        else:
            raise ValueError('Invalid native audio language code')
        def _opt_bool(v: Any) -> Optional[bool]:
            if v is None:
                return None
            if isinstance(v, bool):
                return v
            s = str(v).strip().lower()
            if s in {'1', 'true', 'yes', 'on'}:
                return True
            if s in {'0', 'false', 'no', 'off'}:
                return False
            return None
        tts_vram_pref = _opt_bool(auth['tts_vram'] if 'tts_vram' in auth else ws.headers.get('x-tts-vram'))
        stt_vram_pref = _opt_bool(auth['stt_vram'] if 'stt_vram' in auth else ws.headers.get('x-stt-vram'))
        voice_session_id = str(auth.get('session_id') or ws.headers.get('x-voice-session-id') or auth.get('call_id') or '').strip()
        if active_user_id in active_calls and active_calls[active_user_id]['conn_token'] == conn_token:
            active_calls[active_user_id]['session_id'] = voice_session_id

        protocol = CallProtocol(
            model_info.meta.voice_avatar.gestures if model_info and model_info.meta.voice_avatar else (),
            enable_ask_user=ask_user_enabled,
            transcription_model=stt_model or config.get('audio.realtime.transcription_model'),
            audio_output_mode=audio_output_mode,
        )
        raw_voice_model = auth.get('voice_model_id')
        requested_voice_model = None
        if raw_voice_model is not None:
            if not isinstance(raw_voice_model, str) or any(ch in raw_voice_model for ch in ('\r', '\n', '\x00')):
                raise ValueError('Invalid realtime voice model')
            clean_vm = raw_voice_model.strip()
            if clean_vm:
                if not _VOICE_MODEL_RE.fullmatch(clean_vm):
                    raise ValueError('Invalid realtime voice model')
                requested_voice_model = clean_vm

        model_meta_dict = model_info.meta.model_dump() if model_info and getattr(model_info, 'meta', None) else {}
        override = ModelVoice.model_validate(model_meta_dict.get('voice') or {})
        req_id = (
            ws.headers.get('x-request-id')
            or ws.headers.get('x-correlation-id')
            or f'owui-rt-{uuid.uuid4().hex[:16]}'
        )
        requested_selector = requested_voice_model or config.get('audio.realtime.model')
        transcription_model = config.get('audio.realtime.transcription_model')
        preliminary_voice = override.voice or config.get('audio.realtime.voice')
        if not requested_selector or not transcription_model:
            raise ValueError('Configure the Realtime model, voice, and transcription model')

        async def _emit_lifecycle(state_name: str, payload: dict, detail: Optional[str]) -> None:
            await ws.send_json(
                {
                    'type': 'bridge.lifecycle',
                    'state': state_name,
                    'model': payload.get('voice_model_id') or requested_selector or '',
                    'ready': bool(payload.get('ready')),
                    'availability_status': payload.get('availability_status'),
                    'message': detail or payload.get('availability_reason') or '',
                }
            )

        shared_llm_prepared = bool(selected_chat_model and not agent_model and voice_session_id)
        prepared_model = await ensure_realtime_model_ready(
            selector=requested_selector,
            config=config,
            request_id=req_id,
            on_state=_emit_lifecycle,
            chat_model=selected_chat_model if not agent_model else None,
            tts_vram=tts_vram_pref,
            stt_vram=stt_vram_pref,
            session_id=voice_session_id or None,
            client_id=client_id or None,
        )
        is_gateway_session = prepared_model.get('source') != 'direct_provider'
        is_native_out_session = bool(is_gateway_session and audio_output_mode == 'raw_audio')
        voice_model = prepared_model.get('voice_model_id') or requested_selector
        if is_native_out_session:
            if native_voice_override:
                voice = native_voice_override
            elif native_voice_provided:
                voice = 'default'
            elif tts_voice_override:
                voice = tts_voice_override
            else:
                voice = 'default'
        elif tts_voice_override:
            voice = tts_voice_override
        elif tts_voice_auto and (tts_preset or tts_engine or not override.voice):
            voice = 'default'
        else:
            voice = preliminary_voice or prepared_model.get('default_voice')
        if not voice_model or not voice:
            raise ValueError('Configure the Realtime model, voice, and transcription model')

        if active_user_id in active_calls and active_calls[active_user_id]['conn_token'] == conn_token:
            active_calls[active_user_id]['phase'] = 'connecting'
        await ws.send_json(
            {
                'type': 'bridge.lifecycle',
                'state': 'starting_session',
                'model': voice_model,
                'ready': True,
            }
        )

        async with asyncio.timeout(90):
            async with asyncio.timeout(30):
                is_gateway = prepared_model.get('source') != 'direct_provider'
                rt_extra_params = None
                if is_gateway:
                    rt_extra_params = {'intent': 'require_ready'}
                    if voice_session_id:
                        rt_extra_params['session_id'] = voice_session_id
                    if client_id:
                        rt_extra_params['client_id'] = client_id
                ws_url, headers = await _get_realtime_connection(
                    config,
                    model_override=voice_model,
                    extra_params=rt_extra_params,
                )
                if ENABLE_FORWARD_USER_INFO_HEADERS:
                    headers = include_user_info_headers(headers, user)
                headers['X-Request-ID'] = req_id
                headers['X-Voice-Model-Id'] = voice_model
                if is_gateway:
                    headers['X-Voice-Require-Ready'] = 'true'
                stt_profile = ws.headers.get('x-stt-profile')
                if stt_profile:
                    headers['X-STT-Profile'] = stt_profile
                if stt_model:
                    headers['X-STT-Model'] = stt_model
                if audio_input_mode:
                    headers['X-Audio-Input-Mode'] = audio_input_mode
                if audio_output_mode:
                    headers['X-Audio-Output-Mode'] = audio_output_mode
                if tts_vram_pref is not None:
                    headers['X-TTS-VRAM'] = 'true' if tts_vram_pref else 'false'
                if stt_vram_pref is not None:
                    headers['X-STT-VRAM'] = 'true' if stt_vram_pref else 'false'
                if client_id:
                    headers['X-Voice-Client-ID'] = client_id
                if voice_session_id:
                    headers['X-Voice-Session-ID'] = voice_session_id
                    headers['X-Voice-Mode'] = 'true'
                if selected_chat_model and not agent_model:
                    headers['X-Chat-Model'] = selected_chat_model
                session = await get_session()
                try:
                    upstream = await session.ws_connect(
                        ws_url,
                        headers=headers,
                        ssl=AIOHTTP_CLIENT_SESSION_SSL,
                        heartbeat=20,
                        max_msg_size=MAX_EVENT_BYTES,
                    )
                except aiohttp.WSServerHandshakeError as exc:
                    if exc.status in {401, 403}:
                        raise ValueError(
                            'Realtime provider authentication rejected. Check the credentials and access.'
                        ) from None
                    if exc.status == 404:
                        raise ValueError(
                            'Realtime endpoint not found. Check the API base URL and deployment name.'
                        ) from None
                    raise
            event = await upstream.receive_json()
            if event.get('type') != 'session.created':
                raise ValueError('Provider did not create a voice session')
            custom_prompt = (config.get('audio.realtime.prompt_template') or '').strip()
            default_delegation_prompt = (DEFAULT_REALTIME_CALL_PROMPT_TEMPLATE or '').strip()
            has_custom_prompt = bool(
                custom_prompt
                and custom_prompt != default_delegation_prompt
                and 'generate_chat_completion' not in custom_prompt
            )
            model_params = model_meta_dict.get('params') if isinstance(model_meta_dict, dict) else None
            model_system_prompt = (
                (model_params.get('system') or '').strip() if isinstance(model_params, dict) else ''
            )
            if has_custom_prompt:
                session_instructions = custom_prompt
            elif model_system_prompt:
                session_instructions = f'{model_system_prompt}\n\n{DIRECT_REALTIME_CALL_PROMPT}'
            elif protocol.animation_tools or protocol.enable_ask_user:
                session_instructions = DIRECT_REALTIME_CALL_PROMPT
            else:
                session_instructions = None
            if session_instructions and protocol.animation_tools:
                session_instructions = f'{session_instructions}\n{AVATAR_CALL_INSTRUCTIONS}'

            transcription_cfg = {'model': stt_model or config['audio.realtime.transcription_model']}
            if stt_language:
                transcription_cfg['language'] = stt_language
                transcription_cfg['enforce'] = stt_enforce
            else:
                transcription_cfg['enforce'] = False

            session_tools = list(protocol.animation_tools)
            if protocol.enable_ask_user:
                session_tools.append(ASK_USER_REALTIME_TOOL)

            session_update_payload = {
                'type': 'realtime',
                'output_modalities': ['audio'],
                'audio': {
                    'input': {
                        'format': {'type': 'audio/pcm', 'rate': 24000},
                        'transcription': transcription_cfg,
                        # Wait for the finalized transcript before auto/manual turn actions.
                        'turn_detection': {
                            'type': 'server_vad',
                            # The client pauses playback until speech is confirmed.
                            'interrupt_response': False,
                            'create_response': False,
                        },
                        **({'mode': audio_input_mode} if audio_input_mode else {}),
                        **({'stt_vram': stt_vram_pref} if stt_vram_pref is not None else {}),
                        **(config.get('audio.realtime.input_params') or {}),
                    },
                    'output': (
                        {
                            'format': {'type': 'audio/pcm', 'rate': 24000},
                            'voice': voice,
                            'language': native_language if native_language_provided else tts_language,
                            'mode': 'raw_audio',
                        }
                        if is_native_out_session
                        else {
                            'format': {'type': 'audio/pcm', 'rate': 24000},
                            'voice': voice,
                            'language': tts_language,
                            'enforce': tts_enforce,
                            **({'mode': audio_output_mode} if audio_output_mode else {}),
                            **({'tts_vram': tts_vram_pref} if tts_vram_pref is not None else {}),
                            **({'preset': tts_preset} if tts_preset else {}),
                            **({'engine': tts_engine} if tts_engine else {}),
                            **({'speed': tts_speed_val} if tts_speed_val is not None else {}),
                            **({'pitch': tts_pitch_val} if tts_pitch_val is not None else {}),
                        }
                    ),
                },
                'tools': session_tools,
                'tool_choice': 'auto' if session_tools else 'none',
            }
            if session_instructions:
                session_update_payload['instructions'] = session_instructions

            await upstream.send_json(
                {
                    'type': 'session.update',
                    'session': session_update_payload,
                }
            )
            event = await upstream.receive_json()
            if event.get('type') != 'session.updated':
                raise ValueError('Provider rejected voice configuration. Check model, voice, and transcription model.')
        if active_user_id in active_calls and active_calls[active_user_id]['conn_token'] == conn_token:
            active_calls[active_user_id]['phase'] = 'connected'
        await ws.send_json(
            {
                'type': 'bridge.ready',
                'model': voice_model,
                'chat_model': selected_chat_model,
                'voice': voice,
                'sample_rate': 24000,
            }
        )

        async def client_events():
            while True:
                raw = await ws.receive_text()
                if len(raw.encode()) > MAX_EVENT_BYTES:
                    raise ValueError('Call event is too large')
                event = JSONCodec.loads(raw)
                if event == {'type': 'bridge.ping'}:
                    await ws.send_json({'type': 'bridge.pong'})
                    continue
                try:
                    command = protocol.command(event)
                except (ValueError, TypeError):
                    if not isinstance(event, dict) or event.get('type') != 'conversation.item.truncate':
                        raise
                    await ws.send_json(
                        {'type': 'bridge.error', 'message': 'Invalid audio truncation request', 'fatal': False}
                    )
                    continue
                if event['type'] == 'bridge.result':
                    protocol.requested.add(f'result:{event["call_id"]}')
                for item in command if isinstance(command, list) else [command]:
                    async with asyncio.timeout(5):
                        await upstream.send_json(item)

        async def provider_events():
            async for message in upstream:
                if message.type != aiohttp.WSMsgType.TEXT:
                    raise ValueError('Voice provider connection closed')
                event = message.json()
                if not isinstance(event, dict):
                    raise ValueError('Invalid provider event')
                kind = event.get('type', '')
                if kind == 'error':
                    err_obj = event.get('error') if isinstance(event.get('error'), dict) else {}
                    err_code = str(err_obj.get('code') or event.get('code') or '').strip()
                    if err_code == 'response_cancel_not_active':
                        continue  # Server VAD may finish cancellation before our explicit cancel arrives.
                    if err_code in RECOVERABLE_PROVIDER_ERROR_CODES:
                        log.warning('Recoverable voice provider STT/queue event (%s); keeping call session active.', err_code)
                        async with asyncio.timeout(5):
                            await ws.send_json({
                                'type': 'bridge.error',
                                'message': 'A voice segment could not be transcribed. Please try again.',
                                'fatal': False,
                            })
                        continue
                    # Provider error text can include prompts or credentials.
                    raise ValueError('Voice provider rejected a request')
                command = protocol.observe(event)
                if command:
                    # Clean up before the client can request another response.
                    async with asyncio.timeout(5):
                        await upstream.send_json(command)
                if kind.startswith(('response.', 'conversation.item.', 'input_audio_buffer.', 'ask_user.')):
                    async with asyncio.timeout(5):
                        await ws.send_json(event)
            raise ValueError('Voice provider connection closed')

        async def check_auth():
            # Also limits a call to the provider's one-hour session lifetime.
            for _ in range(60):
                await asyncio.sleep(60)
                current = await get_verified_user_by_token(token, redis)
                if not current or not await Config.get('audio.realtime.enabled'):
                    raise ValueError('Call authorization expired')
                if current.role != 'admin' and not await has_permission(
                    current.id, 'chat.call', await Config.get('user.permissions') or {}
                ):
                    raise ValueError('Call permission revoked')
            raise ValueError('Call session expired. Start a new call.')

        tasks = [asyncio.create_task(fn()) for fn in (client_events, provider_events, check_auth)]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except WebSocketDisconnect:
        pass
    except asyncio.CancelledError:
        raise
    except RealtimePreparationError as exc:
        error_code = exc.code
        if getattr(exc, 'status_code', None) == 409:
            conflict_rejected = True
        log.info('Bridge preparation closed: user_id=%s code=%s', user.id if user else None, exc.code)
        with contextlib.suppress(Exception):
            await ws.send_json({'type': 'bridge.error', 'code': exc.code, 'message': exc.message, 'fatal': True})
    except Exception as exc:
        # Only our own validation errors are safe to show. Never stringify provider exceptions.
        detail = (
            str(exc)
            if type(exc) is ValueError
            # A send can still fail on the provider connection that just closed.
            else 'Voice provider connection closed'
            if isinstance(exc, aiohttp.ClientConnectionResetError)
            else ('Voice connection timed out' if isinstance(exc, TimeoutError) else 'Voice connection failed')
        )
        log.info('Bridge closed: user_id=%s error_type=%s', user.id if user else None, type(exc).__name__)
        with contextlib.suppress(Exception):
            await ws.send_json({'type': 'bridge.error', 'code': error_code, 'message': detail, 'fatal': True})
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        was_superseded = False
        if active_user_id is not None:
            loop_active = _get_loop_state()['active_calls']
            active_entry = loop_active.get(active_user_id)
            if active_entry and active_entry.get('conn_token') == conn_token:
                was_superseded = bool(active_entry.get('superseded'))
                loop_active.pop(active_user_id, None)
        if upstream is not None:
            await upstream.close()
        if (
            shared_llm_prepared
            and is_gateway_session
            and not was_superseded
            and not conflict_rejected
            and voice_session_id
        ):
            with contextlib.suppress(Exception):
                async with asyncio.timeout(5.0):
                    await prepare_shared_voice_llm(
                        mode='realtime',
                        action='release',
                        session_id=voice_session_id,
                        client_id=client_id or None,
                        config=config or None,
                        request_id=req_id or None,
                    )
        with contextlib.suppress(Exception):
            await ws.close()
