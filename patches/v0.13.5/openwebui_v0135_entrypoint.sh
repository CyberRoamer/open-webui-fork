#!/usr/bin/env bash
set -euo pipefail

# Applies SHA-256-verified patches for Open WebUI v0.13.5:
# 1. B1EqPYAs.js      : Mobile realtime AudioWorklet 44.1/48 kHz resampler + ask_user + Speech Coach + Voice v5
# 2. CaoI0pp2.js      : TTS Markdown/LaTeX speech sanitizer + sentence splitter
# 3. ask_user.py      : Allow 0 or more options (forcing free-form text input when 0)
# 4. builtin.py       : Allow 0 or more options in ask_user builtin tool + docstring
# 5. middleware.py    : Disable <think> reasoning + tag voice_mode for Standard Voice only
# 6. headers.py       : Propagate X-Request-ID, X-Voice-Mode, and X-OpenWebUI-Task headers to LiteLLM
# 7. audio_init.py    : Propagate X-Request-ID/X-STT-Model, Voice v5 capabilities, and Speech Coach routing
# 8. audio_realtime.py: Propagate X-Request-ID / X-STT-Profile / X-STT-Model on Realtime WS bridge
# 9. asset_versioner.py: Deterministic transitive .p<8-hex>.js cache-busting over /app/build

APP_DIR="${OPENWEBUI_APP_DIR:-/app}"
PATCH_DIR="${OPENWEBUI_PATCH_DIR:-/opt/realtime-patch}"

apply_verified_patch() {
  local label="$1"
  local target_file="$2"
  local backup_file="$3"
  local patched_source="$4"
  local expected_orig_sha256="$5"
  local expected_patched_sha256="${6:-}"

  if [[ ! -f "$target_file" ]]; then
    echo "[v0135-patch] ERROR: Target $label missing at $target_file; refusing partial boot." >&2
    return 1
  fi

  if [[ ! -f "$patched_source" ]]; then
    echo "[v0135-patch] ERROR: Patched source for $label missing at $patched_source." >&2
    return 1
  fi

  local source_sha
  source_sha="$(sha256sum "$patched_source" | awk '{print $1}')"
  if [[ -z "$expected_patched_sha256" ]]; then
    expected_patched_sha256="$source_sha"
  elif [[ "$source_sha" != "$expected_patched_sha256" ]]; then
    echo "[v0135-patch] ERROR: Patched source sha256 mismatch for $label ($source_sha != $expected_patched_sha256)." >&2
    return 1
  fi

  local current_sha
  current_sha="$(sha256sum "$target_file" | awk '{print $1}')"

  if [[ "$current_sha" == "$expected_patched_sha256" ]]; then
    echo "[v0135-patch] $label already matches expected patched sha256 ($expected_patched_sha256)."
    return 0
  fi

  if [[ "$current_sha" != "$expected_orig_sha256" ]]; then
    echo "[v0135-patch] ERROR: Unexpected $label sha256=$current_sha at $target_file (expected orig=$expected_orig_sha256 or patched=$expected_patched_sha256). Refusing partial/unverified boot." >&2
    return 1
  fi

  if [[ ! -f "$backup_file" ]]; then
    local bak_tmp="${backup_file}.tmp.$$"
    cp -p "$target_file" "$bak_tmp"
    mv -f "$bak_tmp" "$backup_file"
  fi

  local stage_tmp="${target_file}.tmp.$$"
  cp "$patched_source" "$stage_tmp"
  chmod 0644 "$stage_tmp"
  local staged_sha
  staged_sha="$(sha256sum "$stage_tmp" | awk '{print $1}')"
  if [[ "$staged_sha" != "$expected_patched_sha256" ]]; then
    rm -f "$stage_tmp"
    echo "[v0135-patch] ERROR: Staged $label sha256 mismatch ($staged_sha)." >&2
    return 1
  fi
  mv -f "$stage_tmp" "$target_file"
  echo "[v0135-patch] Applied verified $label patch (sha256=$expected_patched_sha256)."
}

apply_verified_patch \
  "B1EqPYAs.js" \
  "${APP_DIR}/build/_app/immutable/chunks/B1EqPYAs.js" \
  "${APP_DIR}/build/_app/immutable/chunks/B1EqPYAs.js.orig" \
  "${PATCH_DIR}/B1EqPYAs.js" \
  "29d6b2a2e76eff38c3bd7602c006459ed8d19c405eeaa06b28da52b81347e31c" \
  "fe8dd603dcb71079f3b770b5fb4222495800e61e438fbaf93a458f68a62627f8"

apply_verified_patch \
  "CaoI0pp2.js" \
  "${APP_DIR}/build/_app/immutable/chunks/CaoI0pp2.js" \
  "${APP_DIR}/build/_app/immutable/chunks/CaoI0pp2.js.orig" \
  "${PATCH_DIR}/CaoI0pp2.js" \
  "7611058e08d300631a1d481bea550389eba07a5ac873611e814139f86f5bdd94" \
  "4ba267e48e304c3d5f4c720f665f397952863ea6ea5d4d762b137af3840e939e"

apply_verified_patch \
  "ask_user.py" \
  "${APP_DIR}/backend/open_webui/utils/ask_user.py" \
  "${APP_DIR}/backend/open_webui/utils/ask_user.py.orig" \
  "${PATCH_DIR}/ask_user.py" \
  "8538e5effbda42c310573e6a5be718b8ea655ddb90c5360b25bf1386a74e5c5d" \
  "984e19f255f7cadc6839147acee4502d58fd80f4c75ef7c90c61cb4fae89b16b"

apply_verified_patch \
  "builtin.py" \
  "${APP_DIR}/backend/open_webui/tools/builtin.py" \
  "${APP_DIR}/backend/open_webui/tools/builtin.py.orig" \
  "${PATCH_DIR}/builtin.py" \
  "1bd4ce2bd8a8aaf180a5a0783a616519968de62eaea1c87b54536c51e560d59c" \
  "7e0134597c37b08deb79845d84435c94b6fef3c0c342b58237934ddef18045b0"

apply_verified_patch \
  "middleware.py" \
  "${APP_DIR}/backend/open_webui/utils/middleware.py" \
  "${APP_DIR}/backend/open_webui/utils/middleware.py.orig" \
  "${PATCH_DIR}/middleware.py" \
  "919b4dc69c6356d65ed1198467710f00933de3b08825f5c5b96a5f3d5f066f7d" \
  "27af135db687dd76dbd37bc4d959830088158f505165d8632c6718f221daa7e8"

apply_verified_patch \
  "headers.py" \
  "${APP_DIR}/backend/open_webui/utils/headers.py" \
  "${APP_DIR}/backend/open_webui/utils/headers.py.orig" \
  "${PATCH_DIR}/headers.py" \
  "2601a71db5eadd258d5dc89b40023d4c470063357bdeafe939cbcda45a32a432" \
  "0d473be8a33c130bf0c988da3619512fbe862a641686e92de5e1155669e71506"

apply_verified_patch \
  "audio_init.py" \
  "${APP_DIR}/backend/open_webui/routers/audio/__init__.py" \
  "${APP_DIR}/backend/open_webui/routers/audio/__init__.py.orig" \
  "${PATCH_DIR}/audio_init.py" \
  "f22233f795444da1773f07043e478b77f915bde5633580a9f231b4eed864dd40" \
  "fda60a9adc6dd10f4b0555483cea528aaeb3bcd57604995ccc8f017aa92dfcdd"

apply_verified_patch \
  "audio_realtime.py" \
  "${APP_DIR}/backend/open_webui/routers/audio/realtime.py" \
  "${APP_DIR}/backend/open_webui/routers/audio/realtime.py.orig" \
  "${PATCH_DIR}/audio_realtime.py" \
  "0226a1501401e08804c3501474de847e454d12f98ae938eb83cfc678e1b4a830" \
  "aa7105cff27ddeb4e83f4bcd8a3fcc635e2285b1c68349bdff56e974d1e54aa2"

if [[ -f "${PATCH_DIR}/asset_versioner.py" ]]; then
  python3 "${PATCH_DIR}/asset_versioner.py" --build-dir "${APP_DIR}/build" --seeds B1EqPYAs.js CaoI0pp2.js
fi

exec bash "${APP_DIR}/backend/start.sh" "$@"
