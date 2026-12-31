import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple


@dataclass
class GlossaryEntry:
    source: str
    target: str
    translate: bool
    case_sensitive: bool
    pattern: re.Pattern


class Glossary:
    def __init__(self, csv_path: str = ""):
        self.csv_path = csv_path
        self.entries: List[GlossaryEntry] = []
        self.load(csv_path)

    def load(self, csv_path: str) -> int:
        self.csv_path = csv_path or ""
        self.entries = []
        if not self.csv_path:
            return 0
        p = Path(self.csv_path)
        if not p.exists():
            return 0

        loaded: List[GlossaryEntry] = []
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            rows = list(reader)

        # Find header row containing 原文
        start_idx = 0
        for i, row in enumerate(rows):
            if len(row) >= 6 and "原文" in row[2]:
                start_idx = i + 1
                break

        for row in rows[start_idx:]:
            if len(row) < 6:
                continue
            src_lang, dst_lang, source, target, trans_flag, case_flag = [
                c.strip() for c in row[:6]
            ]
            if not source:
                continue
            # Focus on EN -> ZH entries
            if src_lang and src_lang not in ("英文", "en", "EN", "English"):
                continue
            translate = trans_flag not in ("否", "no", "false", "False", "0")
            case_sensitive = case_flag in ("是", "yes", "true", "True", "1")
            flags = 0 if case_sensitive else re.IGNORECASE
            # Word-boundary protection for ASCII words/numbers so e.g. MAC won't hit MACHINE
            escaped = re.escape(source)
            left = r"(?<![A-Za-z0-9_])" if re.match(r"^[A-Za-z0-9_]", source) else ""
            right = r"(?![A-Za-z0-9_])" if re.search(r"[A-Za-z0-9_]$", source) else ""
            pat = re.compile(f"{left}{escaped}{right}", flags)
            loaded.append(
                GlossaryEntry(
                    source=source,
                    target=target,
                    translate=translate,
                    case_sensitive=case_sensitive,
                    pattern=pat,
                )
            )

        # Match longer terms first (e.g. "CAN Bus" before "CAN")
        loaded.sort(key=lambda e: len(e.source), reverse=True)
        self.entries = loaded
        return len(self.entries)

    def match(self, text: str) -> List[GlossaryEntry]:
        """Return non-overlapping glossary entries matched in text, longest first."""
        if not text or not self.entries:
            return []
        occupied: List[Tuple[int, int]] = []
        hits: List[GlossaryEntry] = []
        seen = set()

        for entry in self.entries:
            for m in entry.pattern.finditer(text):
                s, e = m.span()
                if any(not (e <= os or s >= oe) for os, oe in occupied):
                    continue
                occupied.append((s, e))
                key = entry.source
                if key not in seen:
                    seen.add(key)
                    hits.append(entry)
                break
        return hits

    def build_prompt_rules(self, hits: List[GlossaryEntry]) -> str:
        if not hits:
            return ""
        keep_list = [e.source for e in hits if not e.translate]
        trans_list = [f"{e.source} -> {e.target}" for e in hits if e.translate and e.target]
        lines = []
        if keep_list:
            lines.append("必须原样保留不翻译的术语：" + "、".join(keep_list))
        if trans_list:
            lines.append("必须按指定译文翻译的术语：" + "；".join(trans_list))
        return "\n".join(lines)

    def protect_for_free_mt(self, text: str, hits: List[GlossaryEntry]) -> Tuple[str, Dict[str, str]]:
        """Replace keep-original terms with safe tokens before calling free MT."""
        if not hits:
            return text, {}
        mapping: Dict[str, str] = {}
        protected = text
        idx = 0
        # Sort longest first
        ordered = sorted(hits, key=lambda e: len(e.source), reverse=True)
        for entry in ordered:
            if not entry.translate:
                def _repl(match, src=entry.source):
                    nonlocal idx
                    token = f"__GLOSS{idx}__"
                    idx += 1
                    mapping[token] = match.group(0)
                    return token
                protected = entry.pattern.sub(_repl, protected)
        return protected, mapping

    @staticmethod
    def restore_from_free_mt(text: str, mapping: Dict[str, str]) -> str:
        out = text
        for token, orig in mapping.items():
            # Free translators sometimes add spaces or alter case inside tokens
            pat = re.compile(re.escape(token).replace(r"__", r"\s*__\s*"), re.IGNORECASE)
            out = pat.sub(orig, out)
        return out
