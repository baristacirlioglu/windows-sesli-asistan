"""Build script for Atlas Windows distribution.

Usage::

    python scripts/build.py          # full build + smoke test
    python scripts/build.py --skip-smoke   # build only

Requirements:
    pip install pyinstaller
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SPEC_FILE = PROJECT_ROOT / "atlas.spec"
DIST_DIR = PROJECT_ROOT / "dist"
BUNDLE_DIR = DIST_DIR / "atlas-assistant"
EXE_NAME = "atlas-assistant.exe"


def run(cmd: list[str], *, cwd: Path | None = None) -> None:
    print(f"  → {' '.join(cmd)}", flush=True)
    result = subprocess.run(cmd, cwd=cwd or PROJECT_ROOT)
    if result.returncode != 0:
        print(f"FAILED (exit {result.returncode})", flush=True)
        sys.exit(result.returncode)


def build() -> None:
    print("=" * 60, flush=True)
    print("Atlas build — PyInstaller --onedir bundle", flush=True)
    print("=" * 60, flush=True)

    # 1. Lint + format check
    print("\n[1/4] Ruff format check …", flush=True)
    run([sys.executable, "-m", "ruff", "format", "--check", "."])

    print("\n[2/4] Ruff lint …", flush=True)
    run([sys.executable, "-m", "ruff", "check", "."])

    # 2. Tests
    print("\n[3/4] Pytest …", flush=True)
    run([sys.executable, "-m", "pytest", "-q", "--tb=short"])

    # 3. PyInstaller
    print("\n[4/4] PyInstaller build …", flush=True)
    run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            str(SPEC_FILE),
            "--noconfirm",
            "--distpath",
            str(DIST_DIR),
        ]
    )

    # 4. Copy .env.example next to exe (belt-and-suspenders — spec datas already does this)
    env_example_src = PROJECT_ROOT / ".env.example"
    env_example_dst = BUNDLE_DIR / ".env.example"
    if env_example_src.exists() and not env_example_dst.exists():
        import shutil

        shutil.copy2(env_example_src, env_example_dst)
        print(f"  Copied .env.example → {env_example_dst}", flush=True)

    print(f"\nBundle ready at: {BUNDLE_DIR}", flush=True)


def smoke() -> None:
    exe = BUNDLE_DIR / EXE_NAME
    if not exe.exists():
        print(f"ERROR: {exe} not found — run build first.", flush=True)
        sys.exit(1)

    print("\n" + "=" * 60, flush=True)
    print("Release smoke test …", flush=True)
    print("=" * 60, flush=True)
    run([str(exe), "--release-smoke"], cwd=BUNDLE_DIR)


def main() -> None:
    skip_smoke = "--skip-smoke" in sys.argv
    build()
    if not skip_smoke:
        smoke()
    print("\n✓ Done.", flush=True)


if __name__ == "__main__":
    main()
