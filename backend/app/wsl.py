from __future__ import annotations

import asyncio
import re
import subprocess
from dataclasses import dataclass


ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
DISTRO_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
MAX_OUTPUT = 300_000


def _decode(data: bytes) -> str:
    if b"\x00" in data:
        return data.decode("utf-16le", errors="replace")
    return data.decode("utf-8", errors="replace")


def list_distros() -> list[str]:
    try:
        result = subprocess.run(["wsl.exe", "--list", "--quiet"], capture_output=True, timeout=8, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    return [line.strip().lstrip("*").strip() for line in _decode(result.stdout).splitlines() if line.strip()]


def require_distro(name: str) -> str:
    if not DISTRO_RE.fullmatch(name) or name not in list_distros():
        raise ValueError("توزيعة WSL غير متاحة")
    return name


def tool_available(distro: str, binary: str) -> bool:
    require_distro(distro)
    result = subprocess.run(
        ["wsl.exe", "-d", distro, "--exec", "sh", "-lc", f"command -v -- {binary}"],
        capture_output=True,
        timeout=10,
        check=False,
    )
    return result.returncode == 0


@dataclass
class RunResult:
    return_code: int
    output: str
    stopped: bool = False


async def run_tool(distro: str, args: list[str], timeout_seconds: int = 180) -> RunResult:
    require_distro(distro)
    process = await asyncio.create_subprocess_exec(
        "wsl.exe", "-d", distro, "--exec", *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    try:
        raw, _ = await asyncio.wait_for(process.communicate(), timeout=timeout_seconds)
    except asyncio.CancelledError:
        process.terminate()
        await process.communicate()
        raise
    except asyncio.TimeoutError:
        process.terminate()
        raw, _ = await process.communicate()
        clean = ANSI_RE.sub("", _decode(raw))
        return RunResult(124, (clean + "\n[أوقفت المهمة بعد تجاوز الحد الزمني]")[-MAX_OUTPUT:], True)
    clean = ANSI_RE.sub("", _decode(raw))
    return RunResult(process.returncode or 0, clean[-MAX_OUTPUT:])
