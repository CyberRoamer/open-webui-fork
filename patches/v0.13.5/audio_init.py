"""Audio router — TTS speech synthesis and STT transcription endpoints."""

import asyncio
import base64
import hashlib
import html
import io
import logging
import mimetypes
import os
import uuid
import wave
from fnmatch import fnmatch
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlencode, urlsplit, urlunsplit

import aiofiles
import aiohttp
from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from open_webui.config import (
    CACHE_DIR,
    DEFAULT_REALTIME_TTS_PROMPT_TEMPLATE,
    ELEVENLABS_API_BASE_URL,
    WHISPER_COMPUTE_TYPE,
    WHISPER_LANGUAGE,
    WHISPER_MODEL_AUTO_UPDATE,
    WHISPER_MODEL_DIR,
    WHISPER_MULTILINGUAL,
    WHISPER_VAD_FILTER,
)
from open_webui.constants import ERROR_MESSAGES
from open_webui.env import (
    AIOHTTP_CLIENT_SESSION_SSL,
    AIOHTTP_CLIENT_TIMEOUT,
    AIOHTTP_CLIENT_TIMEOUT_MODEL_LIST,
    AIOHTTP_FILE_STREAM_CHUNK_SIZE,
    BYPASS_PYDUB_PREPROCESSING,
    DEVICE_TYPE,
    ENABLE_FORWARD_USER_INFO_HEADERS,
    ENV,
    USE_SLIM,
)
from open_webui.events import EVENTS, publish_event
from open_webui.models.config import Config
from open_webui.routers.audio import realtime
from open_webui.utils.access_control import has_permission
from open_webui.utils.auth import get_admin_user, get_verified_user
from open_webui.utils.headers import include_user_info_headers
from open_webui.utils.json_codec import JSONCodec
from open_webui.utils.misc import strict_match_mime_type
from open_webui.utils.session_pool import get_session
from pydantic import BaseModel, Field

# pydub needs stdlib audioop (gone in 3.13); keep requires-python capped < 3.13
if not USE_SLIM:
    from pydub import AudioSegment
    from pydub.silence import split_on_silence
    from pydub.utils import mediainfo

log = logging.getLogger(__name__)
router = APIRouter()
router.include_router(realtime.router)

# Constants

MAX_FILE_SIZE_MB: int = 20
MAX_FILE_SIZE: int = MAX_FILE_SIZE_MB * 1024 * 1024
AZURE_MAX_FILE_SIZE_MB: int = 200
AZURE_MAX_FILE_SIZE: int = AZURE_MAX_FILE_SIZE_MB * 1024 * 1024

SPEECH_CACHE_DIR = CACHE_DIR / 'audio' / 'speech'
SPEECH_CACHE_DIR.mkdir(parents=True, exist_ok=True)

TTS_CONFIG_KEYS = {
    'OPENAI_API_BASE_URL': 'audio.tts.openai.api_base_url',
    'OPENAI_API_KEY': 'audio.tts.openai.api_key',
    'OPENAI_PARAMS': 'audio.tts.openai.params',
    'API_KEY': 'audio.tts.api_key',
    'ENGINE': 'audio.tts.engine',
    'MODEL': 'audio.tts.model',
    'VOICE': 'audio.tts.voice',
    'REALTIME_TTS_PROMPT_TEMPLATE': 'audio.tts.realtime.prompt_template',
    'SPLIT_ON': 'audio.tts.split_on',
    'AZURE_SPEECH_REGION': 'audio.tts.azure.speech_region',
    'AZURE_SPEECH_BASE_URL': 'audio.tts.azure.speech_base_url',
    'AZURE_SPEECH_OUTPUT_FORMAT': 'audio.tts.azure.speech_output_format',
    'MISTRAL_API_KEY': 'audio.tts.mistral.api_key',
    'MISTRAL_API_BASE_URL': 'audio.tts.mistral.api_base_url',
}

REALTIME_CONFIG_KEYS = {
    'ENABLED': 'audio.realtime.enabled',
    'PROVIDER': 'audio.realtime.provider',
    'AUTH_TYPE': 'audio.realtime.auth_type',
    'OPENAI_API_BASE_URL': 'audio.realtime.openai.api_base_url',
    'OPENAI_API_KEY': 'audio.realtime.openai.api_key',
    'MODEL': 'audio.realtime.model',
    'VOICE': 'audio.realtime.voice',
    'TRANSCRIPTION_MODEL': 'audio.realtime.transcription_model',
    'INPUT_PARAMS': 'audio.realtime.input_params',
    'REALTIME_CALL_PROMPT_TEMPLATE': 'audio.realtime.prompt_template',
}

STT_CONFIG_KEYS = {
    'OPENAI_API_BASE_URL': 'audio.stt.openai.api_base_url',
    'OPENAI_API_KEY': 'audio.stt.openai.api_key',
    'OPENAI_API_REQUEST_FORMAT': 'audio.stt.openai.api_request_format',
    'ENGINE': 'audio.stt.engine',
    'MODEL': 'audio.stt.model',
    'SUPPORTED_CONTENT_TYPES': 'audio.stt.supported_content_types',
    'ALLOWED_EXTENSIONS': 'audio.stt.allowed_extensions',
    'WHISPER_MODEL': 'audio.stt.whisper_model',
    'DEEPGRAM_API_KEY': 'audio.stt.deepgram.api_key',
    'AZURE_API_KEY': 'audio.stt.azure.api_key',
    'AZURE_REGION': 'audio.stt.azure.region',
    'AZURE_LOCALES': 'audio.stt.azure.locales',
    'AZURE_BASE_URL': 'audio.stt.azure.base_url',
    'AZURE_MAX_SPEAKERS': 'audio.stt.azure.max_speakers',
    'MISTRAL_API_KEY': 'audio.stt.mistral.api_key',
    'MISTRAL_API_BASE_URL': 'audio.stt.mistral.api_base_url',
    'MISTRAL_USE_CHAT_COMPLETIONS': 'audio.stt.mistral.use_chat_completions',
}


async def get_config_values(key_map: dict[str, str]) -> dict:
    values = await Config.get_many(*key_map.values())
    return {field: values[storage_key] for field, storage_key in key_map.items() if storage_key in values}


def config_updates(data: dict, key_map: dict[str, str]) -> dict:
    return {key_map[field]: value for field, value in data.items() if field in key_map}


def is_audio_conversion_required(file_path):
    """
    Check if the given audio file needs conversion to mp3.
    """
    SUPPORTED_FORMATS = {'flac', 'm4a', 'mp3', 'mp4', 'mpeg', 'wav', 'webm', 'ogg'}
    SUPPORTED_CODECS = SUPPORTED_FORMATS | {
        'opus',
        'vorbis',
        'mp3float',
        'alac',
        'pcm_s16le',
        'pcm_s24le',
        'pcm_s32le',
        'pcm_f32le',
        'pcm_f64le',
        'pcm_u8',
        'pcm_alaw',
        'pcm_mulaw',
    }

    if not os.path.isfile(file_path):
        log.error(f'File not found: {file_path}')
        return False

    try:
        info = mediainfo(file_path)
        codec_name = info.get('codec_name', '').lower()
        codec_type = info.get('codec_type', '').lower()
        codec_tag_string = info.get('codec_tag_string', '').lower()
        format_name = info.get('format_name', '').lower()

        if codec_name == 'aac' and codec_type == 'audio' and codec_tag_string == 'mp4a':
            # File is AAC/mp4a audio, recommend mp3 conversion
            return True

        # Preserve lossless PCM WAV and WebM/Ogg/Opus/FLAC/MP3 directly without lossy MP3 transcoding
        if codec_name.startswith('pcm_') or codec_name in SUPPORTED_CODECS:
            return False

        # Fallback for container probes that report format_name without codec_name
        if not codec_name and any(fmt in format_name for fmt in ('wav', 'webm', 'ogg', 'flac', 'mp3')):
            return False

        return True
    except Exception as e:
        log.error(f'Error getting audio format: {e}')
        return False


def convert_audio_to_mp3(file_path):
    """Convert audio file to mp3 format."""
    try:
        output_path = os.path.splitext(file_path)[0] + '.mp3'
        audio = AudioSegment.from_file(file_path)
        audio.export(output_path, format='mp3')
        log.info('Converted %s to %s', file_path, output_path)
        return output_path
    except Exception as e:
        log.error(f'Error converting audio file: {e}')
        return None


def transcode_audio_to_mp3(audio_data: bytes, content_type_header: str, output_path: str) -> bool:
    """
    Transcode audio bytes to MP3 if the Content-Type indicates a non-MP3 format.

    Handles raw PCM audio (e.g. Gemini-TTS via OpenRouter/LiteLLM) by parsing
    optional rate/channels from the Content-Type params, defaulting to 24kHz,
    16-bit, mono. For other non-MP3 formats, uses pydub auto-detection.

    Returns True if transcoding was performed, False if the data is already MP3.
    Respects BYPASS_PYDUB_PREPROCESSING — when set, writes raw bytes and logs a warning.
    """
    mime_type = content_type_header.split(';')[0].strip().lower()

    if mime_type in ('audio/mpeg', 'audio/mp3'):
        return False

    if BYPASS_PYDUB_PREPROCESSING:
        log.warning(
            f'TTS returned {mime_type} but BYPASS_PYDUB_PREPROCESSING is set; writing raw audio without transcoding'
        )
        return False

    if mime_type in ('audio/pcm', 'audio/l16', 'audio/raw'):
        # Parse optional rate/channels from Content-Type params,
        # default: 24kHz, 16-bit, mono (standard for Gemini TTS).
        ct_params = {}
        for part in content_type_header.split(';')[1:]:
            key_val = part.strip().split('=')
            if len(key_val) == 2:
                ct_params[key_val[0].strip().lower()] = key_val[1].strip()

        sample_rate = int(ct_params.get('rate', 24000))
        channels = int(ct_params.get('channels', 1))

        audio_segment = AudioSegment.from_raw(
            io.BytesIO(audio_data),
            sample_width=2,
            frame_rate=sample_rate,
            channels=channels,
        )
    else:
        audio_segment = AudioSegment.from_file(io.BytesIO(audio_data))

    audio_segment.export(str(output_path), format='mp3')
    log.info('Transcoded %s audio to MP3: %s', mime_type, output_path)
    return True


def set_faster_whisper_model(model: str, auto_update: bool = False):
    if USE_SLIM:
        raise HTTPException(503, 'Configure an external speech-to-text engine. Local Whisper is unavailable in slim.')
    whisper_model = None
    if model:
        from faster_whisper import WhisperModel

        faster_whisper_kwargs = {
            'model_size_or_path': model,
            'device': DEVICE_TYPE if DEVICE_TYPE and DEVICE_TYPE == 'cuda' else 'cpu',
            'compute_type': WHISPER_COMPUTE_TYPE,
            'download_root': WHISPER_MODEL_DIR,
            'local_files_only': not auto_update,
        }

        try:
            whisper_model = WhisperModel(**faster_whisper_kwargs)
        except Exception:
            log.warning('WhisperModel initialization failed, attempting download with local_files_only=False')
            faster_whisper_kwargs['local_files_only'] = False
            whisper_model = WhisperModel(**faster_whisper_kwargs)
    return whisper_model


class TTSConfigForm(BaseModel):
    OPENAI_API_BASE_URL: str
    OPENAI_API_KEY: str
    OPENAI_PARAMS: Optional[dict] = None
    API_KEY: str
    ENGINE: str
    MODEL: str
    VOICE: str
    REALTIME_TTS_PROMPT_TEMPLATE: Optional[str] = None
    SPLIT_ON: str
    AZURE_SPEECH_REGION: str
    AZURE_SPEECH_BASE_URL: str
    AZURE_SPEECH_OUTPUT_FORMAT: str
    MISTRAL_API_KEY: str
    MISTRAL_API_BASE_URL: str


class STTConfigForm(BaseModel):
    OPENAI_API_BASE_URL: str
    OPENAI_API_KEY: str
    OPENAI_API_REQUEST_FORMAT: str = 'multipart'
    ENGINE: str
    MODEL: str
    SUPPORTED_CONTENT_TYPES: list[str] = []
    ALLOWED_EXTENSIONS: list[str] = []
    WHISPER_MODEL: str
    DEEPGRAM_API_KEY: str
    AZURE_API_KEY: str
    AZURE_REGION: str
    AZURE_LOCALES: str
    AZURE_BASE_URL: str
    AZURE_MAX_SPEAKERS: str
    MISTRAL_API_KEY: str
    MISTRAL_API_BASE_URL: str
    MISTRAL_USE_CHAT_COMPLETIONS: bool


class RealtimeConfigForm(BaseModel):
    ENABLED: bool = False
    PROVIDER: Literal['openai', 'azure'] = 'openai'
    AUTH_TYPE: Literal['api_key', 'microsoft_entra_id'] = 'api_key'
    OPENAI_API_BASE_URL: str = 'https://api.openai.com/v1'
    OPENAI_API_KEY: str = ''
    MODEL: str = Field(default='gpt-realtime-2.1-mini', min_length=1, max_length=200)
    VOICE: str = Field(default='marin', min_length=1, max_length=200)
    TRANSCRIPTION_MODEL: str = Field(default='gpt-transcribe', min_length=1, max_length=200)
    INPUT_PARAMS: Optional[dict] = None
    REALTIME_CALL_PROMPT_TEMPLATE: Optional[str] = None


class AudioConfigUpdateForm(BaseModel):
    tts: TTSConfigForm
    stt: STTConfigForm
    realtime: Optional[RealtimeConfigForm] = None


@router.get('/config')
async def get_audio_config(request: Request, user=Depends(get_admin_user)):
    return {
        'realtime': await get_config_values(REALTIME_CONFIG_KEYS),
        'tts': await get_config_values(TTS_CONFIG_KEYS),
        'stt': await get_config_values(STT_CONFIG_KEYS),
    }


@router.post('/config/update')
async def update_audio_config(request: Request, form_data: AudioConfigUpdateForm, user=Depends(get_admin_user)):
    if USE_SLIM:
        current = await Config.get_many('audio.stt.engine', 'audio.tts.engine')
        if form_data.stt.ENGINE == '' and current.get('audio.stt.engine') != '':
            raise HTTPException(400, 'Local Whisper is unavailable in slim. Select an external speech-to-text engine.')
        if form_data.tts.ENGINE == 'transformers' and current.get('audio.tts.engine') != 'transformers':
            raise HTTPException(400, 'Local TTS is unavailable in slim. Select an external text-to-speech engine.')
    await Config.upsert(
        {
            **(
                config_updates(form_data.realtime.model_dump(exclude_unset=True), REALTIME_CONFIG_KEYS)
                if form_data.realtime
                else {}
            ),
            **config_updates(form_data.tts.model_dump(exclude_unset=True), TTS_CONFIG_KEYS),
            **config_updates(form_data.stt.model_dump(exclude_unset=True), STT_CONFIG_KEYS),
        }
    )

    if form_data.stt.ENGINE == '' and not USE_SLIM:
        request.app.state.faster_whisper_model = await asyncio.to_thread(
            set_faster_whisper_model, form_data.stt.WHISPER_MODEL, WHISPER_MODEL_AUTO_UPDATE
        )
    else:
        request.app.state.faster_whisper_model = None

    config = await get_audio_config(request, user)
    await publish_event(
        request,
        EVENTS.CONFIG_UPDATED,
        actor=user,
        subject_id='audio',
        data={
            'tts_engine': config.get('tts', {}).get('ENGINE'),
            'stt_engine': config.get('stt', {}).get('ENGINE'),
        },
    )
    return config


def load_speech_pipeline(request):
    if USE_SLIM:
        raise HTTPException(503, 'Configure an external text-to-speech engine. Local TTS is unavailable in slim.')
    from datasets import load_dataset
    from transformers import pipeline

    if request.app.state.speech_synthesiser is None:
        request.app.state.speech_synthesiser = pipeline('text-to-speech', 'microsoft/speecht5_tts')

    if request.app.state.speech_speaker_embeddings_dataset is None:
        request.app.state.speech_speaker_embeddings_dataset = load_dataset(
            'Matthijs/cmu-arctic-xvectors', split='validation'
        )


async def _raise_tts_error(exc: Exception, r=None) -> None:
    """Raise a standardised HTTPException from a TTS provider failure."""
    if isinstance(exc, HTTPException):
        raise exc
    code = r.status if r is not None and r.status >= 400 else 500
    # LICENSE covers this Open WebUI error identifier.
    # Do not alter, remove, obscure, or replace it except as LICENSE permits:
    # https://docs.openwebui.com/license.
    detail = 'Open WebUI: Server Connection Error'
    if r is not None:
        try:
            res = await r.json()
            if 'error' in res:
                msg = res['error']
                detail = f'External: {msg.get("message", msg) if isinstance(msg, dict) else msg}'
            elif 'message' in res:
                detail = f'External: {res["message"]}'
        except Exception:
            detail = f'External: {exc}'
    raise HTTPException(status_code=code, detail=detail)


async def _write_tts_cache(
    file_path: Path,
    audio: bytes,
    body_path: Path,
    payload: dict,
    content_type: str = 'audio/mpeg',
) -> None:
    """Persist audio + request metadata to the speech cache."""
    if USE_SLIM:
        mime_type = content_type.split(';')[0].strip().lower()
        if mime_type not in {
            'audio/mpeg',
            'audio/mp3',
            'audio/wav',
            'audio/x-wav',
            'audio/ogg',
            'audio/opus',
            'audio/webm',
            'audio/flac',
            'audio/aac',
            'audio/mp4',
        }:
            raise HTTPException(
                502,
                f'TTS returned unsupported format {mime_type}. Configure the provider to return MP3, WAV, Ogg, or another browser-playable audio format.',
            )
        async with aiofiles.open(file_path.with_suffix('.mime'), 'w') as f:
            await f.write(content_type)
    async with aiofiles.open(file_path, 'wb') as f:
        await f.write(audio)
    async with aiofiles.open(body_path, 'w') as f:
        await f.write(JSONCodec.dumps(payload))


async def _tts_openai(request, payload, file_path, file_body_path, user):
    """Generate speech via an OpenAI-compatible TTS endpoint."""
    raw_model = payload.get('model')
    if not isinstance(raw_model, str) or not raw_model.strip():
        payload['model'] = await Config.get('audio.tts.model')
    else:
        payload['model'] = raw_model.strip()
    if not payload.get('voice'):
        payload['voice'] = await Config.get('audio.tts.voice')
    payload = {**payload, **(await Config.get('audio.tts.openai.params') or {})}
    api_key = await Config.get('audio.tts.openai.api_key')
    api_base_url = await Config.get('audio.tts.openai.api_base_url')

    voice_sid = (request.headers.get('x-voice-session-id') or '').strip()
    voice_cid = (request.headers.get('x-voice-client-id') or '').strip()
    is_voice_hdr = (request.headers.get('x-voice-mode') or '').strip().lower() in ('1', 'true', 'yes')
    if voice_sid:
        payload['voice_session_id'] = voice_sid
        payload['is_voice_session'] = True
    elif is_voice_hdr:
        payload['is_voice_session'] = True

    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {api_key}',
        'X-Request-ID': (
            request.headers.get('x-request-id')
            or request.headers.get('x-correlation-id')
            or f'owui-tts-{uuid.uuid4().hex[:16]}'
        ),
    }
    if voice_sid:
        headers['X-Voice-Session-ID'] = voice_sid
    if voice_cid:
        headers['X-Voice-Client-ID'] = voice_cid
    if voice_sid or is_voice_hdr:
        headers['X-Voice-Mode'] = 'true'
    if ENABLE_FORWARD_USER_INFO_HEADERS:
        headers = include_user_info_headers(headers, user)

    r = None
    try:
        session = await get_session()
        r = await session.post(
            url=f'{api_base_url}/audio/speech',
            json=payload,
            headers=headers,
            ssl=AIOHTTP_CLIENT_SESSION_SSL,
        )
        r.raise_for_status()

        audio_data = await r.read()
        content_type = r.headers.get('Content-Type', 'audio/mpeg')

        if USE_SLIM:
            await _write_tts_cache(file_path, audio_data, file_body_path, payload, content_type)
            return FileResponse(file_path, media_type=content_type)

        if not await asyncio.to_thread(transcode_audio_to_mp3, audio_data, content_type, file_path):
            async with aiofiles.open(file_path, 'wb') as f:
                await f.write(audio_data)

        async with aiofiles.open(file_body_path, 'w') as f:
            await f.write(JSONCodec.dumps(payload))

        return FileResponse(file_path)
    except Exception as exc:
        log.exception(exc)
        await _raise_tts_error(exc, r)


async def _tts_openai_realtime(request, payload, file_path, file_body_path, user):
    """Generate speech via the OpenAI Realtime API."""
    api_key = await Config.get('audio.tts.openai.api_key')
    if not isinstance(api_key, str) or not api_key.strip():
        raise HTTPException(400, 'Configure an OpenAI Realtime API key.')
    url = urlsplit(payload['api_base_url'])
    ws_url = urlunsplit(
        (
            'wss' if url.scheme == 'https' else 'ws',
            url.netloc,
            f'{url.path}/realtime',
            urlencode({'model': payload['model']}),
            '',
        )
    )
    headers = {'Authorization': f'Bearer {api_key}'}
    if ENABLE_FORWARD_USER_INFO_HEADERS:
        headers = include_user_info_headers(headers, user)

    try:
        async with asyncio.timeout(120):
            session = await get_session()
            async with asyncio.timeout(15):
                ws = await session.ws_connect(ws_url, headers=headers, ssl=AIOHTTP_CLIENT_SESSION_SSL)
            async with ws:
                pcm = bytearray()
                response_id = None
                async for message in ws:
                    if message.type == aiohttp.WSMsgType.ERROR:
                        raise HTTPException(502, 'OpenAI Realtime WebSocket failed.')
                    if message.type != aiohttp.WSMsgType.TEXT:
                        continue
                    event = message.json()
                    event_type = event['type']
                    if event_type == 'error':
                        # Provider messages may contain input text or credentials.
                        raise HTTPException(502, 'OpenAI Realtime rejected synthesis. Check the model, voice, and key.')
                    if event_type == 'session.created':
                        await ws.send_json(
                            {
                                'type': 'session.update',
                                'session': {
                                    'type': 'realtime',
                                    'output_modalities': ['audio'],
                                    'audio': {
                                        'input': {'turn_detection': None, 'transcription': None},
                                        'output': {
                                            'format': {'type': 'audio/pcm', 'rate': 24000},
                                            'voice': payload['voice'],
                                        },
                                    },
                                    'tools': [],
                                    'tool_choice': 'none',
                                    'instructions': payload['instructions'],
                                },
                            }
                        )
                    elif event_type == 'session.updated':
                        await ws.send_json(
                            {
                                'type': 'response.create',
                                'response': {
                                    'conversation': 'none',
                                    'output_modalities': ['audio'],
                                    'tools': [],
                                    'tool_choice': 'none',
                                    'instructions': payload['instructions'],
                                    'input': [
                                        {
                                            'type': 'message',
                                            'role': 'user',
                                            'content': [{'type': 'input_text', 'text': payload['input']}],
                                        }
                                    ],
                                },
                            }
                        )
                    elif event_type == 'response.created':
                        response_id = event['response']['id']
                    elif event_type == 'response.output_audio.delta' and response_id:
                        if event.get('response_id') == response_id:
                            pcm.extend(base64.b64decode(event['delta'], validate=True))
                    elif event_type == 'response.done' and response_id:
                        response = event['response']
                        if response['id'] != response_id:
                            continue
                        if response['status'] != 'completed':
                            raise HTTPException(502, 'OpenAI Realtime speech generation did not complete.')
                        if not pcm or len(pcm) % 2:
                            raise HTTPException(502, 'OpenAI Realtime returned empty or invalid PCM audio.')
                        break
                else:
                    raise HTTPException(502, 'OpenAI Realtime closed before speech generation completed.')
    except TimeoutError:
        raise HTTPException(504, 'OpenAI Realtime speech synthesis timed out.') from None
    except aiohttp.WSServerHandshakeError as exc:
        raise HTTPException(502, f'OpenAI Realtime connection rejected (HTTP {exc.status}).') from None
    except aiohttp.ClientError:
        raise HTTPException(502, 'Could not connect to OpenAI Realtime.') from None
    except (ValueError, KeyError, TypeError):
        raise HTTPException(502, 'OpenAI Realtime returned invalid audio or event data.') from None

    audio = io.BytesIO()
    with wave.open(audio, 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(pcm)

    # Publish only complete files; simultaneous requests may synthesize the same cache key.
    temporary_path = file_path.with_name(f'{file_path.name}.{uuid.uuid4().hex}.tmp')
    try:
        async with aiofiles.open(temporary_path, 'wb') as f:
            await f.write(audio.getvalue())
        os.replace(temporary_path, file_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return FileResponse(file_path, media_type='audio/wav')


async def _tts_elevenlabs(request, payload, file_path, file_body_path, user):
    """Generate speech via the ElevenLabs TTS API."""
    voice_id = (payload.get('voice') or '').strip()
    if not voice_id:
        raise HTTPException(status_code=400, detail='Invalid voice id')

    available_voices = await get_available_voices(request)
    if available_voices and voice_id not in available_voices:
        raise HTTPException(status_code=400, detail='Invalid voice id')

    r = None
    try:
        session = await get_session()
        async with session.post(
            f'{ELEVENLABS_API_BASE_URL}/v1/text-to-speech/{voice_id}',
            json={
                'text': payload['input'],
                'model_id': await Config.get('audio.tts.model'),
                'voice_settings': {'stability': 0.5, 'similarity_boost': 0.5},
            },
            headers={
                'Accept': 'audio/mpeg',
                'Content-Type': 'application/json',
                'xi-api-key': await Config.get('audio.tts.api_key'),
            },
            ssl=AIOHTTP_CLIENT_SESSION_SSL,
        ) as r:
            r.raise_for_status()
            content_type = r.headers.get('Content-Type', 'audio/mpeg')
            await _write_tts_cache(file_path, await r.read(), file_body_path, payload, content_type)
        return FileResponse(file_path, media_type=content_type if USE_SLIM else None)
    except Exception as exc:
        log.exception(exc)
        await _raise_tts_error(exc, r)


async def _tts_azure(request, payload, file_path, file_body_path, user):
    """Generate speech via Azure Cognitive Services TTS."""
    az_region = await Config.get('audio.tts.azure.speech_region') or 'eastus'
    az_base = await Config.get('audio.tts.azure.speech_base_url')
    language = payload.get('voice') or await Config.get('audio.tts.voice')
    locale = '-'.join(language.split('-')[:2])
    output_format = await Config.get('audio.tts.azure.speech_output_format')

    ssml = (
        f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{html.escape(locale)}">'
        f'<voice name="{html.escape(language)}">{html.escape(payload["input"])}</voice>'
        f'</speak>'
    )

    r = None
    try:
        session = await get_session()
        async with session.post(
            (az_base or f'https://{az_region}.tts.speech.microsoft.com') + '/cognitiveservices/v1',
            headers={
                'Ocp-Apim-Subscription-Key': await Config.get('audio.tts.api_key'),
                'Content-Type': 'application/ssml+xml',
                'X-Microsoft-OutputFormat': output_format,
            },
            data=ssml,
            ssl=AIOHTTP_CLIENT_SESSION_SSL,
        ) as r:
            r.raise_for_status()
            content_type = r.headers.get('Content-Type', 'audio/mpeg')
            await _write_tts_cache(file_path, await r.read(), file_body_path, payload, content_type)
        return FileResponse(file_path, media_type=content_type if USE_SLIM else None)
    except Exception as exc:
        log.exception(exc)
        await _raise_tts_error(exc, r)


async def _tts_transformers(request, payload, file_path, file_body_path, user):
    """Generate speech via the local HuggingFace SpeechT5 pipeline (thread-offloaded)."""
    if USE_SLIM:
        raise HTTPException(503, 'Configure an external text-to-speech engine. Local TTS is unavailable in slim.')
    import soundfile as sf
    import torch

    await asyncio.to_thread(load_speech_pipeline, request)

    embeddings = request.app.state.speech_speaker_embeddings_dataset
    model_name = await Config.get('audio.tts.model')

    idx = 6799
    try:
        idx = embeddings['filename'].index(model_name)
    except (ValueError, KeyError):
        log.debug('Speaker embedding not found for %s, using default index %s', model_name, idx)

    def _run_pipeline():
        speaker_embedding = torch.tensor(embeddings[idx]['xvector']).unsqueeze(0)
        wav = request.app.state.speech_synthesiser(
            payload['input'],  # raw text to synthesize
            forward_params={
                'speaker_embeddings': speaker_embedding,
            },
        )
        sf.write(str(file_path), wav['audio'], samplerate=wav['sampling_rate'])

    await asyncio.to_thread(_run_pipeline)

    # Audio file already written by sf.write; just persist the request metadata.
    async with aiofiles.open(file_body_path, 'w') as f:
        await f.write(JSONCodec.dumps(payload))
    return FileResponse(file_path)


async def _tts_mistral(request, payload, file_path, file_body_path, user):
    """Generate speech via the Mistral TTS API."""
    api_key = await Config.get('audio.tts.mistral.api_key')
    api_base_url = await Config.get('audio.tts.mistral.api_base_url') or 'https://api.mistral.ai/v1'

    if not api_key:
        raise HTTPException(status_code=400, detail='Mistral API key is required for Mistral TTS')

    r = None
    try:
        session = await get_session()
        r = await session.post(
            url=f'{api_base_url}/audio/speech',
            json={
                'input': payload.get('input', ''),  # text to synthesize
                'model': await Config.get('audio.tts.model') or 'voxtral-mini-tts-2603',
                'voice_id': payload.get('voice', ''),
                'response_format': 'mp3',
            },
            headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {api_key}',
            },
            ssl=AIOHTTP_CLIENT_SESSION_SSL,
        )
        r.raise_for_status()

        res = await r.json()
        audio_b64 = res.get('audio_data', '')
        if not audio_b64:
            raise ValueError('No audio_data in Mistral TTS response')

        await _write_tts_cache(file_path, base64.b64decode(audio_b64), file_body_path, payload)
        return FileResponse(file_path)
    except Exception as exc:
        log.exception(exc)
        await _raise_tts_error(exc, r)


# Dispatcher map: engine name -> handler
_TTS_ENGINES = {
    'openai': _tts_openai,
    'openai-realtime': _tts_openai_realtime,
    'elevenlabs': _tts_elevenlabs,
    'azure': _tts_azure,
    'transformers': _tts_transformers,
    'mistral': _tts_mistral,
}


@router.post('/speech')
async def speech(request: Request, user=Depends(get_verified_user)):
    engine = await Config.get('audio.tts.engine')
    if USE_SLIM and engine in ('', 'transformers'):
        raise HTTPException(503, 'Configure an external text-to-speech engine.')
    if engine == '':
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=ERROR_MESSAGES.NOT_FOUND,
        )

    if user.role != 'admin' and not await has_permission(user.id, 'chat.tts', await Config.get('user.permissions')):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ERROR_MESSAGES.ACCESS_PROHIBITED,
        )

    body = await request.body()
    payload = None
    if engine == 'openai-realtime':
        try:
            payload = JSONCodec.loads(body)
        except (ValueError, TypeError):
            raise HTTPException(400, 'Invalid JSON payload') from None
        if not isinstance(payload, dict):
            raise HTTPException(400, 'Speech payload must be an object.')
        text = payload.get('input')
        if not isinstance(text, str) or not text.strip():
            raise HTTPException(400, 'Speech input must be nonempty text.')
        model = await Config.get('audio.tts.model')
        voice = payload.get('voice') or await Config.get('audio.tts.voice')
        base_url = await Config.get('audio.tts.openai.api_base_url')
        if not all(isinstance(value, str) and value.strip() for value in (model, voice, base_url)):
            raise HTTPException(400, 'Configure the OpenAI Realtime model, voice, and API base URL.')
        base_url = base_url.strip().rstrip('/')
        try:
            url = urlsplit(base_url)
            valid = (
                url.scheme in ('http', 'https')
                and url.hostname
                and not (url.username or url.password or url.query or url.fragment)
            )
            url.port  # Validate a configured port before connecting.
        except ValueError:
            valid = False
        if not valid:
            raise HTTPException(400, 'OpenAI Realtime requires an HTTP(S) API base URL without credentials or a query.')
        payload = {'input': text, 'model': model.strip(), 'voice': voice.strip(), 'api_base_url': base_url}
        payload['instructions'] = (
            await Config.get('audio.tts.realtime.prompt_template') or DEFAULT_REALTIME_TTS_PROMPT_TEMPLATE
        )
        name = hashlib.sha256(JSONCodec.dumps({'engine': engine, **payload}).encode('utf-8')).hexdigest()
    else:
        name = hashlib.sha256(
            body
            + str(engine).encode('utf-8')
            + str(await Config.get('audio.tts.model')).encode('utf-8')
            + (b':slim' if USE_SLIM else b'')
        ).hexdigest()

    extension = 'wav' if engine == 'openai-realtime' else 'mp3'
    file_path = SPEECH_CACHE_DIR.joinpath(f'{name}.{extension}')
    file_body_path = SPEECH_CACHE_DIR.joinpath(f'{name}.json')

    # Return cached result if available
    if file_path.is_file():
        await publish_event(
            request,
            EVENTS.AUDIO_SPEECH_REQUESTED,
            actor=user,
            subject_id=name,
            data={'engine': engine, 'cached': True},
        )
        content_type = 'audio/wav' if engine == 'openai-realtime' else None
        if USE_SLIM and engine != 'openai-realtime':
            async with aiofiles.open(file_path.with_suffix('.mime')) as f:
                content_type = await f.read()
        return FileResponse(file_path, media_type=content_type)

    if payload is None:
        try:
            payload = JSONCodec.loads(body)
        except Exception as exc:
            log.exception(exc)
            raise HTTPException(status_code=400, detail='Invalid JSON payload')

    handler = _TTS_ENGINES.get(engine)
    if handler is None:
        raise HTTPException(status_code=400, detail=f'Unsupported TTS engine: {engine}')

    response = await handler(request, payload, file_path, file_body_path, user)
    await publish_event(
        request,
        EVENTS.AUDIO_SPEECH_REQUESTED,
        actor=user,
        subject_id=name,
        data={
            'engine': engine,
            'model': payload.get('model'),
            **({'input_preview': str(payload.get('input', ''))[:300]} if engine != 'openai-realtime' else {}),
            'cached': False,
        },
    )
    return response


async def _transcribe_whisper(request, file_path, languages, file_dir, id):
    if request.app.state.faster_whisper_model is None:
        request.app.state.faster_whisper_model = await asyncio.to_thread(
            set_faster_whisper_model, await Config.get('audio.stt.whisper_model')
        )

    model = request.app.state.faster_whisper_model

    def _run():
        segments, info = model.transcribe(
            file_path,
            beam_size=5,
            vad_filter=WHISPER_VAD_FILTER,
            language=languages[0],
            multilingual=WHISPER_MULTILINGUAL,
        )
        log.info("Detected language '%s' with probability %f", info.language, info.language_probability)
        return ''.join([segment.text for segment in list(segments)])

    transcript = await asyncio.to_thread(_run)
    data = {'text': transcript.strip()}

    async with aiofiles.open(os.path.join(file_dir, f'{id}.json'), 'w') as f:
        await f.write(JSONCodec.dumps(data))

    log.debug(data)
    return data


async def _transcribe_openai(request, file_path, filename, languages, file_dir, id, user=None, metadata=None):
    """Transcribe audio via an OpenAI-compatible STT endpoint."""
    r = None
    try:
        session = await get_session()
        api_key = await Config.get('audio.stt.openai.api_key')
        api_base_url = await Config.get('audio.stt.openai.api_base_url')
        request_format = (await Config.get('audio.stt.openai.api_request_format') or 'multipart').lower()

        metadata = metadata or {}
        voice_sid = str(metadata.get('voice_session_id') or request.headers.get('x-voice-session-id') or '').strip()
        voice_cid = str(request.headers.get('x-voice-client-id') or '').strip()
        is_voice_hdr = bool(voice_sid) or (request.headers.get('x-voice-mode') or '').strip().lower() in ('1', 'true', 'yes')
        headers = {
            'Authorization': f'Bearer {api_key}',
            'X-Request-ID': (
                request.headers.get('x-request-id')
                or request.headers.get('x-correlation-id')
                or f'owui-stt-{uuid.uuid4().hex[:16]}'
            ),
        }
        if voice_sid:
            headers['X-Voice-Session-ID'] = voice_sid
        if voice_cid:
            headers['X-Voice-Client-ID'] = voice_cid
        if is_voice_hdr:
            headers['X-Voice-Mode'] = 'true'

        stt_profile = request.headers.get('x-stt-profile')
        if stt_profile:
            headers['X-STT-Profile'] = stt_profile
        stt_model = metadata.get('stt_model') or request.headers.get('x-stt-model')
        if stt_model:
            headers['X-STT-Model'] = str(stt_model).strip()
        if user and ENABLE_FORWARD_USER_INFO_HEADERS:
            headers = include_user_info_headers(headers, user)

        if metadata.get('speech_coach'):
            try:
                coach_form = aiohttp.FormData()
                coach_form.add_field('model', str(await Config.get('audio.stt.model') or 'whisper-1'))
                if stt_model:
                    coach_form.add_field('stt_model', str(stt_model).strip())
                if voice_sid:
                    coach_form.add_field('voice_session_id', voice_sid)
                coach_mode = (metadata.get('speech_coach_mode') or 'interactive').strip().lower()
                is_practice = coach_mode == 'practice' or bool(metadata.get('reference_text'))
                if is_practice:
                    coach_api_mode = 'pronunciation'
                elif coach_mode == 'passive':
                    coach_api_mode = 'passive'
                else:
                    coach_api_mode = 'speaking_practice'
                coach_form.add_field('mode', coach_api_mode)
                raw_req_lang = languages[0] if languages else None
                if isinstance(raw_req_lang, str) and raw_req_lang.strip().lower() in ('', 'auto', 'detect', 'automatic'):
                    raw_req_lang = None
                # Only fall back to Coach target_language automatically during explicit practice exercises;
                # interactive/passive conversation stays on Auto detection when STT language is Auto.
                req_lang = raw_req_lang or (metadata.get('target_language') if is_practice else None)
                if req_lang:
                    coach_form.add_field('language', str(req_lang))
                    if metadata.get('enforce_language') and str(metadata.get('enforce_language')).strip().lower() in ('1', 'true', 'yes', 'on'):
                        coach_form.add_field('enforce_language', 'true')
                if metadata.get('target_language'):
                    coach_form.add_field('target_language', str(metadata.get('target_language')))
                if metadata.get('reference_text'):
                    coach_form.add_field('reference_text', str(metadata.get('reference_text')))

                async def coach_audio_chunks():
                    async with aiofiles.open(file_path, 'rb') as audio_file:
                        while chunk := await audio_file.read(AIOHTTP_FILE_STREAM_CHUNK_SIZE):
                            yield chunk

                guessed_mime, _ = mimetypes.guess_type(filename)
                coach_form.add_field(
                    'file',
                    coach_audio_chunks(),
                    filename=filename,
                    content_type=guessed_mime or 'application/octet-stream',
                )
                r = await session.post(
                    url=f'{api_base_url}/audio/speech-analysis',
                    headers=headers,
                    data=coach_form,
                    ssl=AIOHTTP_CLIENT_SESSION_SSL,
                )
                if r.status == 200:
                    analysis = await r.json()
                    data = {
                        'text': (analysis.get('transcript') or analysis.get('text') or '').strip(),
                        'speech_analysis': analysis,
                    }
                    lang_info = analysis.get('language')
                    if isinstance(lang_info, dict) and lang_info.get('detected'):
                        data['language'] = lang_info.get('detected')
                    async with aiofiles.open(os.path.join(file_dir, f'{id}.json'), 'w') as f:
                        await f.write(JSONCodec.dumps(data))
                    return data
            except Exception as coach_exc:
                log.warning('Speech Coach /audio/speech-analysis fallback to /transcriptions: %s', coach_exc)

        for language in languages:
            payload = {'model': await Config.get('audio.stt.model')}
            if stt_model:
                payload['stt_model'] = str(stt_model).strip()
            if voice_sid:
                payload['voice_session_id'] = voice_sid
            if language and str(language).strip().lower() not in ('auto', 'detect', 'automatic'):
                payload['language'] = str(language).strip()
                if metadata.get('enforce_language') and str(metadata.get('enforce_language')).strip().lower() in ('1', 'true', 'yes', 'on'):
                    payload['enforce_language'] = 'true'
            if metadata.get('speech_coach'):
                payload['speech_coach'] = 'true'
                payload['response_format'] = 'verbose_json'
            if metadata.get('speech_coach_mode'):
                payload['speech_coach_mode'] = metadata.get('speech_coach_mode')
            if metadata.get('target_language'):
                payload['target_language'] = metadata.get('target_language')
            if metadata.get('reference_text'):
                payload['reference_text'] = metadata.get('reference_text')

            if request_format == 'json':
                ext = os.path.splitext(filename)[1].lower().lstrip('.') or 'wav'
                async with aiofiles.open(file_path, 'rb') as f:
                    payload['input_audio'] = {
                        'data': base64.b64encode(await f.read()).decode('utf-8'),
                        'format': 'ogg' if ext == 'oga' else ext,
                    }

                r = await session.post(
                    url=f'{api_base_url}/audio/transcriptions',
                    headers={**headers, 'Content-Type': 'application/json'},
                    json=payload,
                    ssl=AIOHTTP_CLIENT_SESSION_SSL,
                )
            else:
                form_data = aiohttp.FormData()
                for key, value in payload.items():
                    form_data.add_field(key, str(value))

                async def audio_chunks():
                    async with aiofiles.open(file_path, 'rb') as audio_file:
                        while chunk := await audio_file.read(AIOHTTP_FILE_STREAM_CHUNK_SIZE):
                            yield chunk

                guessed_mime, _ = mimetypes.guess_type(filename)
                form_data.add_field(
                    'file',
                    audio_chunks(),
                    filename=filename,
                    content_type=guessed_mime or 'application/octet-stream',
                )

                r = await session.post(
                    url=f'{api_base_url}/audio/transcriptions',
                    headers=headers,
                    data=form_data,
                    ssl=AIOHTTP_CLIENT_SESSION_SSL,
                )
            if r.status == 200:
                break

        # raise_for_status releases the response, so read the error body first
        await r.read()
        r.raise_for_status()
        data = await r.json()

        async with aiofiles.open(os.path.join(file_dir, f'{id}.json'), 'w') as f:
            await f.write(JSONCodec.dumps(data))
        return data
    except Exception as e:
        log.exception(e)
        detail = None
        if r is not None:
            try:
                res = await r.json()
                if 'error' in res:
                    detail = f'External: {res["error"].get("message", "")}'
                else:
                    detail = f'External: {e}'
            except Exception:
                detail = f'External: {e}'
        # LICENSE covers this Open WebUI error identifier.
        # Do not alter, remove, obscure, or replace it except as LICENSE permits:
        # https://docs.openwebui.com/license.
        raise Exception(detail if detail else 'Open WebUI: Server Connection Error')


async def _transcribe_deepgram(request, file_path, languages, file_dir, id):
    """Transcribe audio via the Deepgram listen API with language fallback."""
    content_type = mimetypes.guess_type(file_path)[0] or 'audio/wav'

    async with aiofiles.open(file_path, 'rb') as f:
        audio_bytes = await f.read()

    api_key = await Config.get('audio.stt.deepgram.api_key')
    stt_model = await Config.get('audio.stt.model')

    r = None
    try:
        session = await get_session()
        for lang in languages:
            query: dict = {'smart_format': 'true'}
            if stt_model:
                query['model'] = stt_model
            if lang:
                query['language'] = lang

            r = await session.post(
                'https://api.deepgram.com/v1/listen',
                headers={'Authorization': f'Token {api_key}', 'Content-Type': content_type},
                params=query,
                data=audio_bytes,
                ssl=AIOHTTP_CLIENT_SESSION_SSL,
            )
            if r.status == 200:
                break

        await r.read()
        r.raise_for_status()
        body = await r.json()

        # Parse the Deepgram response structure
        try:
            transcript = body['results']['channels'][0]['alternatives'][0].get('transcript', '').strip()
        except (KeyError, IndexError) as exc:
            log.error(f'Malformed Deepgram response: {exc}')
            raise Exception('Failed to parse Deepgram response') from exc

        data = {'text': transcript}
        async with aiofiles.open(os.path.join(file_dir, f'{id}.json'), 'w') as f:
            await f.write(JSONCodec.dumps(data))
        return data

    except Exception as e:
        log.exception(e)
        # LICENSE covers this Open WebUI error identifier.
        # Do not alter, remove, obscure, or replace it except as LICENSE permits:
        # https://docs.openwebui.com/license.
        detail = 'Open WebUI: Server Connection Error'
        if r is not None:
            try:
                res = await r.json()
                msg = (
                    res.get('error', {}).get('message', '')
                    if isinstance(res.get('error'), dict)
                    else str(res.get('error', ''))
                ) or res.get('err_msg', '')
                if msg:
                    detail = f'External: {msg}'
                else:
                    detail = f'External: {e}'
            except Exception:
                detail = f'External: {e}'
        raise Exception(detail)


async def _transcribe_azure(request, file_path, filename, file_dir, id):
    """Transcribe audio via Azure Cognitive Services batch transcription."""
    if not os.path.isfile(file_path):
        raise HTTPException(status_code=400, detail='Audio file not found')

    audio_size = os.path.getsize(file_path)
    if audio_size > AZURE_MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f'File size ({audio_size // (1024 * 1024)}MB) exceeds Azure limit of {AZURE_MAX_FILE_SIZE_MB}MB',
        )

    api_key = await Config.get('audio.stt.azure.api_key')
    region = await Config.get('audio.stt.azure.region') or 'eastus'
    locale_str = await Config.get('audio.stt.azure.locales')
    base_url = await Config.get('audio.stt.azure.base_url')
    max_speakers = await Config.get('audio.stt.azure.max_speakers') or 3

    # Default to a broad set of locales when none are configured
    if len(locale_str) < 2:
        locale_str = ','.join(
            [
                'en-US',
                'es-ES',
                'es-MX',
                'fr-FR',
                'hi-IN',
                'it-IT',
                'de-DE',
                'en-GB',
                'en-IN',
                'ja-JP',
                'ko-KR',
                'pt-BR',
                'zh-CN',
            ]
        )

    if not api_key or not region:
        raise HTTPException(status_code=400, detail='Azure API key and region are required for Azure STT')

    # Build the transcription definition payload
    definition = JSONCodec.dumps(
        {'locales': locale_str.split(','), 'diarization': {'maxSpeakers': max_speakers, 'enabled': True}}
        if locale_str
        else {}
    )
    endpoint = (
        base_url or f'https://{region}.api.cognitive.microsoft.com'
    ) + '/speechtotext/transcriptions:transcribe?api-version=2024-11-15'

    r = None
    try:
        session = await get_session()
        form_data = aiohttp.FormData()
        form_data.add_field('definition', definition)

        async def audio_chunks():
            async with aiofiles.open(file_path, 'rb') as audio_file:
                while chunk := await audio_file.read(AIOHTTP_FILE_STREAM_CHUNK_SIZE):
                    yield chunk

        form_data.add_field('audio', audio_chunks(), filename=filename)
        r = await session.post(
            url=endpoint,
            data=form_data,
            headers={'Ocp-Apim-Subscription-Key': api_key},
            ssl=AIOHTTP_CLIENT_SESSION_SSL,
        )
        r.raise_for_status()
        response = await r.json()

        if not response.get('combinedPhrases'):
            raise ValueError('No transcription found in response')

        transcript = response['combinedPhrases'][0].get('text', '').strip()
        if not transcript:
            raise ValueError('Empty transcript in response')

        data = {'text': transcript}

        async with aiofiles.open(os.path.join(file_dir, f'{id}.json'), 'w') as f:
            await f.write(JSONCodec.dumps(data))

        log.debug(data)
        return data

    except (KeyError, IndexError, ValueError) as e:
        log.exception('Error parsing Azure response')
        raise HTTPException(status_code=500, detail=f'Failed to parse Azure response: {str(e)}')
    except aiohttp.ClientResponseError as e:
        log.exception(e)
        detail = None
        try:
            if r is not None and r.status != 200:
                res = await r.json()
                if 'code' in res and 'message' in res:
                    azure_code = res.get('innerError', {}).get('code', res['code'])
                    user_facing_codes = {
                        'EmptyAudioFile',
                        'AudioLengthLimitExceeded',
                        'NoLanguageIdentified',
                        'MultipleLanguagesIdentified',
                    }
                    if azure_code in user_facing_codes:
                        detail = res['message']
                    else:
                        log.error(f'Azure STT error [{azure_code}]: {res["message"]}')
                        detail = 'An error occurred during transcription.'
                elif 'error' in res:
                    detail = f'External: {res["error"].get("message", "")}'
        except Exception:
            detail = f'External: {e}'
        # LICENSE covers this Open WebUI error identifier.
        # Do not alter, remove, obscure, or replace it except as LICENSE permits:
        # https://docs.openwebui.com/license.
        raise HTTPException(
            status_code=e.status if e.status else 500,
            detail=detail if detail else 'Open WebUI: Server Connection Error',
        )


async def transcription_handler(request, file_path, metadata, user=None):
    filename = os.path.basename(file_path)
    file_dir = os.path.dirname(file_path)
    id = filename.split('.')[0]

    metadata = metadata or {}

    requested_lang = metadata.get('language')
    if isinstance(requested_lang, str):
        requested_lang = requested_lang.strip() or None
    if isinstance(requested_lang, str) and requested_lang.lower() in ('auto', 'detect', 'automatic'):
        requested_lang = None
    env_default_lang = WHISPER_LANGUAGE
    if isinstance(env_default_lang, str) and env_default_lang.strip().lower() in ('', 'auto', 'detect', 'automatic'):
        env_default_lang = None
    primary_lang = requested_lang if requested_lang is not None else env_default_lang
    engine_name = await Config.get('audio.stt.engine')

    if engine_name == 'openai':
        languages = [primary_lang]
    else:
        languages = [primary_lang, None] if primary_lang and str(primary_lang).lower() != 'auto' else [None]

    if engine_name == '':
        return await _transcribe_whisper(request, file_path, languages, file_dir, id)
    elif engine_name == 'openai':
        return await _transcribe_openai(request, file_path, filename, languages, file_dir, id, user, metadata)
    elif engine_name == 'deepgram':
        return await _transcribe_deepgram(request, file_path, languages, file_dir, id)
    elif engine_name == 'azure':
        return await _transcribe_azure(request, file_path, filename, file_dir, id)

    elif engine_name == 'mistral':
        return await _transcribe_mistral(request, file_path, filename, metadata, file_dir, id)


async def _transcribe_mistral(request, file_path, filename, metadata, file_dir, id):
    """Transcribe audio via the Mistral STT API."""
    if not os.path.isfile(file_path):
        raise HTTPException(status_code=400, detail='Audio file not found')

    file_size = os.path.getsize(file_path)
    if file_size > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail=f'File size exceeds limit of {MAX_FILE_SIZE_MB}MB')

    api_key = await Config.get('audio.stt.mistral.api_key')
    api_base_url = await Config.get('audio.stt.mistral.api_base_url') or 'https://api.mistral.ai/v1'
    use_chat_completions = await Config.get('audio.stt.mistral.use_chat_completions')

    if not api_key:
        raise HTTPException(status_code=400, detail='Mistral API key is required for Mistral STT')

    r = None
    try:
        model = await Config.get('audio.stt.model') or 'voxtral-mini-latest'
        log.info(
            'Mistral STT - model: %s, method: %s',
            model,
            'chat_completions' if use_chat_completions else 'transcriptions',
        )

        session = await get_session()
        if use_chat_completions:
            audio_file_to_use = file_path
            if USE_SLIM and Path(filename).suffix.lower() not in ('.mp3', '.wav'):
                raise HTTPException(
                    400, 'Mistral chat transcription requires MP3 or WAV in slim; local conversion is unavailable.'
                )
            if not BYPASS_PYDUB_PREPROCESSING and is_audio_conversion_required(file_path):
                log.debug('Converting audio to mp3 for chat completions API')
                converted_path = await asyncio.to_thread(convert_audio_to_mp3, file_path)
                if converted_path:
                    audio_file_to_use = converted_path
                else:
                    log.error('Audio conversion failed')
                    raise HTTPException(
                        status_code=500,
                        detail='Audio conversion failed. Chat completions API requires mp3 or wav format.',
                    )

            async with aiofiles.open(audio_file_to_use, 'rb') as audio_file:
                raw = await audio_file.read()
                audio_base64 = {
                    'data': base64.b64encode(raw).decode('utf-8'),
                    'format': mimetypes.guess_extension(mimetypes.guess_type(audio_file_to_use)[0]).lstrip('.'),
                }

            language = metadata.get('language', None) if metadata else None
            text_instruction = (
                f'Transcribe this audio exactly as spoken in {language}. Do not translate it.'
                if language
                else 'Transcribe this audio exactly as spoken in its original language. Do not translate it to another language.'
            )

            payload = {
                'model': model,
                'messages': [
                    {
                        'role': 'user',
                        'content': [
                            {'type': 'input_audio', 'input_audio': audio_base64},
                            {'type': 'text', 'text': text_instruction},
                        ],
                    }
                ],
            }

            r = await session.post(
                url=f'{api_base_url}/chat/completions',
                json=payload,
                headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
                ssl=AIOHTTP_CLIENT_SESSION_SSL,
            )
            r.raise_for_status()
            response = await r.json()

            transcript = response.get('choices', [{}])[0].get('message', {}).get('content', '').strip()
            if not transcript:
                raise ValueError('Empty transcript in response')
            data = {'text': transcript}

        else:
            mime_type, _ = mimetypes.guess_type(file_path)
            if not mime_type:
                mime_type = 'audio/webm'

            form_data = aiohttp.FormData()
            form_data.add_field('model', model)

            language = metadata.get('language', None) if metadata else None
            if language:
                form_data.add_field('language', language)

            async def audio_chunks():
                async with aiofiles.open(file_path, 'rb') as audio_file:
                    while chunk := await audio_file.read(AIOHTTP_FILE_STREAM_CHUNK_SIZE):
                        yield chunk

            form_data.add_field('file', audio_chunks(), filename=filename, content_type=mime_type)

            r = await session.post(
                url=f'{api_base_url}/audio/transcriptions',
                data=form_data,
                headers={'Authorization': f'Bearer {api_key}'},
                ssl=AIOHTTP_CLIENT_SESSION_SSL,
            )
            r.raise_for_status()
            response = await r.json()

            transcript = response.get('text', '').strip()
            if not transcript:
                raise ValueError('Empty transcript in response')
            data = {'text': transcript}

        async with aiofiles.open(os.path.join(file_dir, f'{id}.json'), 'w') as f:
            await f.write(JSONCodec.dumps(data))

        log.debug(data)
        return data

    except ValueError as e:
        log.exception('Error parsing Mistral response')
        raise HTTPException(status_code=500, detail=f'Failed to parse Mistral response: {str(e)}')
    except aiohttp.ClientResponseError as e:
        log.exception(e)
        detail = None
        try:
            if r is not None and r.status != 200:
                res = await r.json()
                if 'error' in res:
                    detail = f'External: {res["error"].get("message", "")}'
                else:
                    detail = f'External: {await r.text()}'
        except Exception:
            detail = f'External: {e}'
        # LICENSE covers this Open WebUI error identifier.
        # Do not alter, remove, obscure, or replace it except as LICENSE permits:
        # https://docs.openwebui.com/license.
        raise HTTPException(
            status_code=e.status if e.status else 500,
            detail=detail if detail else 'Open WebUI: Server Connection Error',
        )


async def transcribe(request: Request, file_path: str, metadata: Optional[dict] = None, user=None):
    log.info('transcribe: %s %s', file_path, metadata)

    if BYPASS_PYDUB_PREPROCESSING:
        log.info('Bypassing pydub preprocessing (BYPASS_PYDUB_PREPROCESSING=true)')
        chunk_paths = [file_path]
    else:
        if is_audio_conversion_required(file_path):
            file_path = await asyncio.to_thread(convert_audio_to_mp3, file_path)
            if not file_path:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail='Audio conversion failed. The audio file may be corrupted or empty.',
                )

        try:
            file_path = await asyncio.to_thread(compress_audio, file_path)
        except Exception as e:
            log.exception(e)

        # Always produce a list of chunk paths (could be one entry if small)
        try:
            chunk_paths = await asyncio.to_thread(split_audio, file_path, MAX_FILE_SIZE)
            print(f'Chunk paths: {chunk_paths}')
        except Exception as e:
            log.exception(e)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=ERROR_MESSAGES.DEFAULT(e, 'Error processing audio file'),
            )

    try:
        tasks = [transcription_handler(request, chunk_path, metadata, user) for chunk_path in chunk_paths]
        # gather keeps results in chunk order, unlike as_completed
        results = await asyncio.gather(*tasks)
    except HTTPException:
        raise
    except Exception as transcribe_exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Error transcribing chunk: {transcribe_exc}',
        )
    finally:
        # Clean up only the temporary chunks, never the original file
        for chunk_path in chunk_paths:
            if chunk_path != file_path and os.path.isfile(chunk_path):
                try:
                    await asyncio.to_thread(os.remove, chunk_path)
                except Exception:
                    pass

    merged_result = {
        'text': ' '.join([result['text'] for result in results]),
    }
    speech_analyses = [
        result['speech_analysis']
        for result in results
        if isinstance(result, dict) and result.get('speech_analysis') is not None
    ]
    if speech_analyses:
        merged_result['speech_analysis'] = speech_analyses[-1]
    return merged_result


def compress_audio(file_path):
    if os.path.getsize(file_path) > MAX_FILE_SIZE:
        id = os.path.splitext(os.path.basename(file_path))[0]  # Handles names with multiple dots
        file_dir = os.path.dirname(file_path)

        audio = AudioSegment.from_file(file_path)
        audio = audio.set_frame_rate(16000).set_channels(1)  # Compress audio

        compressed_path = os.path.join(file_dir, f'{id}_compressed.mp3')
        audio.export(compressed_path, format='mp3', bitrate='32k')
        # log.debug(f"Compressed audio to {compressed_path}")  # Uncomment if log is defined

        return compressed_path
    else:
        return file_path


def split_audio(file_path, max_bytes, format='mp3', bitrate='32k'):
    """
    Splits audio into chunks not exceeding max_bytes.
    Returns a list of chunk file paths. If audio fits, returns list with original path.
    """
    file_size = os.path.getsize(file_path)
    if file_size <= max_bytes:
        return [file_path]  # Nothing to split

    audio = AudioSegment.from_file(file_path)
    duration_ms = len(audio)
    orig_size = file_size

    approx_chunk_ms = max(int(duration_ms * (max_bytes / orig_size)) - 1000, 1000)
    chunks = []
    start = 0
    i = 0

    base, _ = os.path.splitext(file_path)

    while start < duration_ms:
        end = min(start + approx_chunk_ms, duration_ms)
        chunk = audio[start:end]
        chunk_path = f'{base}_chunk_{i}.{format}'
        chunk.export(chunk_path, format=format, bitrate=bitrate)

        # Reduce chunk duration if still too large
        while os.path.getsize(chunk_path) > max_bytes and (end - start) > 5000:
            end = start + ((end - start) // 2)
            chunk = audio[start:end]
            chunk.export(chunk_path, format=format, bitrate=bitrate)

        if os.path.getsize(chunk_path) > max_bytes:
            os.remove(chunk_path)
            raise Exception('Audio chunk cannot be reduced below max file size.')

        chunks.append(chunk_path)
        start = end
        i += 1

    return chunks


@router.post('/transcriptions')
async def transcription(
    request: Request,
    file: UploadFile = File(...),
    language: Optional[str] = Form(None),
    enforce_language: Optional[str] = Form(None),
    stt_model: Optional[str] = Form(None),
    speech_coach: Optional[str] = Form(None),
    speech_coach_mode: Optional[str] = Form(None),
    target_language: Optional[str] = Form(None),
    reference_text: Optional[str] = Form(None),
    voice_session_id: Optional[str] = Form(None),
    user=Depends(get_verified_user),
):
    if user.role != 'admin' and not await has_permission(user.id, 'chat.stt', await Config.get('user.permissions')):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ERROR_MESSAGES.ACCESS_PROHIBITED,
        )
    log.info('file.content_type: %s', file.content_type)
    stt_supported_content_types = await Config.get('audio.stt.supported_content_types', [])

    if not strict_match_mime_type(stt_supported_content_types, file.content_type):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=ERROR_MESSAGES.FILE_NOT_SUPPORTED,
        )

    try:
        safe_name = os.path.basename(file.filename) if file.filename else ''
        ext = safe_name.rsplit('.', 1)[-1].lower() if '.' in safe_name else ''

        allowed_extensions = await Config.get('audio.stt.allowed_extensions', [])
        if allowed_extensions and ext not in allowed_extensions:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Invalid audio file extension',
            )

        id = uuid.uuid4()

        filename = f'{id}.{ext}'
        contents = await file.read()

        file_dir = os.path.join(CACHE_DIR, 'audio', 'transcriptions')
        os.makedirs(file_dir, exist_ok=True)
        file_path = os.path.join(file_dir, filename)

        # Defense-in-depth: ensure resolved path stays within intended directory
        if not os.path.realpath(file_path).startswith(os.path.realpath(file_dir)):
            raise ValueError('Invalid file path detected')

        async with aiofiles.open(file_path, 'wb') as f:
            await f.write(contents)

        try:
            metadata = {}

            if language:
                metadata['language'] = language
            if enforce_language:
                metadata['enforce_language'] = enforce_language
            resolved_stt_model = stt_model or request.headers.get('x-stt-model')
            if resolved_stt_model:
                metadata['stt_model'] = resolved_stt_model
            if speech_coach:
                metadata['speech_coach'] = speech_coach
            if speech_coach_mode:
                metadata['speech_coach_mode'] = speech_coach_mode
            if target_language:
                metadata['target_language'] = target_language
            if reference_text:
                metadata['reference_text'] = reference_text
            resolved_voice_sid = (voice_session_id or request.headers.get('x-voice-session-id') or '').strip()
            if resolved_voice_sid:
                metadata['voice_session_id'] = resolved_voice_sid

            result = await transcribe(request, file_path, metadata or None, user)

            await publish_event(
                request,
                EVENTS.AUDIO_TRANSCRIPTION_REQUESTED,
                actor=user,
                subject_id=str(id),
                data={
                    'filename': safe_name,
                    'content_type': file.content_type,
                    'language': language,
                },
            )
            return {
                **result,
                'filename': os.path.basename(file_path),
            }

        except HTTPException:
            raise
        except Exception as e:
            log.exception(e)

            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Transcription failed.',
            )

    except HTTPException:
        raise
    except Exception as e:
        log.exception(e)

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Transcription failed.',
        )


async def get_available_models(request: Request) -> list[dict]:
    """Return the list of available TTS models for the configured engine."""
    available_models = []
    engine = await Config.get('audio.tts.engine')
    _timeout = aiohttp.ClientTimeout(total=AIOHTTP_CLIENT_TIMEOUT_MODEL_LIST)

    if engine == 'openai':
        base_url = await Config.get('audio.tts.openai.api_base_url')
        if not base_url.startswith('https://api.openai.com'):
            session = await get_session()
            try:
                async with session.get(
                    f'{base_url}/audio/models',
                    ssl=AIOHTTP_CLIENT_SESSION_SSL,
                    timeout=_timeout,
                ) as resp:
                    resp.raise_for_status()
                    data = await resp.json()
                    available_models = data.get('models', [])
            except Exception as e:
                log.debug('/audio/models not available, trying /models fallback: %s', e)
                try:
                    async with session.get(
                        f'{base_url}/models',
                        ssl=AIOHTTP_CLIENT_SESSION_SSL,
                        timeout=_timeout,
                    ) as resp:
                        resp.raise_for_status()
                        data = await resp.json()
                        available_models = data.get('data', data.get('models', []))
                except Exception as e2:
                    log.error(f'Error fetching models from custom endpoint: {e2}')
                    available_models = [{'id': 'tts-1'}, {'id': 'tts-1-hd'}]
        else:
            available_models = [{'id': 'tts-1'}, {'id': 'tts-1-hd'}]

    elif engine == 'openai-realtime':
        try:
            rt_catalog = await realtime.fetch_gateway_realtime_catalog()
            if rt_catalog.get('source') == 'gateway':
                available_models = [
                    {
                        'id': m['voice_model_id'],
                        'name': m['display_name'],
                        'execution_type': m.get('execution_type'),
                        'available': m.get('available'),
                        'ready': m.get('ready'),
                    }
                    for m in rt_catalog.get('models', [])
                    if m.get('available') and m.get('realtime_compatible')
                ]
            elif rt_catalog.get('source') == 'direct_provider':
                cfg_rt = rt_catalog.get('configured_model')
                available_models = [{'id': cfg_rt}] if cfg_rt else [{'id': 'gpt-realtime-2.1-mini'}]
            else:
                available_models = []
        except Exception as e:
            log.warning('Failed to resolve realtime models from Gateway: %s', e)
            available_models = []

    elif engine == 'elevenlabs':
        try:
            session = await get_session()
            async with session.get(
                f'{ELEVENLABS_API_BASE_URL}/v1/models',
                headers={
                    'xi-api-key': await Config.get('audio.tts.api_key'),
                    'Content-Type': 'application/json',
                },
                ssl=AIOHTTP_CLIENT_SESSION_SSL,
                timeout=_timeout,
            ) as resp:
                resp.raise_for_status()
                models = await resp.json()
                available_models = [{'name': m['name'], 'id': m['model_id']} for m in models]
        except Exception as e:
            log.error(f'Error fetching models: {e}')

    elif engine == 'mistral':
        available_models = [{'id': 'voxtral-mini-tts-2603'}]

    return available_models


@router.get('/models')
async def get_models(request: Request, user=Depends(get_verified_user)):
    return {'models': await get_available_models(request)}


_OPENAI_DEFAULT_VOICES = {
    'alloy': 'alloy',
    'echo': 'echo',
    'fable': 'fable',
    'onyx': 'onyx',
    'nova': 'nova',
    'shimmer': 'shimmer',
}


async def get_available_voice_records(request) -> list[dict]:
    """Return normalized voice dictionaries preserving Gateway language/engine metadata when available."""
    engine = await Config.get('audio.tts.engine')
    _timeout = aiohttp.ClientTimeout(total=AIOHTTP_CLIENT_TIMEOUT_MODEL_LIST)

    if engine == 'openai':
        base_url = await Config.get('audio.tts.openai.api_base_url')
        if not base_url.startswith('https://api.openai.com'):
            try:
                session = await get_session()
                async with session.get(
                    f'{base_url}/audio/voices',
                    ssl=AIOHTTP_CLIENT_SESSION_SSL,
                    timeout=_timeout,
                ) as resp:
                    resp.raise_for_status()
                    data = await resp.json()
                    records: list[dict] = []
                    for v in data.get('voices', []):
                        if not isinstance(v, dict) or not v.get('id'):
                            continue
                        rec = {'id': v['id'], 'name': v.get('name', v['id'])}
                        for opt_key in (
                            'engine',
                            'language',
                            'reference_language',
                            'supported_languages',
                            'multilingual',
                            'locale',
                            'gender',
                            'quality',
                            'is_default_for_language',
                            'available',
                            'target_voice',
                        ):
                            if opt_key in v and v[opt_key] is not None:
                                rec[opt_key] = v[opt_key]
                        records.append(rec)
                    return records
            except Exception as e:
                log.error(f'Error fetching voices from custom endpoint: {e}')
                return [{'id': k, 'name': v} for k, v in _OPENAI_DEFAULT_VOICES.items()]
        return [{'id': k, 'name': v} for k, v in _OPENAI_DEFAULT_VOICES.items()]

    return [{'id': k, 'name': v} for k, v in (await get_available_voices(request)).items()]


async def get_available_voices(request) -> dict:
    """Return ``{voice_id: voice_name}`` for the configured TTS engine."""
    engine = await Config.get('audio.tts.engine')
    _timeout = aiohttp.ClientTimeout(total=AIOHTTP_CLIENT_TIMEOUT_MODEL_LIST)

    if engine == 'openai-realtime':
        return {
            voice: voice
            for voice in ('alloy', 'ash', 'ballad', 'coral', 'echo', 'sage', 'shimmer', 'verse', 'marin', 'cedar')
        }

    if engine == 'openai':
        return {v['id']: v['name'] for v in (await get_available_voice_records(request)) if v.get('id')}

    if engine == 'elevenlabs':
        try:
            session = await get_session()
            async with session.get(
                f'{ELEVENLABS_API_BASE_URL}/v1/voices',
                headers={
                    'xi-api-key': await Config.get('audio.tts.api_key'),
                    'Content-Type': 'application/json',
                },
                ssl=AIOHTTP_CLIENT_SESSION_SSL,
                timeout=_timeout,
            ) as resp:
                resp.raise_for_status()
                voices_data = await resp.json()
                return {v['voice_id']: v['name'] for v in voices_data.get('voices', [])}
        except Exception as e:
            log.warning(f'Error fetching ElevenLabs voices: {e}')
            return {}

    if engine == 'azure':
        try:
            region = await Config.get('audio.tts.azure.speech_region')
            base_url = await Config.get('audio.tts.azure.speech_base_url')
            url = (base_url or f'https://{region}.tts.speech.microsoft.com') + '/cognitiveservices/voices/list'

            session = await get_session()
            async with session.get(
                url,
                headers={'Ocp-Apim-Subscription-Key': await Config.get('audio.tts.api_key')},
                ssl=AIOHTTP_CLIENT_SESSION_SSL,
                timeout=_timeout,
            ) as resp:
                resp.raise_for_status()
                voices = await resp.json()
                return {v['ShortName']: f'{v["DisplayName"]} ({v["ShortName"]})' for v in voices}
        except Exception as e:
            log.error(f'Error fetching Azure voices: {e}')
            return {}

    if engine == 'mistral':
        api_key = await Config.get('audio.tts.mistral.api_key')
        api_base_url = await Config.get('audio.tts.mistral.api_base_url') or 'https://api.mistral.ai/v1'
        if api_key:
            try:
                session = await get_session()
                async with session.get(
                    f'{api_base_url}/audio/voices',
                    headers={'Authorization': f'Bearer {api_key}'},
                    ssl=AIOHTTP_CLIENT_SESSION_SSL,
                    timeout=_timeout,
                ) as resp:
                    resp.raise_for_status()
                    voices_data = await resp.json()
                    items = voices_data.get('items', []) if isinstance(voices_data, dict) else voices_data
                    result = {}
                    for v in items:
                        if isinstance(v, dict):
                            vid = v.get('voice_id', v.get('id', ''))
                            if vid:
                                result[vid] = v.get('name', vid)
                    return result
            except Exception as e:
                log.error(f'Error fetching Mistral voices: {e}')

    return {}


@router.get('/voices')
async def get_voices(request: Request, user=Depends(get_verified_user)):
    return {'voices': await get_available_voice_records(request)}


def _is_gateway_caps_url(url: str) -> bool:
    clean = str(url or '').strip().rstrip('/').lower()
    if not clean:
        return False
    return not (
        clean.startswith('https://api.openai.com')
        or clean.startswith('http://api.openai.com')
    )


def _is_gateway_caps_payload(data: object) -> bool:
    return isinstance(data, dict) and any(
        k in data for k in ('stt_models', 'stt_presets', 'tts_presets', 'tts_engines', 'features')
    )


@router.get('/capabilities')
async def get_audio_capabilities(request: Request, user=Depends(get_verified_user)):
    """Fetch dynamically available STT/TTS capabilities and feature support for configured APIs."""
    stt_engine = str((await Config.get('audio.stt.engine')) or '').strip().lower()
    tts_engine = str((await Config.get('audio.tts.engine')) or '').strip().lower()
    stt_base_url = str((await Config.get('audio.stt.openai.api_base_url')) or '').strip().rstrip('/')
    stt_api_key = str((await Config.get('audio.stt.openai.api_key')) or '').strip()
    tts_base_url = str((await Config.get('audio.tts.openai.api_base_url')) or '').strip().rstrip('/')
    tts_api_key = str((await Config.get('audio.tts.openai.api_key')) or '').strip()
    rt_provider = str((await Config.get('audio.realtime.provider')) or 'openai').strip().lower()
    rt_base_url = (
        str((await Config.get('audio.realtime.openai.api_base_url')) or '').strip().rstrip('/')
        or stt_base_url
        or tts_base_url
    )
    rt_api_key = (
        str((await Config.get('audio.realtime.openai.api_key')) or '').strip()
        or stt_api_key
        or tts_api_key
    )

    probed: dict[tuple[str, str], Optional[dict]] = {}
    req_id = request.headers.get('x-request-id') or request.headers.get('x-correlation-id')
    session = None
    _timeout = aiohttp.ClientTimeout(total=AIOHTTP_CLIENT_TIMEOUT_MODEL_LIST)

    async def _probe(url: str, key: str) -> Optional[dict]:
        nonlocal session
        if not _is_gateway_caps_url(url):
            return None
        cache_key = (url, key)
        if cache_key in probed:
            return probed[cache_key]
        result: Optional[dict] = None
        try:
            if session is None:
                session = await get_session()
            req_headers = {'Authorization': f'Bearer {key}'} if key else {}
            if req_id:
                req_headers['X-Request-ID'] = req_id
            async with session.get(
                f'{url}/audio/capabilities',
                headers=req_headers,
                ssl=AIOHTTP_CLIENT_SESSION_SSL,
                timeout=_timeout,
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()
                if _is_gateway_caps_payload(data):
                    result = data
        except Exception as e:
            log.warning('Failed to fetch audio capabilities from %s: %s', url, e)
        probed[cache_key] = result
        return result

    stt_caps = await _probe(stt_base_url, stt_api_key) if stt_engine == 'openai' else None
    tts_caps = await _probe(tts_base_url, tts_api_key) if tts_engine == 'openai' else None
    rt_caps = await _probe(rt_base_url, rt_api_key) if rt_provider == 'openai' else None

    stt_gw_feats = (stt_caps or {}).get('features') if isinstance((stt_caps or {}).get('features'), dict) else {}
    tts_gw_feats = (tts_caps or {}).get('features') if isinstance((tts_caps or {}).get('features'), dict) else {}
    rt_gw_feats = (rt_caps or {}).get('features') if isinstance((rt_caps or {}).get('features'), dict) else {}

    std_stt_supported = bool(
        stt_caps
        and stt_engine == 'openai'
        and stt_gw_feats.get('stt_selection', bool(stt_caps.get('stt_models') or stt_caps.get('stt_presets')))
    )
    std_tts_supported = bool(
        tts_caps
        and tts_engine == 'openai'
        and tts_gw_feats.get('tts_selection', bool(tts_caps.get('tts_presets') or tts_caps.get('tts_engines')))
    )
    std_coach_supported = bool(
        stt_caps and stt_engine == 'openai' and stt_gw_feats.get('speech_coach', True)
    )
    rt_stt_supported = bool(
        rt_caps
        and rt_provider == 'openai'
        and rt_gw_feats.get('stt_selection', bool(rt_caps.get('stt_models') or rt_caps.get('stt_presets')))
    )
    rt_tts_supported = bool(
        rt_caps
        and rt_provider == 'openai'
        and rt_gw_feats.get('tts_selection', bool(rt_caps.get('tts_presets') or rt_caps.get('tts_engines')))
    )

    stt_src = stt_caps or rt_caps
    tts_src = tts_caps or rt_caps
    gateway_supported = bool(stt_caps or tts_caps or rt_caps)

    out: dict = {
        'gateway_supported': gateway_supported,
        'stt_models': list(stt_src.get('stt_models') or ['large-v3-turbo']) if stt_src else ['whisper-1'],
        'stt_model_options': list(stt_src.get('stt_model_options') or []) if stt_src else [],
        'stt_presets': list(stt_src.get('stt_presets') or []) if stt_src else [],
        'active_stt_preset': stt_src.get('active_stt_preset') if stt_src else None,
        'default_stt_preset': stt_src.get('default_stt_preset') if stt_src else None,
        'default_stt_model_english': (stt_src or {}).get('default_stt_model_english', 'small'),
        'default_stt_model_multilingual': (stt_src or {}).get('default_stt_model_multilingual', 'large-v3-turbo'),
        'stt_languages': list((stt_src or {}).get('stt_languages') or [{'code': '', 'label': 'Auto'}, {'code': 'en', 'label': 'English'}]),
        'tts_presets': list(tts_src.get('tts_presets') or []) if tts_src else [],
        'tts_engines': list(tts_src.get('tts_engines') or []) if tts_src else [],
        'tts_voices': list(tts_src.get('tts_voices') or []) if tts_src else [],
        'active_tts_preset': tts_src.get('active_tts_preset') if tts_src else None,
        'default_tts_preset': tts_src.get('default_tts_preset') if tts_src else None,
        'tts_languages': list((tts_src or {}).get('tts_languages') or [{'code': '', 'label': 'Auto'}, {'code': 'en', 'label': 'English'}]),
        'features': {
            'gateway_supported': gateway_supported,
            'stt_selection': std_stt_supported,
            'tts_selection': std_tts_supported,
            'speech_coach': std_coach_supported,
            'realtime_stt_selection': rt_stt_supported,
            'realtime_tts_selection': rt_tts_supported,
            'stt_engine': stt_engine,
            'tts_engine': tts_engine,
            'realtime_provider': rt_provider,
        },
    }
    return out


class RealtimePrepareForm(BaseModel):
    model: Optional[str] = Field(default=None, max_length=200)
    wait: bool = False


@router.get('/realtime/models')
async def get_realtime_models(request: Request, user=Depends(get_verified_user)):
    """Return Gateway-authoritative compatible realtime presets and live status."""
    req_id = request.headers.get('x-request-id') or request.headers.get('x-correlation-id')
    catalog = await realtime.fetch_gateway_realtime_catalog(request_id=req_id)
    return {
        'models': catalog['models'],
        'default_model': catalog['default_model'],
        'configured_model': catalog['configured_model'],
        'source': catalog['source'],
        'gateway_error': catalog['gateway_error'],
    }


@router.get('/realtime/readiness')
async def get_realtime_readiness(
    request: Request,
    model: Optional[str] = None,
    user=Depends(get_verified_user),
):
    """Resolve and inspect authoritative Gateway runtime readiness for a realtime preset."""
    req_id = request.headers.get('x-request-id') or request.headers.get('x-correlation-id')
    return await realtime.resolve_realtime_model_readiness(model, request_id=req_id)


@router.post('/realtime/prepare')
async def prepare_realtime_model(
    request: Request,
    form_data: Optional[RealtimePrepareForm] = Body(default=None),
    user=Depends(get_verified_user),
):
    """Verify compatibility and trigger deduplicated Gateway runtime loading for a realtime preset."""
    req_id = request.headers.get('x-request-id') or request.headers.get('x-correlation-id')
    selector = form_data.model if form_data else None
    wait = bool(form_data.wait) if form_data else False
    try:
        if wait:
            ready_info = await realtime.ensure_realtime_model_ready(selector=selector, request_id=req_id)
            return {'status': 'model_ready', 'ready': True, 'model': ready_info}

        status_info = await realtime.resolve_realtime_model_readiness(selector, request_id=req_id)
        if status_info.get('source') == 'direct_provider':
            return {'status': 'model_ready', 'ready': True, 'model': status_info}

        if (
            not status_info.get('found')
            or not status_info.get('realtime_compatible')
            or not status_info.get('available')
        ):
            raise HTTPException(
                status_code=503,
                detail={
                    'code': 'model_unavailable',
                    'message': status_info.get('availability_reason') or 'Selected realtime model is unavailable.',
                    'availability_status': status_info.get('availability_status'),
                    'model': status_info,
                },
            )

        if status_info.get('ready'):
            return {'status': 'model_ready', 'ready': True, 'model': status_info}

        gw = await realtime._resolve_gateway_http_config()
        await realtime.request_gateway_model_load(
            base_url=gw['base_url'],
            api_key=gw['api_key'],
            voice_model_id=status_info['voice_model_id'],
            provider=gw['provider'],
            request_id=req_id,
        )
        refreshed = await realtime.resolve_realtime_model_readiness(
            status_info['voice_model_id'],
            request_id=req_id,
        )
        if refreshed.get('ready'):
            return {'status': 'model_ready', 'ready': True, 'model': refreshed}
        rt = refreshed.get('runtime') or {}
        if str(rt.get('lifecycle_state') or '').lower() == 'failed':
            raise HTTPException(
                status_code=503,
                detail={
                    'code': 'load_failed',
                    'message': rt.get('health_reason')
                    or rt.get('last_error_code')
                    or 'Realtime model failed to load on Gateway.',
                    'model': refreshed,
                },
            )
        return {'status': 'loading_model', 'ready': False, 'model': refreshed}
    except realtime.RealtimePreparationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                'code': exc.code,
                'message': exc.message,
                'model': exc.model,
            },
        ) from None


class VoiceLLMPrepareForm(BaseModel):
    model: Optional[str] = None
    mode: str = 'standard'
    voice_model_id: Optional[str] = None
    tts_vram: Optional[bool] = None
    stt_vram: Optional[bool] = None
    session_id: Optional[str] = None
    client_id: Optional[str] = None
    action: Optional[str] = None
    tts_engine: Optional[str] = None
    tts_variant: Optional[str] = None
    stt_model: Optional[str] = None


@router.get('/voice/readiness')
async def get_shared_voice_llm_readiness(
    request: Request,
    model: Optional[str] = None,
    mode: str = 'standard',
    voice_model_id: Optional[str] = None,
    user=Depends(get_verified_user),
):
    """Shared Standard + Realtime Voice conversational LLM readiness check backed by AI Gateway."""
    req_id = request.headers.get('x-request-id') or request.headers.get('x-correlation-id')
    return await realtime.fetch_shared_voice_llm_readiness(
        model=model,
        mode=mode,
        voice_model_id=voice_model_id,
        request=request,
        request_id=req_id,
        user=user,
    )


@router.post('/voice/prepare')
async def prepare_shared_voice_llm_route(
    request: Request,
    form_data: Optional[VoiceLLMPrepareForm] = Body(default=None),
    user=Depends(get_verified_user),
):
    """Trigger non-blocking deduplicated conversational LLM loading on AI Gateway."""
    req_id = request.headers.get('x-request-id') or request.headers.get('x-correlation-id')
    status_code, payload = await realtime.prepare_shared_voice_llm(
        model=form_data.model if form_data else None,
        mode=form_data.mode if form_data else 'standard',
        voice_model_id=form_data.voice_model_id if form_data else None,
        tts_vram=form_data.tts_vram if form_data else None,
        stt_vram=form_data.stt_vram if form_data else None,
        session_id=form_data.session_id if form_data else None,
        client_id=form_data.client_id if form_data else None,
        action=form_data.action if form_data else None,
        tts_engine=form_data.tts_engine if form_data else None,
        tts_variant=form_data.tts_variant if form_data else None,
        stt_model=form_data.stt_model if form_data else None,
        request=request,
        request_id=req_id,
        user=user,
    )
    if status_code >= 400:
        err = payload.get('error') if isinstance(payload, dict) else {}
        raise HTTPException(
            status_code=status_code,
            detail={
                'code': (err or {}).get('code', 'load_failed'),
                'message': (err or {}).get('message', f'HTTP {status_code}'),
                'readiness': payload,
            },
        )
    return payload
