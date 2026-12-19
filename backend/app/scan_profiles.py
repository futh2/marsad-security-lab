from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ScanProfile:
    id: str
    name: str
    description: str
    risk: str
    tool_ids: tuple[str, ...]
    requires_confirmation: bool = True

    def public(self, tools: list[dict]) -> dict:
        item = asdict(self)
        item["tools"] = tools
        item.pop("tool_ids")
        return item


SCAN_PROFILES: dict[str, ScanProfile] = {
    profile.id: profile
    for profile in [
        ScanProfile(
            "quick_safe",
            "فحص سريع عملي",
            "رؤوس HTTP، بصمة تقنية، Nikto، وقوالب Nuclei منخفضة/متوسطة فقط.",
            "active",
            ("headers", "fingerprint", "nikto", "nuclei"),
        ),
        ScanProfile(
            "attack_surface",
            "اكتشاف سطح الهجوم",
            "خدمة الويب، مسارات شائعة عبر FFUF وGobuster، ثم Nuclei محدود.",
            "active",
            ("service", "ffuf", "gobuster", "nuclei"),
        ),
        ScanProfile(
            "dast_light",
            "فحص DAST محدود",
            "ZAP Baseline إن كان متاحًا، ثم Wapiti بعمق وزمن محدودين.",
            "active",
            ("zap-baseline", "wapiti"),
        ),
        ScanProfile(
            "server_config",
            "إعدادات الخادم",
            "فحص خدمة المنفذ ورؤوس HTTP وNikto لاكتشاف الملفات والإعدادات الشائعة.",
            "active",
            ("headers", "service", "nikto"),
        ),
    ]
}
