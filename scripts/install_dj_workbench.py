#!/usr/bin/env python3
"""Install the DJ plugin's skills and per-machine Python runtime in this project."""

import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "plugins/arrie-import-playlist"
SKILLS = ("dj-prepare-export", "dj-finish-pn-mik", "dj-consolidate-playlist")
CONTEXT = (
    "README.md",
    "docs/playlist-import.md",
    "docs/playlist-import-workflow.mmd",
)
RUNTIME_IMPORTS = (
    "import imageio_ffmpeg, mutagen, numpy, pyrekordbox; "
    "import subprocess; "
    "subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-version'], "
    "stdout=subprocess.DEVNULL, check=True)"
)


def project_path(relative):
    path = ROOT / relative
    if not path.resolve().is_relative_to(ROOT):
        raise SystemExit(f"Path resolves outside the project: {path}")
    return path


def runtime_path():
    identity = f"{platform.node()}-{platform.system()}-{platform.machine()}"
    host = re.sub(r"[^a-zA-Z0-9_.-]", "-", identity).strip(".-")[:90]
    suffix = hashlib.sha256(f"{identity}:{ROOT}".encode()).hexdigest()[:10]
    return project_path(f".runtime/dj-{host}-{suffix}")


def verify_contents():
    manifest = json.loads((PACKAGE / "plugin.json").read_text())
    if manifest["name"] != "arrie-import-playlist":
        raise SystemExit("Unexpected DJ plugin identity.")
    for name in SKILLS:
        if not project_path(f"plugins/arrie-import-playlist/skills/{name}/SKILL.md").is_file():
            raise SystemExit(f"Plugin skill is missing: {name}. Check the workspace checkout and plug-in bundle.")
    checksums = json.loads((PACKAGE / "skill-checksums.json").read_text())
    for name, expected in checksums.items():
        file = project_path(Path("plugins/arrie-import-playlist") / name)
        if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != expected:
            raise SystemExit(f"Plugin file is missing or differs from its manifest: {file}")
    for path in CONTEXT:
        context = project_path(path)
        if not context.is_file() or context.stat().st_size == 0:
            raise SystemExit(f"Project handoff is missing or empty: {path}. Check the workspace checkout.")


def register_skills(check_only):
    directory = project_path(".agents/skills")
    for name in SKILLS:
        path = directory / name
        target = project_path(f"plugins/arrie-import-playlist/skills/{name}")
        if path.is_symlink() and path.resolve() == target:
            continue
        if path.exists() or path.is_symlink():
            raise SystemExit(f"Existing project skill is different. Preserved: {path}")
        if check_only:
            raise SystemExit(f"Project skill is not registered: {path}")
    if not check_only:
        directory.mkdir(parents=True, exist_ok=True)
        for name in SKILLS:
            target = PACKAGE / "skills" / name
            path = directory / name
            if not path.is_symlink():
                path.symlink_to(os.path.relpath(target, directory), target_is_directory=True)


def configure_runtime(runtime, check_only):
    python = runtime / "venv/bin/python"
    requirements = project_path("scripts/dj-workflow-requirements.txt")
    receipt = runtime / "requirements.sha256"
    digest = hashlib.sha256(requirements.read_bytes()).hexdigest()
    signature_matches = receipt.is_file() and receipt.read_text().strip() == digest
    scratch = project_path(".runtime/scratch")
    environment = {
        key: value for key, value in os.environ.items()
        if key not in {"PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"}
        and (not key.startswith("PIP_") or key in {"PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL", "PIP_TRUSTED_HOST"})
    }
    environment.update(
        TMPDIR=str(scratch),
        TMP=str(scratch),
        TEMP=str(scratch),
        PYTHONDONTWRITEBYTECODE="1",
        PIP_CONFIG_FILE=os.devnull,
        PIP_NO_CACHE_DIR="1",
        PIP_DISABLE_PIP_VERSION_CHECK="1",
    )
    if not check_only:
        scratch.mkdir(parents=True, exist_ok=True)
        project_path((runtime / "venv").relative_to(ROOT))
        if not python.exists():
            subprocess.run([sys.executable, "-m", "venv", str(runtime / "venv")], env=environment, check=True)
        if not signature_matches:
            subprocess.run(
                [str(python), "-m", "pip", "install", "-r", str(requirements)],
                env=environment,
                check=True,
            )
    elif not python.is_file() or not signature_matches:
        raise SystemExit("Project runtime is missing or needs an update. Run the installer.")
    subprocess.run([str(python), "-c", RUNTIME_IMPORTS], env=environment, check=True)
    if not check_only and not signature_matches:
        receipt.write_text(digest + "\n")


def main():
    if sys.version_info < (3, 9):
        raise SystemExit("Use an existing Python 3.9 or newer. Python 3.11 or 3.12 is preferred.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills-only", action="store_true", help="Skip Python dependency setup")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--check", action="store_true", help="Verify the installation without writing files")
    options.add_argument("--python-path", action="store_true", help="Print the machine-specific interpreter path")
    args = parser.parse_args()
    runtime = runtime_path()
    if args.python_path:
        print(runtime / "venv/bin/python")
        return
    verify_contents()
    if not args.skills_only:
        if not args.check and sys.version_info >= (3, 13):
            raise SystemExit("Use Python 3.9–3.12 for these pinned packages, for example python3.12 scripts/install_dj_workbench.py.")
        configure_runtime(runtime, args.check)
    register_skills(args.check)
    print("Verified project skills:", ", ".join(SKILLS))
    print("Playlist importer documentation and packaged skill checksums verified.")
    if not args.skills_only:
        print("Python:", runtime / "venv/bin/python")


if __name__ == "__main__":
    main()
