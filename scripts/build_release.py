from __future__ import annotations

import argparse
import os
import shutil
import socket
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SPEC_PATH = ROOT / "packaging" / "stratos_quant.spec"
BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT / "dist"
ONEDIR_NAME = "stratos-quant"
PNG_ICON_PATH = ROOT / "logoStrat.png"
ICO_ICON_PATH = BUILD_DIR / "logoStrat.ico"
TARGET_NAMES = (
    "stratos-quant-ui",
    "stratos-quant-strategies",
)
MACHO_MAGICS = {
    0xFEEDFACF,  # MH_MAGIC_64
    0xCFFAEDFE,  # MH_CIGAM_64
    0xCAFEBABE,  # FAT_MAGIC
    0xBEBAFECA,  # FAT_CIGAM
}


def exe_names() -> tuple[str, ...]:
    suffix = ".exe" if sys.platform == "win32" else ""
    return tuple(f"{name}{suffix}" for name in TARGET_NAMES)


def assert_supported_platform() -> None:
    if sys.platform not in {"win32", "darwin"}:
        raise SystemExit(f"Unsupported platform {sys.platform!r}; expected 'win32' or 'darwin'.")
    if struct.calcsize("P") != 8:
        raise SystemExit(f"64-bit Python is required (pointer_bytes={struct.calcsize('P')}).")


def verify_binary_format(bin_path: Path) -> None:
    if not bin_path.is_file():
        raise FileNotFoundError(f"Executable not found: {bin_path}")
    if sys.platform == "win32":
        with bin_path.open("rb") as fh:
            dos_header = fh.read(64)
            if len(dos_header) < 64 or dos_header[:2] != b"MZ":
                raise ValueError(f"{bin_path} is not a valid MZ executable")
            pe_offset = struct.unpack_from("<I", dos_header, 0x3C)[0]
            fh.seek(pe_offset)
            if fh.read(4) != b"PE\x00\x00":
                raise ValueError(f"{bin_path} is missing PE signature")
            machine = struct.unpack_from("<H", fh.read(20), 0)[0]
            if machine != 0x8664:
                raise ValueError(f"{bin_path} machine=0x{machine:04x}, expected 0x8664 (AMD64)")
            opt_magic = struct.unpack_from("<H", fh.read(2), 0)[0]
            if opt_magic != 0x020B:
                raise ValueError(f"{bin_path} optional magic=0x{opt_magic:04x}, expected 0x020B (PE32+)")
        return

    with bin_path.open("rb") as fh:
        header = fh.read(4)
        if len(header) < 4:
            raise ValueError(f"{bin_path} is truncated")
        magic_be = struct.unpack(">I", header)[0]
        magic_le = struct.unpack("<I", header)[0]
        if magic_be not in MACHO_MAGICS and magic_le not in MACHO_MAGICS:
            raise ValueError(f"{bin_path} is not a valid 64-bit Mach-O binary (magic={header.hex()})")
    if not os.access(bin_path, os.X_OK):
        raise PermissionError(f"{bin_path} is not marked executable")


def ensure_ico_icon() -> None:
    if not PNG_ICON_PATH.is_file():
        return
    from PIL import Image

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    with Image.open(PNG_ICON_PATH) as img:
        img.save(
            ICO_ICON_PATH,
            format="ICO",
            sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
    print(f"Generated icon: {ICO_ICON_PATH}")


def _clear_directory_contents(directory: Path) -> None:
    if not directory.is_dir():
        return
    for child in directory.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def cmd_build(clean: bool) -> int:
    assert_supported_platform()
    ensure_ico_icon()
    env = os.environ.copy()
    env["BUILD_MODE"] = "onedir"
    staging_dist = BUILD_DIR / "_dist"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--workpath",
        str(BUILD_DIR),
        "--distpath",
        str(staging_dist),
    ]
    if clean:
        cmd.append("--clean")
    cmd.append(str(SPEC_PATH))

    print("Running:", " ".join(cmd), "(BUILD_MODE=onedir)", flush=True)
    res = subprocess.run(cmd, cwd=str(ROOT), env=env)
    if res.returncode != 0:
        return res.returncode

    out_dir = DIST_DIR / ONEDIR_NAME
    staged_out = staging_dist / ONEDIR_NAME
    out_dir.mkdir(parents=True, exist_ok=True)
    _clear_directory_contents(out_dir)
    for child in staged_out.iterdir():
        shutil.move(str(child), str(out_dir / child.name))

    print("\nBuilt executables:")
    for exe_name in exe_names():
        exe_path = out_dir / exe_name
        size_mb = exe_path.stat().st_size / (1024 * 1024)
        print(f"  {exe_path} ({size_mb:.2f} MB)")
    return 0


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _run_checked(cmd: list[str], cwd: Path, env: dict[str, str], timeout: int = 90) -> None:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr)
        raise SystemExit(f"Command failed ({proc.returncode}): {' '.join(cmd)}")


def _create_smoke_db(db_path: Path) -> None:
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE accounts (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            currency_code TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            is_simulated INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE portfolios (
            id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            strategy_recommendation TEXT DEFAULT ''
        );
        CREATE TABLE asset_classes (
            code VARCHAR(32) PRIMARY KEY,
            name TEXT NOT NULL
        );
        CREATE TABLE securities (
            id INTEGER PRIMARY KEY,
            ticker TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            asset_class TEXT NOT NULL,
            currency_code TEXT NOT NULL
        );
        INSERT INTO accounts (id, name, currency_code, is_active, is_simulated)
        VALUES (1, 'Smoke Account', 'GBP', 1, 0);
        INSERT INTO portfolios (id, account_id, name, is_active)
        VALUES (1, 1, 'Smoke Portfolio', 1);
        INSERT INTO asset_classes (code, name)
        VALUES ('EQUITY', 'Equity'), ('CASH', 'Cash');
        """
    )
    conn.commit()
    conn.close()


def verify_bundle_contents(out_dir: Path) -> None:
    internal_dir = out_dir / "_internal"
    required_paths = [
        internal_dir / "gradio",
        internal_dir / "gradio_client",
        internal_dir / "pybroker",
        internal_dir / "numba",
        internal_dir / "llvmlite",
        internal_dir / "logoStrat.png",
    ]
    if sys.platform == "win32":
        required_paths.append(internal_dir / "python312.dll")
    missing = [str(p) for p in required_paths if not p.exists()]
    if missing:
        raise FileNotFoundError(
            "Missing expected bundled items in _internal:\n  " + "\n  ".join(missing)
        )
    print(
        f"  [Bundle OK] {internal_dir} contains gradio, gradio_client, "
        "pybroker, numba, llvmlite, logoStrat.png"
    )


def cmd_verify(target_dir: Path | None, static_only: bool) -> int:
    assert_supported_platform()
    out_dir = (target_dir or (DIST_DIR / ONEDIR_NAME)).resolve()
    print(f"Verifying executables in {out_dir}...")
    for exe_name in exe_names():
        exe_path = out_dir / exe_name
        verify_binary_format(exe_path)
        size_mb = exe_path.stat().st_size / (1024 * 1024)
        if size_mb <= 0:
            raise ValueError(f"{exe_path} is empty")
        print(f"  [Binary OK] {exe_path} ({size_mb:.2f} MB)")

    verify_bundle_contents(out_dir)

    if static_only:
        return 0

    suffix = ".exe" if sys.platform == "win32" else ""
    try:
        with tempfile.TemporaryDirectory(prefix="sq_smoke_") as tmp:
            tmp_path = Path(tmp)
            db_path = tmp_path / "smoke.sqlite3"
            _create_smoke_db(db_path)

            env = os.environ.copy()
            env["SQLITE_DB_PATH"] = str(db_path)
            env["API_USAGE"] = "ollama"
            env["OLLAMA_MODEL"] = "llama3"
            env["OLLAMA_BASE_URL"] = "http://127.0.0.1:11434"

            strategies_bin = out_dir / f"stratos-quant-strategies{suffix}"
            ui_bin = out_dir / f"stratos-quant-ui{suffix}"

            _run_checked([str(strategies_bin), "--help"], tmp_path, env)
            print(f"  [Strategies Help OK] {strategies_bin.name}", flush=True)

            _run_checked([str(ui_bin), "--help"], tmp_path, env)
            _run_checked([str(ui_bin), "--check"], tmp_path, env, timeout=120)
            print(f"  [UI Check OK] {ui_bin.name} (--help, --check)", flush=True)

            port = _pick_free_port()
            url = f"http://127.0.0.1:{port}/"
            proc = subprocess.Popen(
                [str(ui_bin), "--host", "127.0.0.1", "--port", str(port)],
                cwd=str(tmp_path),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                deadline = time.monotonic() + 60.0
                ready = False
                last_error = ""
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        stdout, stderr = proc.communicate(timeout=5)
                        raise SystemExit(
                            f"{ui_bin.name} exited prematurely ({proc.returncode}):\n{stdout}\n{stderr}"
                        )
                    try:
                        with urllib.request.urlopen(url, timeout=3) as resp:
                            body = resp.read().decode("utf-8", errors="replace")
                            if resp.status == 200 and "Stratos Quant Control Board" in body:
                                ready = True
                                break
                    except (urllib.error.URLError, TimeoutError, OSError) as exc:
                        last_error = str(exc)
                        time.sleep(0.5)
                if not ready:
                    raise SystemExit(
                        f"{ui_bin.name} did not serve HTTP 200 on {url} within 60s ({last_error})"
                    )
                print(f"  [Live HTTP OK] {ui_bin.name} served HTTP 200 at {url}", flush=True)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 4551:
            print(
                f"  [BLOCKED BY APPLICATION CONTROL] Static and bundle checks passed, "
                f"but runtime execution was blocked by Windows Application Control (WinError 4551): {exc}"
            )
            return 2
        raise

    return 0


def cmd_clean() -> int:
    for path in (BUILD_DIR, DIST_DIR, ROOT / "release"):
        if path.exists():
            shutil.rmtree(path)
            print(f"Removed {path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build and verify Stratos Quant release executables.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="Compile release executables.")
    p_build.add_argument("--clean", action="store_true")

    p_verify = sub.add_parser("verify", help="Verify built or installed executables.")
    p_verify.add_argument("--target-dir", type=Path, default=None)
    p_verify.add_argument("--static-only", action="store_true")

    sub.add_parser("clean", help="Remove build/, dist/, and release/ directories.")

    args = parser.parse_args()
    if args.command == "build":
        return cmd_build(args.clean)
    if args.command == "verify":
        return cmd_verify(args.target_dir, args.static_only)
    if args.command == "clean":
        return cmd_clean()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
