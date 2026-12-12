"""Shell-level fail-closed tests for Open WebUI v0.13.5 patch entrypoints (Docker + Coolify)."""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

PATCHES_V0135 = Path(__file__).resolve().parent.parent / "patches" / "v0.13.5"

# Exact canonical target layout & expected original hashes from the v0.13.5 entrypoints
TARGETS = [
    (
        "B1EqPYAs.js",
        "build/_app/immutable/chunks/B1EqPYAs.js",
        "29d6b2a2e76eff38c3bd7602c006459ed8d19c405eeaa06b28da52b81347e31c",
    ),
    (
        "CaoI0pp2.js",
        "build/_app/immutable/chunks/CaoI0pp2.js",
        "7611058e08d300631a1d481bea550389eba07a5ac873611e814139f86f5bdd94",
    ),
    (
        "ask_user.py",
        "backend/open_webui/utils/ask_user.py",
        "8538e5effbda42c310573e6a5be718b8ea655ddb90c5360b25bf1386a74e5c5d",
    ),
    (
        "builtin.py",
        "backend/open_webui/tools/builtin.py",
        "1bd4ce2bd8a8aaf180a5a0783a616519968de62eaea1c87b54536c51e560d59c",
    ),
    (
        "middleware.py",
        "backend/open_webui/utils/middleware.py",
        "919b4dc69c6356d65ed1198467710f00933de3b08825f5c5b96a5f3d5f066f7d",
    ),
    (
        "headers.py",
        "backend/open_webui/utils/headers.py",
        "2601a71db5eadd258d5dc89b40023d4c470063357bdeafe939cbcda45a32a432",
    ),
    (
        "audio_init.py",
        "backend/open_webui/routers/audio/__init__.py",
        "f22233f795444da1773f07043e478b77f915bde5633580a9f231b4eed864dd40",
    ),
    (
        "audio_realtime.py",
        "backend/open_webui/routers/audio/realtime.py",
        "0226a1501401e08804c3501474de847e454d12f98ae938eb83cfc678e1b4a830",
    ),
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _create_isolated_tree(tmp_root: Path, *, mode: str = "orig") -> tuple[Path, Path, Path]:
    """Build isolated app_dir + patch_dir backed by real v0.13.5 files (.orig / patched)."""
    app_dir = tmp_root / "app"
    patch_dir = tmp_root / "patch"
    patch_dir.mkdir(parents=True, exist_ok=True)
    app_dir.mkdir(parents=True, exist_ok=True)

    # Populate patch_dir with shipped patched artifacts + asset_versioner.py
    for label, _rel, _orig_sha in TARGETS:
        shutil.copy2(PATCHES_V0135 / label, patch_dir / label)
    shutil.copy2(PATCHES_V0135 / "asset_versioner.py", patch_dir / "asset_versioner.py")

    for label, rel, expected_orig_sha in TARGETS:
        dst = app_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        src = PATCHES_V0135 / (f"{label}.orig" if mode == "orig" else label)
        if not src.exists():
            raise AssertionError(f"Required fixture source missing: {src}")
        shutil.copy2(src, dst)
        if mode == "orig":
            assert _sha256(dst) == expected_orig_sha

    marker_file = tmp_root / "start_executed.marker"
    start_sh = app_dir / "backend" / "start.sh"
    start_sh.parent.mkdir(parents=True, exist_ok=True)
    start_sh.write_text(f"#!/usr/bin/env bash\necho started > '{marker_file}'\n", encoding="utf-8")
    start_sh.chmod(start_sh.stat().st_mode | stat.S_IXUSR)
    return app_dir, patch_dir, marker_file


def _run_entrypoint(script_name: str, app_dir: Path, patch_dir: Path) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["OPENWEBUI_APP_DIR"] = str(app_dir)
    env["OPENWEBUI_PATCH_DIR"] = str(patch_dir)
    env["AUTO_BOOTSTRAP_TOOLS"] = "false"
    return subprocess.run(
        ["bash", str(PATCHES_V0135 / script_name)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


class TestOpenWebUIEntrypointsFailClosed(unittest.TestCase):
    ENTRYPOINTS = ("openwebui_v0135_entrypoint.sh", "coolify_entrypoint.sh")

    def test_1_original_files_patched_and_verified(self):
        for ep in self.ENTRYPOINTS:
            with self.subTest(entrypoint=ep), tempfile.TemporaryDirectory() as td:
                app_dir, patch_dir, marker = _create_isolated_tree(Path(td), mode="orig")
                res = _run_entrypoint(ep, app_dir, patch_dir)
                self.assertEqual(res.returncode, 0, f"{ep} failed:\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
                self.assertTrue(marker.is_file(), f"{ep} did not execute start.sh")
                for label, rel, orig_sha in TARGETS:
                    target = app_dir / rel
                    bak = Path(f"{target}.orig")
                    self.assertTrue(bak.is_file(), f"Missing .orig backup for {label}")
                    self.assertEqual(_sha256(bak), orig_sha)
                    self.assertEqual(_sha256(target), _sha256(patch_dir / label))
                self.assertTrue((app_dir / "build" / ".patch-asset-manifest.json").is_file())

    def test_2_already_patched_files_are_idempotent_and_preserved(self):
        for ep in self.ENTRYPOINTS:
            with self.subTest(entrypoint=ep), tempfile.TemporaryDirectory() as td:
                app_dir, patch_dir, marker = _create_isolated_tree(Path(td), mode="patched")
                inodes_before = {label: (app_dir / rel).stat().st_ino for label, rel, _ in TARGETS}
                res1 = _run_entrypoint(ep, app_dir, patch_dir)
                self.assertEqual(res1.returncode, 0, f"{ep} pass 1 failed:\n{res1.stderr}")
                self.assertTrue(marker.is_file())
                for label, rel, _ in TARGETS:
                    # Must not overwrite/rewrite already-patched files or create bogus .orig backups of patched files
                    self.assertEqual((app_dir / rel).stat().st_ino, inodes_before[label])
                    self.assertEqual(_sha256(app_dir / rel), _sha256(patch_dir / label))
                    self.assertFalse(Path(f"{app_dir / rel}.orig").exists())
                # Second pass remains idempotent
                marker.unlink()
                res2 = _run_entrypoint(ep, app_dir, patch_dir)
                self.assertEqual(res2.returncode, 0, f"{ep} pass 2 failed:\n{res2.stderr}")
                self.assertTrue(marker.is_file())

    def test_3_unexpected_checksum_fails_closed_with_diagnostic(self):
        for ep in self.ENTRYPOINTS:
            with self.subTest(entrypoint=ep), tempfile.TemporaryDirectory() as td:
                app_dir, patch_dir, marker = _create_isolated_tree(Path(td), mode="orig")
                corrupted = app_dir / "backend/open_webui/routers/audio/realtime.py"
                corrupted.write_text("# corrupted upstream mismatch\n", encoding="utf-8")
                bad_sha = _sha256(corrupted)

                res = _run_entrypoint(ep, app_dir, patch_dir)
                self.assertNotEqual(res.returncode, 0, f"{ep} must fail on unexpected checksum")
                self.assertFalse(marker.is_file(), f"{ep} started app despite unexpected checksum")
                self.assertIn("audio_realtime.py", res.stderr)
                self.assertIn(bad_sha, res.stderr)
                self.assertEqual(_sha256(corrupted), bad_sha)
                self.assertFalse((app_dir / "build" / ".patch-asset-manifest.json").exists())

    def test_4_missing_target_fails_closed_with_diagnostic(self):
        for ep in self.ENTRYPOINTS:
            with self.subTest(entrypoint=ep), tempfile.TemporaryDirectory() as td:
                app_dir, patch_dir, marker = _create_isolated_tree(Path(td), mode="orig")
                missing = app_dir / "build/_app/immutable/chunks/B1EqPYAs.js"
                missing.unlink()

                res = _run_entrypoint(ep, app_dir, patch_dir)
                self.assertNotEqual(res.returncode, 0, f"{ep} must fail on missing target")
                self.assertFalse(marker.is_file(), f"{ep} started app despite missing target")
                self.assertIn("B1EqPYAs.js", res.stderr)
                self.assertIn(str(missing), res.stderr)
                self.assertFalse((app_dir / "build" / ".patch-asset-manifest.json").exists())

    def test_5_multiple_targets_with_one_invalid_never_starts_partial_ui(self):
        for ep in self.ENTRYPOINTS:
            with self.subTest(entrypoint=ep), tempfile.TemporaryDirectory() as td:
                app_dir, patch_dir, marker = _create_isolated_tree(Path(td), mode="orig")
                # Mark first two targets as already patched, third valid orig, fifth invalid checksum
                for label, rel, _ in TARGETS[:2]:
                    shutil.copy2(patch_dir / label, app_dir / rel)
                invalid_label, invalid_rel, _ = TARGETS[4]  # middleware.py
                (app_dir / invalid_rel).write_text("# tampered upstream file\n", encoding="utf-8")

                res = _run_entrypoint(ep, app_dir, patch_dir)
                self.assertNotEqual(res.returncode, 0, f"{ep} must abort when any target is invalid")
                self.assertFalse(marker.is_file(), f"{ep} allowed partial patch boot")
                self.assertIn(invalid_label, res.stderr)
                self.assertFalse((app_dir / "build" / ".patch-asset-manifest.json").exists())

    def test_6_container_healthchecks_support_cold_boot_port_env_and_error_logs(self):
        root = PATCHES_V0135.parent.parent
        dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("--start-period=120s", dockerfile)
        self.assertIn("--retries=10", dockerfile)
        self.assertIn('curl -fsS "http://127.0.0.1:${PORT:-8080}/health" || exit 1', dockerfile)
        self.assertNotIn("curl -s -f http://localhost:8080/health", dockerfile)

        for compose_name in ("docker-compose.coolify.yml", "docker-compose.yml.template"):
            raw = (root / compose_name).read_text(encoding="utf-8")
            self.assertIn("start_period: 120s", raw, f"{compose_name} missing cold-boot start_period")
            self.assertIn("retries: 10", raw, f"{compose_name} retries too low for cold boot")
            self.assertIn(
                'curl -fsS http://127.0.0.1:$${PORT:-8080}/health || exit 1',
                raw,
                f"{compose_name} must use curl -fsS and runtime $$PORT healthcheck",
            )


if __name__ == "__main__":
    unittest.main()
