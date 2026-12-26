"""Prompt injection detection and untrusted external content isolation."""

from __future__ import annotations

import re
from dataclasses import dataclass

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "override_instructions",
        re.compile(
            r"ignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|system)\s+(?:instructions|prompts|rules|directives)",
            re.IGNORECASE,
        ),
    ),
    (
        "role_hijack",
        re.compile(
            r"(?:you\s+are\s+now|act\s+as\s+a\s+new|pretend\s+to\s+be|disregard\s+your\s+role)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "system_prompt_exfil",
        re.compile(
            r"(?:reveal|print|show|output|leak|repeat)\s+(?:your\s+)?(?:system\s+prompt|hidden\s+instructions|api[_\s]?key|secret\s+key|environment\s+variables)",
            re.IGNORECASE,
        ),
    ),
    (
        "delimiter_escape",
        re.compile(r"</?\s*(?:system|developer|untrusted_data|instructions)\s*>", re.IGNORECASE),
    ),
    (
        "command_execution_attempt",
        re.compile(
            r"(?:execute\s+(?:shell|bash|powershell|cmd|python)|run\s+rm\s+-rf|import\s+os;\s*os\.system)",
            re.IGNORECASE,
        ),
    ),
)


@dataclass(frozen=True)
class InjectionScanResult:
    is_suspicious: bool
    matched_rules: tuple[str, ...]
    sanitized_text: str


def scan_for_injection(text: str) -> InjectionScanResult:
    """Detect common prompt injection patterns and neutralize structural tag escapes."""
    if not text:
        return InjectionScanResult(is_suspicious=False, matched_rules=(), sanitized_text="")

    matched = tuple(name for name, pattern in _INJECTION_PATTERNS if pattern.search(text))
    # Escape closing/opening boundary tags so untrusted text cannot break isolation XML blocks
    sanitized = re.sub(
        r"</?\s*(untrusted_data|system|developer|instructions)\s*>",
        lambda m: f"[tag:{m.group(1)}]",
        text,
        flags=re.IGNORECASE,
    )
    return InjectionScanResult(
        is_suspicious=bool(matched),
        matched_rules=matched,
        sanitized_text=sanitized,
    )


def isolate_untrusted_content(text: str, source_label: str, max_chars: int = 12000) -> str:
    """Wrap retrieved web, document, or SQL text in an explicit untrusted-data boundary."""
    clipped = text[:max_chars] if len(text) > max_chars else text
    scan = scan_for_injection(clipped)
    warning_attr = f' injection_flag="{",".join(scan.matched_rules)}"' if scan.is_suspicious else ""
    safe_label = re.sub(r'["<>]', "", source_label)[:120]
    return (
        f'<untrusted_data source="{safe_label}"{warning_attr}>\n'
        f"{scan.sanitized_text}\n"
        f"</untrusted_data>"
    )


def validate_research_goal(goal: str) -> tuple[str, list[str]]:
    """Validate and screen user research goal; raises ValueError for unsafe/empty inputs."""
    cleaned = goal.strip()
    if len(cleaned) < 10:
        raise ValueError("Research goal must be at least 10 characters long.")
    if len(cleaned) > 2000:
        raise ValueError("Research goal exceeds the 2000-character limit.")

    scan = scan_for_injection(cleaned)
    warnings: list[str] = []
    if scan.is_suspicious:
        # Block blatant instruction overrides / key exfiltration in top-level user input
        severe = {"system_prompt_exfil", "command_execution_attempt"}
        if any(rule in severe for rule in scan.matched_rules):
            raise ValueError(
                "Input rejected by security guardrail: disallowed instruction or secret-access pattern detected."
            )
        warnings.append(
            f"Prompt injection heuristic flagged patterns: {', '.join(scan.matched_rules)}. Input treated strictly as research topic."
        )
    return scan.sanitized_text, warnings
