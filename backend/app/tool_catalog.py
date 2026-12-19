from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Callable
from urllib.parse import urlparse

from .security import ValidatedTarget


@dataclass(frozen=True)
class ToolSpec:
    id: str
    name: str
    binary: str
    description: str
    risk: str
    install_command: str
    executable: bool
    builder: Callable[[ValidatedTarget], list[str]] | None

    def public(self) -> dict:
        item = asdict(self)
        item.pop("builder")
        return item


def _curl(target: ValidatedTarget) -> list[str]:
    return ["curl", "-sS", "-k", "-D", "-", "-o", "/dev/null", "--max-time", "15", "--max-redirs", "0", target.url]


def _whatweb(target: ValidatedTarget) -> list[str]:
    return ["whatweb", "--color=never", "--no-errors", "--max-threads", "1", target.url]


def _nmap(target: ValidatedTarget) -> list[str]:
    host = "127.0.0.1" if target.host == "localhost" else target.host
    return ["nmap", "-Pn", "-sV", "--version-light", "--script", "http-headers,http-title", "-p", str(target.port), host]


def _nikto(target: ValidatedTarget) -> list[str]:
    return ["nikto", "-nointeractive", "-maxtime", "120s", "-host", target.url]


def _ffuf(target: ValidatedTarget) -> list[str]:
    base = target.url.rstrip("/")
    return [
        "ffuf", "-u", f"{base}/FUZZ", "-w", "/usr/share/wordlists/dirb/common.txt",
        "-ac", "-t", "5", "-rate", "10", "-timeout", "5", "-maxtime", "120", "-s",
    ]


def _gobuster(target: ValidatedTarget) -> list[str]:
    return [
        "gobuster", "dir", "--url", target.url, "--wordlist", "/usr/share/wordlists/dirb/common.txt",
        "--threads", "5", "--timeout", "5s", "--no-color", "--quiet",
    ]


def _nuclei_safe(target: ValidatedTarget) -> list[str]:
    return [
        "nuclei", "-u", target.url, "-severity", "info,low,medium",
        "-rate-limit", "5", "-retries", "0", "-timeout", "5", "-no-color", "-silent",
    ]


def _wapiti_light(target: ValidatedTarget) -> list[str]:
    return [
        "wapiti", "-u", target.url, "--scope", "url", "--max-depth", "2",
        "--max-links-per-page", "20", "--max-scan-time", "180", "-f", "txt", "--color", "never",
    ]


def _zap_baseline(target: ValidatedTarget) -> list[str]:
    return [
        "zap-baseline.py", "-t", target.url, "-m", "2", "-T", "5", "-I",
    ]


TOOLS: dict[str, ToolSpec] = {
    spec.id: spec
    for spec in [
        ToolSpec("headers", "فحص HTTP", "curl", "قراءة الرؤوس وحالة الاستجابة دون تنزيل المحتوى.", "passive", "sudo apt install curl", True, _curl),
        ToolSpec("fingerprint", "WhatWeb", "whatweb", "اكتشاف تقنيات الواجهة والخادم من الاستجابة.", "passive", "sudo apt install whatweb", True, _whatweb),
        ToolSpec("service", "Nmap Web", "nmap", "تحديد خدمة منفذ الويب وتشغيل نصوص HTTP محددة.", "active", "sudo apt install nmap", True, _nmap),
        ToolSpec("nikto", "Nikto", "nikto", "فحص إعدادات وملفات ويب شائعة بمدة محدودة.", "active", "sudo apt install nikto", True, _nikto),
        ToolSpec("ffuf", "FFUF", "ffuf", "اكتشاف مسارات شائعة بسرعة وطلبات محدودة.", "active", "sudo apt install ffuf", True, _ffuf),
        ToolSpec("gobuster", "Gobuster", "gobuster", "اكتشاف مجلدات باستخدام قائمة Kali القياسية.", "active", "sudo apt install gobuster", True, _gobuster),
        ToolSpec("nuclei", "Nuclei", "nuclei", "فحص قوالب info/low/medium بمعدل محدود.", "active", "go install github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest", True, _nuclei_safe),
        ToolSpec("wapiti", "Wapiti", "wapiti", "فاحص تطبيقات ويب محدود العمق والوقت.", "active", "sudo apt install wapiti", True, _wapiti_light),
        ToolSpec("zap-baseline", "ZAP Baseline", "zap-baseline.py", "فحص OWASP ZAP baseline بزمن محدود.", "active", "sudo apt install zaproxy", True, _zap_baseline),
        ToolSpec("sqlmap", "SQLMap", "sqlmap", "يحتاج طلبًا أو معاملًا محددًا قبل السماح بالتشغيل.", "restricted", "sudo apt install sqlmap", False, None),
    ]
}
