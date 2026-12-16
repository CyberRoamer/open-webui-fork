#!/usr/bin/env python3
"""Deterministic canonical Open WebUI v0.13.5 patch rebuild and verification driver.

Builds B1EqPYAs.js (8 sequential patchers) and CaoI0pp2.js (TTS sanitizer) cleanly from
`.orig` sources inside an isolated staging directory (or updates shipped outputs when
passed `--write`), verifies full double-pass idempotency, validates ES module syntax
with `node --check`, and verifies SHA-256 parity against `patches/v0.13.5/` and its
manifested deployers (`patch_openwebui_v0135.py`, `openwebui_v0135_entrypoint.sh`, `Dockerfile`).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
PORTABLE_ROOT = SCRIPTS_DIR.parent
DEFAULT_PATCHES_DIR = PORTABLE_ROOT / "patches" / "v0.13.5"

B1_PIPELINE: tuple[tuple[str, str, str], ...] = (
    ("build_openwebui_v0135_call_askuser_patch.py", "apply_standard_voice_ask_user_patch", "B1EqPYAs.js"),
    ("build_openwebui_v0135_speech_coach_patch.py", "apply_speech_coach_patch", "B1EqPYAs.js"),
    ("build_openwebui_v0135_voice_fixes_patch.py", "apply_voice_fixes_patch", "B1EqPYAs.js"),
    ("build_openwebui_v0135_voice_remediation_patch.py", "apply_patch", "B1EqPYAs.js"),
    ("build_openwebui_v0135_speech_coach_v2_patch.py", "apply_speech_coach_v2_patch", "B1EqPYAs.js"),
    ("build_openwebui_v0135_voice_v4_patch.py", "apply_voice_v4_patch", "B1EqPYAs.js"),
    ("build_openwebui_v0135_voice_v5_patch.py", "apply_voice_v5_patch", "B1EqPYAs.js"),
    ("build_openwebui_v0135_live_mode_v6_patch.py", "apply_live_mode_v6_patch", "B1EqPYAs.js"),
    ("build_openwebui_v0135_voice_llm_readiness_patch.py", "apply_voice_llm_readiness_patch", "B1EqPYAs.js"),
    ("build_openwebui_v0135_native_audio_out_patch.py", "apply_native_audio_out_patch", "B1EqPYAs.js"),
    ("build_openwebui_v0135_stage_e_native_and_voice_patch.py", "apply_stage_e_native_and_voice_patch", "B1EqPYAs.js"),
    ("build_openwebui_v0135_stage_j_subtitle_sync_patch.py", "apply_stage_j_subtitle_sync_patch", "B1EqPYAs.js"),
)

TTS_BUILDER = ("build_openwebui_v0135_tts_sanitizer_patch.py", "apply_tts_sanitizer_patch", "CaoI0pp2.js")


def _load_script(path: Path):
    spec = importlib.util.spec_from_file_location(f"owui_builder_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module spec from {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_b1_pipeline(orig_text: str) -> tuple[str, list[tuple[str, int, str]]]:
    """Run Steps 1..8 on clean `B1EqPYAs.js.orig` text and return `(output, per_step_stats)`."""
    stats: list[tuple[str, int, str]] = []
    cur = orig_text
    for script_name, fn_name, _ in B1_PIPELINE:
        mod = _load_script(SCRIPTS_DIR / script_name)
        cur = getattr(mod, fn_name)(cur)
        stats.append((script_name, len(cur.encode("utf-8")), _sha256_text(cur)))
    return cur, stats


def run_tts_builder(orig_text: str) -> str:
    mod = _load_script(SCRIPTS_DIR / TTS_BUILDER[0])
    return getattr(mod, TTS_BUILDER[1])(orig_text)


def _check_py_compile(py_path: Path) -> None:
    """Compile Python file into a temporary .pyc so read-only mounts never fail."""
    with tempfile.NamedTemporaryFile(suffix=".pyc") as tmp_pyc:
        py_compile.compile(str(py_path), cfile=tmp_pyc.name, doraise=True)


def _sync_manifests(patches_dir: Path, targets) -> list[str]:
    """Deterministically sync patched SHA-256 digests into all three inline manifests."""
    patcher_path = patches_dir / "patch_openwebui_v0135.py"
    ep_path = patches_dir / "openwebui_v0135_entrypoint.sh"
    coolify_path = patches_dir / "coolify_entrypoint.sh"

    patcher_text = patcher_path.read_text(encoding="utf-8")
    ep_text = ep_path.read_text(encoding="utf-8")
    coolify_text = coolify_path.read_text(encoding="utf-8")
    updated: list[str] = []

    for target in targets:
        p_file = patches_dir / target.filename
        o_file = patches_dir / target.orig_filename
        if not p_file.is_file() or not o_file.is_file():
            raise RuntimeError(f"Missing target or .orig in {patches_dir}: {target.filename}")
        if _sha256_file(o_file) != target.expected_orig_sha256:
            raise RuntimeError(f"Orig SHA mismatch for {target.orig_filename} vs patch_openwebui_v0135.py")
        new_sha = _sha256_file(p_file)

        # Update patch_openwebui_v0135.py entry keyed by filename + orig hash
        pat_py = re.compile(
            rf'(filename="{re.escape(target.filename)}",\s*orig_filename="{re.escape(target.orig_filename)}",\s*'
            rf'expected_orig_sha256="{re.escape(target.expected_orig_sha256)}",\s*expected_patched_sha256=")[0-9a-f]{{64}}(")'
        )
        patcher_text, n_py = pat_py.subn(rf"\g<1>{new_sha}\g<2>", patcher_text, count=1)
        if n_py != 1:
            raise RuntimeError(f"Unable to locate PatchTarget SHA slot for {target.filename} in patch_openwebui_v0135.py")

        # Update entrypoint shell apply_verified_patch call keyed by label + orig hash
        pat_sh = re.compile(
            rf'("{re.escape(target.name)}"\s*\\\n(?:\s+"[^"]*"\s*\\\n){{3}}\s*"{re.escape(target.expected_orig_sha256)}"\s*\\\n\s*")[0-9a-f]{{64}}(")'
        )
        ep_text, n_ep = pat_sh.subn(rf"\g<1>{new_sha}\g<2>", ep_text, count=1)
        if n_ep != 1:
            raise RuntimeError(f"Unable to locate entrypoint SHA slot for {target.name} in openwebui_v0135_entrypoint.sh")
        coolify_text, n_co = pat_sh.subn(rf"\g<1>{new_sha}\g<2>", coolify_text, count=1)
        if n_co != 1:
            raise RuntimeError(f"Unable to locate entrypoint SHA slot for {target.name} in coolify_entrypoint.sh")

    for path, new_text in (
        (patcher_path, patcher_text),
        (ep_path, ep_text),
        (coolify_path, coolify_text),
    ):
        if path.read_text(encoding="utf-8") != new_text:
            path.write_text(new_text, encoding="utf-8")
            updated.append(path.name)
    return updated


def rebuild_and_verify(
    patches_dir: Path = DEFAULT_PATCHES_DIR,
    write: bool = False,
    require_node: bool = False,
    sync_manifests: bool = False,
) -> dict:
    patches_dir = patches_dir.resolve()
    b1_orig_path = patches_dir / "B1EqPYAs.js.orig"
    b1_ship_path = patches_dir / "B1EqPYAs.js"
    cao_orig_path = patches_dir / "CaoI0pp2.js.orig"
    cao_ship_path = patches_dir / "CaoI0pp2.js"

    for req in (b1_orig_path, b1_ship_path, cao_orig_path, cao_ship_path):
        if not req.is_file():
            raise FileNotFoundError(f"Required patch artifact missing: {req}")

    b1_orig = b1_orig_path.read_text(encoding="utf-8")
    cao_orig = cao_orig_path.read_text(encoding="utf-8")

    b1_pass1, b1_stats = run_b1_pipeline(b1_orig)
    b1_pass2, _ = run_b1_pipeline(b1_pass1)
    if b1_pass1 != b1_pass2:
        raise RuntimeError("B1EqPYAs.js pipeline is not idempotent across second run")

    cao_pass1 = run_tts_builder(cao_orig)
    cao_pass2 = run_tts_builder(cao_pass1)
    if cao_pass1 != cao_pass2:
        raise RuntimeError("CaoI0pp2.js builder is not idempotent across second run")

    b1_built_sha = _sha256_text(b1_pass1)
    cao_built_sha = _sha256_text(cao_pass1)

    if write:
        b1_ship_path.write_text(b1_pass1, encoding="utf-8")
        cao_ship_path.write_text(cao_pass1, encoding="utf-8")

    b1_ship_sha = _sha256_file(b1_ship_path)
    cao_ship_sha = _sha256_file(cao_ship_path)
    if b1_built_sha != b1_ship_sha:
        raise RuntimeError(
            f"Rebuilt B1EqPYAs.js sha256 ({b1_built_sha}) differs from shipped ({b1_ship_sha})"
        )
    if cao_built_sha != cao_ship_sha:
        raise RuntimeError(
            f"Rebuilt CaoI0pp2.js sha256 ({cao_built_sha}) differs from shipped ({cao_ship_sha})"
        )

    # Optionally sync inline SHA-256 manifests before verification
    patcher_mod = _load_script(patches_dir / "patch_openwebui_v0135.py")
    synced_manifests: list[str] = []
    if sync_manifests:
        synced_manifests = _sync_manifests(patches_dir, patcher_mod.TARGETS)
        patcher_mod = _load_script(patches_dir / "patch_openwebui_v0135.py")

    # Verify deployer manifest & both entrypoints consistently
    entrypoint_text = (patches_dir / "openwebui_v0135_entrypoint.sh").read_text(encoding="utf-8")
    coolify_text = (patches_dir / "coolify_entrypoint.sh").read_text(encoding="utf-8")
    for target in patcher_mod.TARGETS:
        p_file = patches_dir / target.filename
        o_file = patches_dir / target.orig_filename
        if not p_file.is_file() or not o_file.is_file():
            raise RuntimeError(f"Missing target or .orig in {patches_dir}: {target.filename}")
        if _sha256_file(p_file) != target.expected_patched_sha256:
            raise RuntimeError(f"Patched SHA mismatch for {target.filename} vs patch_openwebui_v0135.py")
        if _sha256_file(o_file) != target.expected_orig_sha256:
            raise RuntimeError(f"Orig SHA mismatch for {target.orig_filename} vs patch_openwebui_v0135.py")
        for manifest_name, manifest_text in (
            ("openwebui_v0135_entrypoint.sh", entrypoint_text),
            ("coolify_entrypoint.sh", coolify_text),
        ):
            if target.expected_patched_sha256 not in manifest_text:
                raise RuntimeError(f"{manifest_name} missing patched SHA for {target.filename}")
            if target.expected_orig_sha256 not in manifest_text:
                raise RuntimeError(f"{manifest_name} missing orig SHA for {target.orig_filename}")
        if target.filename.endswith(".py"):
            _check_py_compile(p_file)

    _check_py_compile(patches_dir / "asset_versioner.py")
    if (PORTABLE_ROOT / "tools" / "speech_coach_tool.py").is_file():
        _check_py_compile(PORTABLE_ROOT / "tools" / "speech_coach_tool.py")
    if (PORTABLE_ROOT / "tools" / "register_tool.py").is_file():
        _check_py_compile(PORTABLE_ROOT / "tools" / "register_tool.py")

    # Node ES module syntax verification in isolated temp files
    node_bin = shutil.which("node")
    if require_node and not node_bin:
        raise RuntimeError("`node` binary not found in PATH for JS syntax check")
    node_checked = False
    if node_bin:
        with tempfile.TemporaryDirectory(prefix="owui_verify_") as td:
            tmp = Path(td)
            b1_tmp = tmp / "B1EqPYAs.mjs"
            cao_tmp = tmp / "CaoI0pp2.mjs"
            b1_tmp.write_text(b1_pass1, encoding="utf-8")
            cao_tmp.write_text(cao_pass1, encoding="utf-8")
            for js_file in (b1_tmp, cao_tmp):
                res = subprocess.run([node_bin, "--check", str(js_file)], capture_output=True, text=True)
                if res.returncode != 0:
                    raise RuntimeError(f"node --check failed for {js_file.name}:\n{res.stderr}\n{res.stdout}")
        node_checked = True

    return {
        "patches_dir": str(patches_dir),
        "b1_sha256": b1_built_sha,
        "b1_steps": b1_stats,
        "cao_sha256": cao_built_sha,
        "targets_verified": len(patcher_mod.TARGETS),
        "node_checked": node_checked,
        "wrote_files": write,
        "synced_manifests": synced_manifests,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patches-dir", type=Path, default=DEFAULT_PATCHES_DIR)
    parser.add_argument("--write", action="store_true", help="Write rebuilt B1EqPYAs.js and CaoI0pp2.js to --patches-dir")
    parser.add_argument("--sync-manifests", action="store_true", help="Sync patched SHA-256 digests across all three manifests")
    parser.add_argument("--require-node", action="store_true", help="Fail if node is unavailable")
    args = parser.parse_args(argv)

    result = rebuild_and_verify(
        patches_dir=args.patches_dir,
        write=args.write,
        require_node=args.require_node,
        sync_manifests=args.sync_manifests,
    )
    print(f"patches_dir={result['patches_dir']}")
    for step_name, size, digest in result["b1_steps"]:
        print(f"  step {step_name}: bytes={size} sha256={digest}")
    print(f"B1EqPYAs.js sha256={result['b1_sha256']} (2-pass idempotent, matches shipped)")
    print(f"CaoI0pp2.js sha256={result['cao_sha256']} (2-pass idempotent, matches shipped)")
    if result["synced_manifests"]:
        print(f"synced_manifests={','.join(result['synced_manifests'])}")
    print(f"targets_verified={result['targets_verified']} node_checked={result['node_checked']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
