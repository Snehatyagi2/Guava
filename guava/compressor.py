"""Deterministic prompt minifier, terminal log trimmer, cache-aligned prompt builder, and toggle controller."""

from __future__ import annotations

from dataclasses import dataclass
import re

_FILLER_PATTERNS = [
    re.compile(r"\b(?:could you please|can you please|would you please|please)\b", re.I),
    re.compile(r"\b(?:hi|hello|hey)\s+(?:there|ai|assistant|antigravity)[,!.\s]*", re.I),
    re.compile(r"\b(?:thank you so much|thanks in advance|thank you|thanks)[!.\s]*", re.I),
    re.compile(r"\b(?:i would like you to|i want you to)\b", re.I),
]
_ANSI_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
_CODE_FENCE_RE = re.compile(r"(```[\s\S]*?```)", re.M)
_ERROR_LINE_RE = re.compile(
    r"(?:error|exception|traceback|failed|assertionerror|exit code|fatal|panic)", re.I
)


_OUTPUT_DIRECTIVES: dict[str, str] = {
    "lite": "[Guava-Lite] No filler, hedging, or intros. Keep normal sentences. Keep code/paths/diffs verbatim.",
    "full": "[Guava-Full] Drop articles (a/an/the), fillers, transitions. Terse fragments/bullets only. Keep code/paths/diffs verbatim.",
    "ultra": "[Guava-Ultra] 1-2 sentences max. Zero apologies ('sorry'), intros, or long explanations. Deliver code/results only until asked.",
    "super_ultra": "[Guava-SuperUltra] STRICT 1-2 sentences max. Zero apologies/fluff/explanations. Code/diffs/results ONLY.",
    "mega": "[Guava-Mega] Ultra-dense classical/symbolic compression. Minimal tokens. Keep code/paths/diffs verbatim.",
}


@dataclass(frozen=True)
class PromptPayload:
    """Cache-aligned prompt structure: static prefix first, dynamic context last."""

    static_prefix: str
    dynamic_suffix: str

    def render(self) -> str:
        if not self.dynamic_suffix:
            return self.static_prefix
        return f"{self.static_prefix}\n\n{self.dynamic_suffix}"


class ContextCompressor:
    """Caveman-style 'Say less' toggle ('/guava', '/ultraguava', '/megaguava', 'stop guava') + 'Read less' log trimmer."""

    def __init__(self, trigger_word: str = "guava", active: bool = False, intensity: str = "full") -> None:
        self.trigger_word = trigger_word.lower()
        self.active = active
        self.intensity = intensity if intensity in _OUTPUT_DIRECTIVES else "full"

    def output_directive(self) -> str:
        """Return the active Caveman-style output-compression directive."""
        return _OUTPUT_DIRECTIVES[self.intensity] if self.active else ""

    def handle_toggle(self, message: str) -> tuple[bool, str]:
        """Detect Caveman-style triggers (/guava, /ultraguava, /megaguava, guava [level]) and exits (stop guava, guava end, end)."""
        stripped = message.strip()
        lower = stripped.lower()

        exit_phrases = (f"stop {self.trigger_word}", f"{self.trigger_word} end", "end", "/normal")
        for phrase in exit_phrases:
            if lower == phrase or lower.startswith(f"{phrase} "):
                self.active = False
                cleaned = re.sub(rf"^{re.escape(phrase)}\b[:,.\s]*", "", stripped, flags=re.I)
                return self.active, cleaned

        slash_levels = {
            f"/superultra{self.trigger_word}": "super_ultra",
            f"/mega{self.trigger_word}": "mega",
            f"/ultra{self.trigger_word}": "ultra",
            f"/{self.trigger_word}": "full",
        }
        for cmd, level in slash_levels.items():
            if lower == cmd or lower.startswith(f"{cmd} "):
                self.active = True
                self.intensity = level
                cleaned = stripped[len(cmd):].lstrip(" :,.-\t")
                return self.active, cleaned

        if lower == self.trigger_word or lower.startswith(f"{self.trigger_word} "):
            self.active = True
            cleaned = re.sub(rf"^{re.escape(self.trigger_word)}\b[:,.\s]*", "", stripped, flags=re.I)
            level_match = re.match(r"^(lite|full|super_ultra|ultra|mega)\b[:,.\s]*", cleaned, flags=re.I)
            if level_match:
                self.intensity = level_match.group(1).lower()
                cleaned = cleaned[level_match.end():]
            return self.active, cleaned

        return self.active, stripped

    def minify_prompt(self, text: str) -> str:
        """Strip conversational filler and redundant whitespace while preserving fenced code blocks."""
        if not text:
            return ""
        parts = _CODE_FENCE_RE.split(text)
        compressed_parts: list[str] = []
        for idx, part in enumerate(parts):
            if idx % 2 == 1:  # Inside ```...``` code fence: preserve verbatim
                compressed_parts.append(part)
            else:
                cleaned = part
                for pat in _FILLER_PATTERNS:
                    cleaned = pat.sub("", cleaned)
                cleaned = re.sub(r"[ \t]+", " ", cleaned)
                cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
                compressed_parts.append(cleaned.strip())
        return "\n".join(p for p in compressed_parts if p)

    @staticmethod
    def trim_logs(raw_log: str, max_tail: int = 12) -> str:
        """Strip ANSI codes, collapse consecutive duplicate lines, and keep key error frames."""
        cleaned = _ANSI_RE.sub("", raw_log)
        lines = [ln.rstrip() for ln in cleaned.splitlines() if ln.strip()]
        if not lines:
            return ""

        deduped: list[str] = []
        prev = None
        repeat_count = 0
        for ln in lines:
            if ln == prev:
                repeat_count += 1
            else:
                if repeat_count > 0:
                    deduped.append(f"... (repeated {repeat_count} more times)")
                    repeat_count = 0
                deduped.append(ln)
                prev = ln
        if repeat_count > 0:
            deduped.append(f"... (repeated {repeat_count} more times)")

        if len(deduped) <= max_tail + 6:
            return "\n".join(deduped)

        error_lines = [ln for ln in deduped[:-max_tail] if _ERROR_LINE_RE.search(ln)]
        kept_errors = error_lines[:8]
        omitted = len(deduped) - max_tail - len(kept_errors)

        result: list[str] = []
        if kept_errors:
            result.extend(kept_errors)
        if omitted > 0:
            result.append(f"... ({omitted} intermediate log lines omitted) ...")
        result.extend(deduped[-max_tail:])
        return "\n".join(result)

    @staticmethod
    def build_cache_aligned_prompt(
        static_system_prompt: str,
        tool_summaries: str,
        dynamic_memory: str,
        code_slices: str,
        user_query: str,
    ) -> PromptPayload:
        """Place immutable instructions/tools first (prefix-cacheable) and dynamic state last."""
        static_prefix = static_system_prompt.strip()
        if tool_summaries.strip():
            static_prefix = f"{static_prefix}\n\n[TOOLS]\n{tool_summaries.strip()}"

        dynamic_parts = [p.strip() for p in (dynamic_memory, code_slices, f"[USER]\n{user_query.strip()}") if p.strip()]
        return PromptPayload(static_prefix=static_prefix, dynamic_suffix="\n\n".join(dynamic_parts))
