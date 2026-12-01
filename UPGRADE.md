# Open WebUI Upgrade Runbook & Maintenance Guide

This runbook describes the procedure for upgrading Open WebUI container images while retaining all custom tools, valves, image connections, and user data.

---

## 1. Upgrade Philosophy & Compatibility

Open WebUI **`v0.13.5`** runs on the pinned upstream image `ghcr.io/open-webui/open-webui:v0.13.5` paired with **canonical SHA-256-verified compatibility patches** in `patches/v0.13.5/` (rebuilt deterministically via `scripts/` — see [`README.md`](README.md)):

1. **Automatic Startup Patching & Upstream Safety:** `patches/v0.13.5/openwebui_v0135_entrypoint.sh` (bind-mount deployments) and `patches/v0.13.5/coolify_entrypoint.sh` (self-contained image builds) check every target file's SHA-256 at boot (`B1EqPYAs.js`, `CaoI0pp2.js`, `ask_user.py`, `builtin.py`, `middleware.py`, `headers.py`, `audio_init.py`, `audio_realtime.py`), back up `.orig` baselines, run `asset_versioner.py`, and swap atomically. When upgrading to a newer Open WebUI release (e.g., `v0.14.0+`) where chunk hashes differ, the entrypoint **refuses to overwrite** any unexpected file.
2. **Legacy Migration History (`v0.11.1` -> `v0.13.4` -> `v0.13.5`):** Legacy v0.11.1 router/bundle patches (`optional-patches/legacy_v0.11.1/`) are retired; the previous v0.13.4 single-chunk AudioWorklet patch (`patches/v0.13.4/BnHPywC-.js`) is archived in `patches/v0.13.4/` for historical v0.13.4 rollback only.
3. **Database Backward Compatibility:** Open WebUI uses Alembic for automatic schema migrations upon startup.
4. **Persistent Custom Tools:** Custom tools (`speech_coach` v2.0.0 from `tools/speech_coach_tool.py`) and their Valves reside in `webui.db` inside the persistent volume (`OPEN_WEBUI_DATA_DIR`).
5. **Idempotent Re-registration:** Running `install.sh` or `tools/register_tool.py` safely syncs tool code, metadata (`2.0.0`), and Valves without creating duplicates.

---

## 2. Pre-Upgrade Backup Procedure

Always perform a snapshot backup of your persistent data before initiating an upgrade:

```bash
# 1. Navigate to the portable package directory
cd /opt/open-webui-portable

# 2. Identify your data directory
DATA_DIR=$(grep OPEN_WEBUI_DATA_DIR .env | cut -d= -f2 || echo "./data")
BACKUP_DIR="./backups/backup_$(date +%Y%m%d_%H%M%S)"

# 3. Create timestamped backup
mkdir -p "$BACKUP_DIR"
cp -r "$DATA_DIR/webui.db" "$BACKUP_DIR/"
cp -r "$DATA_DIR/uploads" "$BACKUP_DIR/" 2>/dev/null || true
cp .env "$BACKUP_DIR/"
cp docker-compose.yml "$BACKUP_DIR/"

echo "Backup created at $BACKUP_DIR"
```

---

## 3. Step-by-Step Upgrade Procedure

### Step 1: Update the Target Image Tag

In `docker-compose.yml` (or `docker-compose.yml.template`), update the image tag:

```yaml
services:
  open-webui:
    image: ghcr.io/open-webui/open-webui:<NEW_VERSION_TAG>
    # e.g., ghcr.io/open-webui/open-webui:v0.14.0
```

### Step 2: Pull the New Image

```bash
docker compose pull
```

### Step 3: Restart the Service

```bash
docker compose up -d
```

### Step 4: Monitor Container Startup & Database Migration

Open WebUI automatically runs Alembic database migrations during initial startup:

```bash
docker compose logs -f open-webui
```

Look for:
```
INFO: Applying alembic migrations...
INFO: Migrations complete.
INFO: Application startup complete.
```

### Step 5: Verify Tool & Valves State

Execute `register_tool.py` in check mode:

```bash
python3 tools/register_tool.py --db "$DATA_DIR/webui.db" --check
```

If needed, update the tool to the latest canonical version:
```bash
python3 tools/register_tool.py \
    --db "$DATA_DIR/webui.db" \
    --litellm-url "$(grep LITELLM_BASE_URL .env | cut -d= -f2)" \
    --api-key "$(grep LITELLM_API_KEY .env | cut -d= -f2)"
```

### Step 6: Execute Integration Validation

Run the 14-point validation suite to verify complete functionality:

```bash
python3 validate.py
```

All 14 tests must pass:
- Text completion
- Image model discovery & generation routing
- Audio STT / TTS
- Speech Coach speaking practice & pronunciation assessment
- Realtime voice WebSocket handshake

---

## 4. Rollback Procedure

### A. Rollback Only the v0.13.5 Runtime Patches (Live Container)

```bash
python3 patches/v0.13.5/patch_openwebui_v0135.py --status
python3 patches/v0.13.5/patch_openwebui_v0135.py --rollback
# Reapply if needed:
python3 patches/v0.13.5/patch_openwebui_v0135.py --patch
```
Note: `--rollback` restores versioned static assets via `asset_versioner.py --rollback` and verifies `.orig` checksums before restoring each file cleanly. For archived `v0.13.4` deployments, `patches/v0.13.4/patch_openwebui_v0134_realtime.py` remains available. To disable automatic patching across container recreations, remove the `entrypoint` and `/opt/realtime-patch/*` mounts from `docker-compose.yml`.

### B. Full Container & Database Rollback

If the new Open WebUI image encounters incompatibilities or bugs:

```bash
# 1. Stop the container
docker compose down

# 2. Restore database from backup
cp "$BACKUP_DIR/webui.db" "$DATA_DIR/webui.db"

# 3. Revert image tag in docker-compose.yml
# (Change back to previous known good image, e.g. v0.13.4)

# 4. Relaunch container
docker compose up -d

# 5. Verify health
curl -s http://localhost:3000/health && echo "Rollback successful"
```
