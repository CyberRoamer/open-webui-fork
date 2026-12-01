# Open WebUI Portable Deployment Package & Setup Guide

This repository contains the complete, reusable, production-tested deployment package for our enhanced **Open WebUI v0.13.5** implementation. It enables deploying Open WebUI onto any physical or virtual system—on-premise, cloud VM, or developer workstation—connecting back to the **existing LiteLLM Proxy** on our central AI Gateway server.

---

## 1. Architectural Topology

```mermaid
flowchart LR
    subgraph Client ["Client Browser"]
        BROWSER["Web Browser / Mobile Client"]
    end

    subgraph New_Node ["New System (Target Host)"]
        direction TB
        OWUI["Open WebUI v0.13.5 (Stock Image)"]
        TOOLS["Custom Tools\n(Speech Coach v2.0.0)"]
        VALVES["Configured Valves\n(LiteLLM URL, Paths, Timeout)"]
        DATA[("Local Data Volume\n(webui.db)")]
        OWUI --- TOOLS
        TOOLS --- VALVES
        OWUI --- DATA
    end

    subgraph Gateway_Server ["AI Gateway Server (Existing Deployment)"]
        direction TB
        LITELLM["LiteLLM Proxy (:4000)\n(Auth, Model Routing & Isolation)"]
        GW["AI Gateway Core (:8000)\n(Mediation & GPU Scheduler)"]
        ENGINES["Execution Engines\n(llama-server, sd-server, Whisper, Piper, Silero VAD)"]
        
        LITELLM -->|"GATEWAY_API_KEY"| GW
        GW --> ENGINES
    end

    BROWSER -->|"HTTP :3000 / WS :3000"| OWUI
    OWUI -->|"Chat (/v1/chat/completions)\nBearer LITELLM_API_KEY"| LITELLM
    OWUI -->|"Image Discovery (/images/v1/models)\nBearer LITELLM_API_KEY"| LITELLM
    OWUI -->|"Image Generation (/images/v1/images/generations)\nBearer LITELLM_API_KEY"| LITELLM
    OWUI -->|"Turn-based Audio STT/TTS (/v1/audio/*)\nBearer LITELLM_API_KEY"| LITELLM
    OWUI -->|"Realtime Voice (WS /v1/realtime)\nBearer LITELLM_API_KEY"| LITELLM
    TOOLS -->|"Speech Analysis (/v1/audio/speech-analysis)\nBearer LITELLM_API_KEY"| LITELLM
    TOOLS -->|"Voice Catalog (/v1/audio/voices)\nBearer LITELLM_API_KEY"| LITELLM
```

### Core Architecture Principles

1. **Zero Local Inference Infrastructure:** The target machine requires only Docker, Docker Compose, and Python 3. No local GPUs, Vulkan/ROCm drivers, or inference engines (`llama.cpp`, `sd.cpp`, Faster-Whisper, Piper) are needed.
2. **Complete Credential & Network Isolation:** Open WebUI possesses **zero knowledge of Gateway credentials** (`GATEWAY_API_KEY`) and no direct network route to internal Gateway services (`gateway-api:8000`). All interactions are mediated through LiteLLM using a standard API key (`LITELLM_API_KEY`).
3. **Pinned Stock Base + Verified v0.13.5 Compatibility Patches:** Open WebUI runs from `ghcr.io/open-webui/open-webui:v0.13.5` with SHA-256-verified patches (`patches/v0.13.5/B1EqPYAs.js` for native 44.1/48 kHz AudioWorklet resampling, mobile touch/pointer audio unlock, Standard Voice `ask_user` card overlay, and Live Mode Speech Coach UI, `ask_user.py` and `builtin.py` allowing 0 or more options with text input, plus `middleware.py`, `headers.py`, `audio_init.py`, and `audio_realtime.py` for voice-mode low-latency routing, request correlation IDs, `X-Voice-Mode`/`X-STT-Profile` forwarding, single-pass OpenAI STT language handling, and Speech Coach `/audio/speech-analysis` forwarding) mounted read-only and applied automatically at startup (`openwebui_v0135_entrypoint.sh`). Unexpected upstream file hashes are rejected automatically without overwriting. All legacy v0.11.1 monkey-patches remain retired.
4. **Strict Model Segregation:** LiteLLM isolates image models under `/images/v1/models`. The text chat model selector is never polluted with diffusion checkpoints.
5. **Configurable Endpoint Mobility:** Every endpoint, key, path, port, and timeout is configurable via `.env` or `configure.py` without modifying Python source code.

---

## 2. Quick Setup (3 Steps)

### Step 1: Configure Your Target LiteLLM Connection
```bash
python3 configure.py \
    --litellm-url "https://litellm.example.com" \
    --api-key "sk-your-litellm-master-key" \
    --port 3000
```

### Step 2: Run the Automated Installer
```bash
./install.sh
```

### Step 3: Verify Integration Targets (`13` core, `15` with `--openwebui-url` / `PORT`)
```bash
python3 validate.py
```

---

## 3. Canonical Patch Ownership, Package Layout & Build Sequence

`/mnt/ai-docker/open-webui-portable` is the **single canonical source of truth** for Open WebUI **`v0.13.5`** packaging, frontend/backend overrides (`patches/v0.13.5/`), JavaScript patch builders (`scripts/`), and Speech Coach v2.0.0 tooling (`tools/`).

```
open-webui-portable/
├── README.md                      # Architecture, build order, validation, and setup guide
├── INSTALL.md                     # Step-by-step deployment guide
├── CONFIGURATION.md               # Detailed configuration guide for all parameters
├── UPGRADE.md                     # Version upgrade runbook and rollback procedure
├── TROUBLESHOOTING.md             # Common deployment, connectivity, and auth resolutions
├── COOLIFY_DEPLOY.md              # Standalone Dockerfile & Coolify deployment guide
├── Dockerfile                     # Self-contained Open WebUI v0.13.5 portable image build
├── .gitignore                     # Git ignore rules (preserves tracked *.orig baselines)
├── env.example                    # Template environment file with variable definitions
├── docker-compose.yml.template    # Docker Compose template for Open WebUI v0.13.5
├── docker-compose.coolify.yml     # Coolify Docker Compose build stack
├── install.sh                     # Automated, idempotent installer script
├── configure.py                   # CLI and interactive configuration manager
├── validate.py                    # Automated integration validation suite (13 core + 2 UI checks)
├── patches/
│   ├── v0.13.5/                   # Canonical runtime overrides + upstream .orig baselines
│   │   ├── B1EqPYAs.js(.orig)     # CallOverlay/Chat bundle (AskUser, Speech Coach V2, Voice v4/v5)
│   │   ├── CaoI0pp2.js(.orig)     # TTS Markdown/LaTeX speech sanitizer + sentence splitter
│   │   ├── ask_user.py(.orig)     # Zero-or-more options ask_user normalization
│   │   ├── builtin.py(.orig)      # Builtin ask_user tool validation + schema
│   │   ├── middleware.py(.orig)   # Standard voice_mode tagging & Speech Coach system prompts
│   │   ├── headers.py(.orig)      # X-Request-ID, X-Voice-Mode, X-OpenWebUI-Task propagation
│   │   ├── audio_init.py(.orig)   # STT language/model/Speech Coach /speech-analysis routing
│   │   ├── audio_realtime.py(.orig) # Realtime WS bridge headers & bridge.stt_model events
│   │   ├── asset_versioner.py     # Deterministic transitive .p<8hex>.js cache-busting rewriter
│   │   ├── openwebui_v0135_entrypoint.sh # Mount-based SHA-256 startup patcher
│   │   ├── coolify_entrypoint.sh  # Image-baked startup patcher + Speech Coach/images bootstrap
│   │   └── patch_openwebui_v0135.py # CLI --status / --patch / --rollback utility
│   └── v0.13.4/                   # Archived v0.13.4 patch set (preserved for historical rollback)
├── scripts/                       # Canonical deterministic JS patch builders & verification driver
│   ├── rebuild_and_verify.py      # Rebuilds both JS bundles from .orig and verifies parity/idempotency
│   ├── build_openwebui_v0135_call_askuser_patch.py        # B1EqPYAs.js Step 1
│   ├── build_openwebui_v0135_speech_coach_patch.py      # B1EqPYAs.js Step 2 (V1)
│   ├── build_openwebui_v0135_voice_fixes_patch.py       # B1EqPYAs.js Step 3 (Voice V2)
│   ├── build_openwebui_v0135_voice_remediation_patch.py # B1EqPYAs.js Step 4 (Voice V3)
│   ├── build_openwebui_v0135_speech_coach_v2_patch.py   # B1EqPYAs.js Step 5 (Speech Coach V2)
│   ├── build_openwebui_v0135_voice_v4_patch.py          # B1EqPYAs.js Step 6 (Voice V4)
│   ├── build_openwebui_v0135_voice_v5_patch.py          # B1EqPYAs.js Step 7 (Voice V5, idempotent)
│   └── build_openwebui_v0135_tts_sanitizer_patch.py     # CaoI0pp2.js TTS sanitizer builder
├── tools/
│   ├── speech_coach_tool.py       # Canonical Speech Coach v2.0.0 custom tool with Valves
│   ├── register_tool.py           # Tool registration script (DB & API modes)
│   └── valves.example.json        # Reference Valves configuration JSON
├── tests/
│   └── test_js_patch_pipeline.py  # Regression tests for 8-builder determinism & Step 7 idempotency
└── optional-patches/              # Archived legacy v0.11.1 patches (retired)
```

### JavaScript Build Order, Regeneration & Packaging Validation

1. **Sequential `B1EqPYAs.js` pipeline** (applied in order from `patches/v0.13.5/B1EqPYAs.js.orig`):
   1. `scripts/build_openwebui_v0135_call_askuser_patch.py` (`/*OWUI_STANDARD_VOICE_ASK_USER_V1*/`)
   2. `scripts/build_openwebui_v0135_speech_coach_patch.py` (`/*OWUI_SPEECH_COACH_V1*/`)
   3. `scripts/build_openwebui_v0135_voice_fixes_patch.py` (`/*OWUI_VOICE_FIXES_V2*/`)
   4. `scripts/build_openwebui_v0135_voice_remediation_patch.py` (`/*OWUI_VOICE_REMEDIATION_V3*/`)
   5. `scripts/build_openwebui_v0135_speech_coach_v2_patch.py` (`/*OWUI_SPEECH_COACH_V2*/`, embeds `sttModel` in `__owuiTranscribeCoach`)
   6. `scripts/build_openwebui_v0135_voice_v4_patch.py` (`/*OWUI_VOICE_V4*/`)
   7. `scripts/build_openwebui_v0135_voice_v5_patch.py` (`/*OWUI_VOICE_V5*/`, handles both 4-arg and Step-5 5-arg `__owuiTranscribeCoach` idempotently while strictly enforcing all remaining hunks)
2. **TTS sanitizer bundle**: `scripts/build_openwebui_v0135_tts_sanitizer_patch.py` transforms `patches/v0.13.5/CaoI0pp2.js.orig` -> `patches/v0.13.5/CaoI0pp2.js`.
3. **Regenerate & verify offline** (works from any directory):
   ```bash
   python3 scripts/rebuild_and_verify.py --require-node         # dry-run rebuild, 2-pass idempotency & SHA-256 parity
   python3 scripts/rebuild_and_verify.py --write --require-node # regenerate B1EqPYAs.js & CaoI0pp2.js in place
   python3 -m unittest discover -s tests -p "test_*.py" -v      # run builder pipeline & Step 7 regression tests
   ```
4. **Package & deploy**:
   - **Self-contained image**: `docker build -t open-webui-portable:v0.13.5 .` (or deploy `docker-compose.coolify.yml`; see [`COOLIFY_DEPLOY.md`](COOLIFY_DEPLOY.md)). Bakes `patches/v0.13.5/` + `tools/` and uses `coolify_entrypoint.sh`.
   - **Bind-mount compose**: `./install.sh` generates `docker-compose.yml` from `docker-compose.yml.template`, mounting `patches/v0.13.5/` and `openwebui_v0135_entrypoint.sh`, registers `tools/speech_coach_tool.py`, and verifies via `patches/v0.13.5/patch_openwebui_v0135.py --status` and `python3 validate.py`.

---

## 4. First-Time Administrator Setup

After running `./install.sh`, perform the following one-time setup steps in your browser:

1. **Bootstrap Admin Account:**
   - Open `http://<your-host-ip>:3000` in your web browser.
   - Click **Sign Up**. The first registered user automatically becomes the system **Administrator** (`role: admin`).
2. **Verify Speech Coach Tool:**
   - In Open WebUI, navigate to **Workspace** -> **Tools**.
   - Verify **Speech Coach & Pronunciation Assessment** is listed and active (`is_active: true`).
   - Click the gear icon to inspect or adjust Valves (`litellm_base_url`, `timeout`).
3. **Use Speech Coach in Chat:**
   - In any chat window, click the **+ (Tools)** button and select **Speech Coach & Pronunciation Assessment**.
   - Ask: *"List available languages and voices for speaking practice"* or *"Give me a pronunciation practice sentence in Spanish"*.
4. **Use Realtime Voice Calls:**
   - Click your profile avatar (bottom-left) -> **Settings** -> **Audio**.
   - Under **Call Settings**, ensure a voice is selected (e.g. `en_US-lessac-medium` or `alloy`).
   - In any chat, click the **Call (Headphones)** button to initiate a full-duplex realtime voice conversation.

---

## 5. Documentation Map

* [INSTALL.md](INSTALL.md) — Complete installation guide for fresh deployments.
* [CONFIGURATION.md](CONFIGURATION.md) — Comprehensive guide to all configurable variables and remote HTTPS setups.
* [UPGRADE.md](UPGRADE.md) — Runbook for upgrading Open WebUI container versions while preserving user data and custom tools.
* [TROUBLESHOOTING.md](TROUBLESHOOTING.md) — Diagnostic checklists and solutions for network, authentication, and database issues.
* [optional-patches/README.md](optional-patches/README.md) — Evolution analysis and archive of retired v0.11.1 patches.
