"""Regression tests for the canonical Open WebUI v0.13.5 8-builder JS pipeline and packaging."""

from __future__ import annotations

import hashlib
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PORTABLE_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PORTABLE_ROOT / "scripts"
PATCHES_V0135 = PORTABLE_ROOT / "patches" / "v0.13.5"

sys.path.insert(0, str(SCRIPTS_DIR))
import rebuild_and_verify  # noqa: E402


def _load(name: str):
    path = SCRIPTS_DIR / name
    spec = importlib.util.spec_from_file_location(f"test_mod_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class TestOpenWebUIV0135PatchPipeline(unittest.TestCase):
    def test_clean_orig_through_all_eight_builders_matches_shipped_byte_for_byte(self):
        result = rebuild_and_verify.rebuild_and_verify(
            patches_dir=PATCHES_V0135,
            write=False,
            require_node=bool(shutil.which("node")),
        )
        shipped_b1_sha = hashlib.sha256((PATCHES_V0135 / "B1EqPYAs.js").read_bytes()).hexdigest()
        shipped_cao_sha = hashlib.sha256((PATCHES_V0135 / "CaoI0pp2.js").read_bytes()).hexdigest()
        self.assertEqual(result["b1_sha256"], shipped_b1_sha)
        self.assertEqual(result["cao_sha256"], shipped_cao_sha)
        self.assertEqual(result["targets_verified"], 8)

    def test_step5_already_contains_stt_model_and_step7_applies_remaining_hunks_idempotently(self):
        orig = (PATCHES_V0135 / "B1EqPYAs.js.orig").read_text(encoding="utf-8")
        cur = orig
        for fname, fn_name, _ in rebuild_and_verify.B1_PIPELINE[:5]:
            mod = _load(fname)
            cur = getattr(mod, fn_name)(cur)

        # Step 5 output must already embed the 5-argument __owuiTranscribeCoach with sttModel
        self.assertIn(
            "window.__owuiTranscribeCoach = async function(token, file, language, enforceLanguage, sttModel)",
            cur,
        )
        self.assertEqual(cur.count('if (sttModel && String(sttModel).trim()) fd.append("stt_model", String(sttModel).trim());'), 1)

        # Apply Step 6 (voice v4) then Step 7 (voice v5)
        v4_mod = _load("build_openwebui_v0135_voice_v4_patch.py")
        cur = v4_mod.apply_voice_v4_patch(cur)
        v5_mod = _load("build_openwebui_v0135_voice_v5_patch.py")
        after_v5 = v5_mod.apply_voice_v5_patch(cur)

        # SttModel line in __owuiTranscribeCoach must NOT be duplicated
        self.assertEqual(
            after_v5.count('if (sttModel && String(sttModel).trim()) fd.append("stt_model", String(sttModel).trim());'),
            1,
        )
        # All remaining Step 7 hunks MUST be applied
        for required_v5 in (
            "/*OWUI_VOICE_V5*/",
            'stt_model:d.sttModel||""',
            "setSttModel(m0){if(this.connected)",
            'sttModel:String(c()?.audio?.stt?.whisperModel||"").trim()',
            'data-testid="call-stt-model"',
            'Auto (Active STT Preset)',
            "_setSttModel=async v=>",
            "_setRtSttModel=async v0=>",
            "_effSttModel=",
            "_effRtSttModel=",
            'if(_mSel&&_mSel.value!==mv)_mSel.value=mv;',
        ):
            self.assertIn(required_v5, after_v5, f"Missing Step 7 hunk output: {required_v5}")

        # Re-running Step 7 alone is strictly idempotent
        self.assertEqual(v5_mod.apply_voice_v5_patch(after_v5), after_v5)

        # Re-running Steps 1..7 cleanly from `after_v5` stays identical
        twice = after_v5
        for fname, fn_name, _ in rebuild_and_verify.B1_PIPELINE[:7]:
            mod = _load(fname)
            twice = getattr(mod, fn_name)(twice)
        self.assertEqual(twice, after_v5)

    def test_step7_supports_legacy_four_arg_and_fails_cleanly_on_unexpected_divergence(self):
        v5_mod = _load("build_openwebui_v0135_voice_v5_patch.py")
        after_v6 = (PATCHES_V0135 / "B1EqPYAs.js.orig").read_text(encoding="utf-8")
        for fname, fn_name, _ in rebuild_and_verify.B1_PIPELINE[:6]:
            after_v6 = getattr(_load(fname), fn_name)(after_v6)

        # Simulate older Step 5 bundle that only had 4 args -> Step 7 Hunk 1 must upgrade it cleanly
        old_fn_sig = "    window.__owuiTranscribeCoach = async function(token, file, language, enforceLanguage, sttModel) {\n"
        old_fn_stt = '\n        if (sttModel && String(sttModel).trim()) fd.append("stt_model", String(sttModel).trim());'
        four_arg_v6 = after_v6.replace(
            old_fn_sig,
            "    window.__owuiTranscribeCoach = async function(token, file, language, enforceLanguage) {\n",
            1,
        ).replace(old_fn_stt, "", 1)
        upgraded = v5_mod.apply_voice_v5_patch(four_arg_v6)
        self.assertEqual(upgraded, v5_mod.apply_voice_v5_patch(after_v6))

        # Unexpected divergence in __owuiTranscribeCoach must fail loudly
        corrupted_coach = after_v6.replace(old_fn_sig, "    window.__owuiTranscribeCoach = async function(broken) {\n", 1)
        with self.assertRaises(RuntimeError) as ctx:
            v5_mod.apply_voice_v5_patch(corrupted_coach)
        self.assertIn("Unexpected state", str(ctx.exception))

        # Unexpected divergence in an unrelated Step 7 hunk (without PATCH_MARKER) must also fail loudly
        corrupted_rt = after_v6.replace("setTtsLanguage(o,e0)", "setTtsLanguageRenamed(o,e0)", 1)
        with self.assertRaises(RuntimeError):
            v5_mod.apply_voice_v5_patch(corrupted_rt)

    def test_all_builders_resolve_canonical_paths_and_run_outside_repo_root(self):
        expected_b1 = (PATCHES_V0135 / "B1EqPYAs.js").resolve()
        expected_cao = (PATCHES_V0135 / "CaoI0pp2.js").resolve()
        for fname, _, target in rebuild_and_verify.B1_PIPELINE + (rebuild_and_verify.TTS_BUILDER,):
            script_path = SCRIPTS_DIR / fname
            text = script_path.read_text(encoding="utf-8")
            self.assertNotIn("/mnt/ai-docker/gateway", text, f"Stale gateway path left in {fname}")
            mod = _load(fname)
            resolved_default = (
                getattr(mod, "DEFAULT_PATH", None)
                or getattr(mod, "DEFAULT_PATCHED_PATH", None)
                or getattr(mod, "DEFAULT_TARGET", None)
            ).resolve()
            self.assertEqual(resolved_default, expected_b1 if target == "B1EqPYAs.js" else expected_cao)

        # Invoke each builder CLI from cwd=/tmp against temporary copies (no canonical writes)
        with tempfile.TemporaryDirectory(prefix="owui_cli_test_") as td:
            tmp = Path(td)
            b1_tmp = tmp / "B1EqPYAs.js"
            cao_tmp = tmp / "CaoI0pp2.js"
            b1_tmp.write_bytes((PATCHES_V0135 / "B1EqPYAs.js.orig").read_bytes())
            cao_tmp.write_bytes((PATCHES_V0135 / "CaoI0pp2.js.orig").read_bytes())

            for fname, _, _ in rebuild_and_verify.B1_PIPELINE:
                cmd = [sys.executable, str(SCRIPTS_DIR / fname), "--path", str(b1_tmp)]
                proc = subprocess.run(cmd, cwd="/tmp", capture_output=True, text=True, check=False)
                self.assertEqual(proc.returncode, 0, f"{fname} failed from /tmp:\n{proc.stderr}\n{proc.stdout}")

            proc_tts = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / rebuild_and_verify.TTS_BUILDER[0]), "--path", str(cao_tmp)],
                cwd="/tmp",
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_tts.returncode, 0, proc_tts.stderr)

            self.assertEqual(b1_tmp.read_bytes(), (PATCHES_V0135 / "B1EqPYAs.js").read_bytes())
            self.assertEqual(cao_tmp.read_bytes(), (PATCHES_V0135 / "CaoI0pp2.js").read_bytes())

            # --check on already-patched files succeeds from /tmp without mutation
            for fname, _, _ in rebuild_and_verify.B1_PIPELINE:
                proc_chk = subprocess.run(
                    [sys.executable, str(SCRIPTS_DIR / fname), "--path", str(b1_tmp), "--check"],
                    cwd="/tmp",
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc_chk.returncode, 0, proc_chk.stderr)

    def test_speech_coach_tool_canonical_v2_and_patcher_fallback_path(self):
        tool_src = (PORTABLE_ROOT / "tools" / "speech_coach_tool.py").read_text(encoding="utf-8")
        self.assertIn("version: 2.0.0", tool_src)
        self.assertNotIn("gateway-api:8000", tool_src)

        patcher_src = (PATCHES_V0135 / "patch_openwebui_v0135.py").read_text(encoding="utf-8")
        self.assertNotIn("open-webui-patches", patcher_src)

    def test_rebuild_and_verify_detects_coolify_drift_and_sync_manifests(self):
        with tempfile.TemporaryDirectory(prefix="owui_sync_test_") as td:
            tmp_patches = Path(td) / "v0.13.5"
            shutil.copytree(PATCHES_V0135, tmp_patches)

            # Corrupt a coolify entrypoint patched SHA -> verification must fail closed
            coolify_path = tmp_patches / "coolify_entrypoint.sh"
            orig_coolify = coolify_path.read_text(encoding="utf-8")
            corrupted = orig_coolify.replace(
                hashlib.sha256((PATCHES_V0135 / "B1EqPYAs.js").read_bytes()).hexdigest(),
                "0" * 64,
                1,
            )
            coolify_path.write_text(corrupted, encoding="utf-8")
            with self.assertRaises(RuntimeError) as ctx:
                rebuild_and_verify.rebuild_and_verify(patches_dir=tmp_patches, require_node=False)
            self.assertIn("coolify_entrypoint.sh", str(ctx.exception))

            # --sync-manifests deterministically heals all three manifests cleanly
            res = rebuild_and_verify.rebuild_and_verify(
                patches_dir=tmp_patches,
                require_node=False,
                sync_manifests=True,
            )
            self.assertIn("coolify_entrypoint.sh", res["synced_manifests"])
            self.assertEqual(coolify_path.read_text(encoding="utf-8"), orig_coolify)


if __name__ == "__main__":
    unittest.main()
