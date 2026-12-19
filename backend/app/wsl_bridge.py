from __future__ import annotations

import asyncio
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from .security import ValidatedTarget
from .wsl import require_distro


def _wsl_path(distro: str, windows_path: Path) -> str:
    require_distro(distro)
    result = subprocess.run(
        ["wsl.exe", "-d", distro, "--exec", "wslpath", "-a", "-u", str(windows_path)],
        capture_output=True,
        timeout=10,
        check=False,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    value = result.stdout.strip()
    if result.returncode != 0 or not value.startswith("/mnt/"):
        raise RuntimeError("تعذر تحويل مسار جسر WSL")
    return value


@asynccontextmanager
async def loopback_bridge(target: ValidatedTarget, distro: str):
    require_distro(distro)
    directory = Path(__file__).resolve().parent
    relay_linux_path = _wsl_path(distro, directory / "wsl_relay.py")
    helper_windows_path = str(directory / "win_stream_bridge.py")
    upstream_host = "127.0.0.1" if target.host == "localhost" else target.host

    process = await asyncio.create_subprocess_exec(
        "wsl.exe", "-d", distro, "--exec", "python3", "-u", relay_linux_path,
        "--helper", helper_windows_path, "--host", upstream_host, "--port", str(target.port),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        line = await asyncio.wait_for(process.stdout.readline(), timeout=12)
        if not line:
            error = (await process.stderr.read()).decode("utf-8", errors="replace")
            raise RuntimeError(f"تعذر بدء جسر WSL: {error[-300:]}")
        bridge_port = int(line.decode("ascii", errors="strict").strip())
        parsed = urlparse(target.url)
        bridge_url = parsed._replace(netloc=f"127.0.0.1:{bridge_port}").geturl()
        yield ValidatedTarget(bridge_url, "127.0.0.1", bridge_port, target.scheme)
    finally:
        if process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=5)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()

