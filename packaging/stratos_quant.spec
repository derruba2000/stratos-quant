# -*- mode: python ; coding: utf-8 -*-
from __future__ import annotations

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_all,
    collect_data_files,
    copy_metadata,
)


ROOT = Path(SPECPATH).resolve().parent
SRC_DIR = ROOT / "src"
ENTRYPOINTS_DIR = ROOT / "packaging" / "entrypoints"
RUNTIME_HOOKS = [str(ROOT / "packaging" / "pyi_rth_utf8.py")]
ICON_PATH = ROOT / "build" / "logoStrat.ico"
LOGO_PATH = ROOT / "logoStrat.png"

BUILD_MODE = os.environ.get("BUILD_MODE", "onedir").strip().lower()
if BUILD_MODE not in {"onedir", "onefile"}:
    raise SystemExit(f"Unsupported BUILD_MODE={BUILD_MODE!r}; expected 'onedir' or 'onefile'.")


def safe_copy_metadata(names: list[str]) -> list[tuple[str, str]]:
    collected: list[tuple[str, str]] = []
    for name in names:
        try:
            collected.extend(copy_metadata(name))
        except Exception:
            pass
    return collected


def safe_collect_all(pkg: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]], list[str]]:
    try:
        return collect_all(pkg)
    except Exception:
        return [], [], []


pybroker_datas, pybroker_binaries, pybroker_hidden = safe_collect_all("pybroker")
numba_datas, numba_binaries, numba_hidden = safe_collect_all("numba")
llvmlite_datas, llvmlite_binaries, llvmlite_hidden = safe_collect_all("llvmlite")
curl_datas, curl_binaries, curl_hidden = safe_collect_all("curl_cffi")

common_datas: list[tuple[str, str]] = []
for pkg in ("certifi", "tzdata", "pytz", "yfinance"):
    try:
        common_datas.extend(collect_data_files(pkg))
    except Exception:
        pass

gradio_datas: list[tuple[str, str]] = []
for pkg in ("gradio", "gradio_client", "safehttpx", "groovy"):
    try:
        gradio_datas.extend(collect_data_files(pkg))
    except Exception:
        pass

shared_metadata = safe_copy_metadata(
    [
        "gradio",
        "gradio_client",
        "safehttpx",
        "groovy",
        "fastapi",
        "starlette",
        "uvicorn",
        "pydantic",
        "pydantic_core",
        "huggingface_hub",
        "openai",
        "httpx",
        "SQLAlchemy",
        "pandas",
        "numpy",
        "requests",
        "lib-pybroker",
        "numba",
        "llvmlite",
        "yfinance",
        "yahooquery",
    ]
)

base_hidden = [
    "sqlite3",
    "sqlalchemy.dialects.sqlite",
    "sqlalchemy.dialects.sqlite.pysqlite",
    "sqlalchemy.sql.default_comparator",
    "dotenv",
    "openai",
    "httpx",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    "anyio._backends._asyncio",
    "multipart",
    "python_multipart",
]

all_hidden = sorted(
    set(
        base_hidden
        + pybroker_hidden
        + numba_hidden
        + llvmlite_hidden
        + curl_hidden
    )
)

logo_datas = [(str(LOGO_PATH), ".")] if LOGO_PATH.is_file() else []

shared_datas = (
    logo_datas
    + gradio_datas
    + common_datas
    + pybroker_datas
    + numba_datas
    + llvmlite_datas
    + curl_datas
    + shared_metadata
)
shared_binaries = (
    pybroker_binaries
    + numba_binaries
    + llvmlite_binaries
    + curl_binaries
)

app_icon = str(ICON_PATH) if sys.platform == "win32" and ICON_PATH.is_file() else None

targets = [
    {
        "name": "stratos-quant-ui",
        "script": str(ENTRYPOINTS_DIR / "stratos_quant_ui_main.py"),
        "datas": shared_datas,
        "binaries": shared_binaries,
        "hiddenimports": all_hidden,
        "module_collection_mode": {"gradio": "py", "gradio_client": "py"},
        "icon": app_icon,
    },
    {
        "name": "stratos-quant-strategies",
        "script": str(ENTRYPOINTS_DIR / "stratos_quant_strategies_main.py"),
        "datas": shared_datas,
        "binaries": shared_binaries,
        "hiddenimports": all_hidden,
        "module_collection_mode": {"gradio": "py", "gradio_client": "py"},
        "icon": None,
    },
]

analyses = []
exes = []

for target in targets:
    a = Analysis(
        [target["script"]],
        pathex=[str(SRC_DIR)],
        binaries=target["binaries"],
        datas=target["datas"],
        hiddenimports=target["hiddenimports"],
        hookspath=[],
        hooksconfig={},
        runtime_hooks=RUNTIME_HOOKS,
        excludes=[],
        noarchive=False,
        optimize=0,
        module_collection_mode=target["module_collection_mode"],
    )
    pyz = PYZ(a.pure)
    if BUILD_MODE == "onedir":
        exe = EXE(
            pyz,
            a.scripts,
            [],
            exclude_binaries=True,
            name=target["name"],
            debug=False,
            bootloader_ignore_signals=False,
            strip=False,
            upx=False,
            console=True,
            icon=target["icon"],
        )
    else:
        exe = EXE(
            pyz,
            a.scripts,
            a.binaries,
            a.datas,
            [],
            name=target["name"],
            debug=False,
            bootloader_ignore_signals=False,
            strip=False,
            upx=False,
            runtime_tmpdir=None,
            console=True,
            icon=target["icon"],
        )
    analyses.append(a)
    exes.append(exe)

if BUILD_MODE == "onedir":
    collect_args: list[object] = []
    for exe, a in zip(exes, analyses):
        collect_args.extend([exe, a.binaries, a.datas])
    coll = COLLECT(
        *collect_args,
        strip=False,
        upx=False,
        name="stratos-quant",
    )
