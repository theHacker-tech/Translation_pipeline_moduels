"""Tier 1: Clean .rpy rebuilder with strict non-disableable line-count, speaker-casing,
code-immutability, syntax-safe quote/backslash escaping, and code-free repair context.
[Stage 1 + Stage 3 Patch: F-07, F002, B-RUN4-02, F-10, D-RUN2-05]"""
from .guards_structural import strip_accidental_prefix_and_quotes

class RebuildIntegrityError(RuntimeError):
    """Raised when pre-write structural invariants (I1/I2/I3) fail. Never disabled by python -O."""
    pass

def escape_renpy_string(text: str, quote_char: str = '"') -> str:
    """Unconditionally serialize a Ren'Py string literal safely for the chosen quote_char:
    - Converts raw newlines to escaped \n.
    - Escapes any unescaped quote_char (" or ').
    - Escapes an odd trailing backslash so it cannot escape the closing delimiter."""
    s = text.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", " ")
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\":
            j = i
            while j < n and s[j] == "\\":
                j += 1
            run_len = j - i
            if j == n:
                out.append("\\" * (run_len + (1 if run_len % 2 == 1 else 0)))
            elif s[j] == quote_char:
                out.append("\\" * (run_len + (1 if run_len % 2 == 0 else 0)))
                out.append(quote_char)
                j += 1
            else:
                out.append("\\" * run_len)
            i = j
            continue
        if ch == quote_char:
            out.append("\\" + quote_char)
        else:
            out.append(ch)
        i += 1
    return "".join(out)

def build_live_context_lines(src_lines: list[str], items: list[dict]) -> list[str]:
    """Build repair-context lines containing ONLY translated dialogue/narrator/menu text.
    Non-dialogue code lines (`python:`, `$ var=`, raw `# comments`) are redacted to `# [code line N]`
    so game logic and comment-based prompt injections are never sent to external APIs (D-RUN2-05)."""
    by_line: dict[int, dict] = {it["line"]: it for it in items}
    live: list[str] = []
    for idx, raw in enumerate(src_lines):
        it = by_line.get(idx)
        if it is not None:
            qchar = it.get("quote_char", '"')
            safe_en = escape_renpy_string(str(it["en"]), qchar)
            if it["kind"] == "dialogue":
                live.append(f'{it["indent"]}{it["speaker_raw"]} {qchar}{safe_en}{qchar}')
            elif it["kind"] in ("narrator", "menu_choice"):
                live.append(f'{it["indent"]}{qchar}{safe_en}{qchar}')
            else:
                live.append(f"# [code line {idx + 1}]")
        else:
            if not raw.strip():
                live.append("")
            else:
                live.append(f"# [code line {idx + 1}]")
    return live

def rebuild_clean(text: str, items: list[dict], mapping_by_slot: dict[str, str]) -> tuple[str, list[dict]]:
    orig_lines = text.split("\n")
    lines = list(orig_lines)
    by_line: dict[int, dict] = {}
    for it in items:
        ln = it["line"]
        if not (0 <= ln < len(orig_lines)):
            raise RebuildIntegrityError(f"Out-of-bounds item line index {ln} (total lines={len(orig_lines)})")
        if ln in by_line:
            raise RebuildIntegrityError(f"Duplicate item line index {ln + 1}")
        orig_raw = orig_lines[ln].lstrip("\ufeff") if ln == 0 else orig_lines[ln]
        orig_stripped = orig_raw.lstrip()
        qchar = it.get("quote_char", '"')
        if it["kind"] == "dialogue":
            spk_raw = it.get("speaker_raw") or ""
            if not spk_raw or not orig_stripped.startswith(spk_raw):
                raise RebuildIntegrityError(
                    f"Pre-condition failed at line {ln+1}: expected speaker '{spk_raw}', got: {orig_stripped[:60]}"
                )
        elif it["kind"] in ("narrator", "menu_choice"):
            if not orig_stripped.startswith(qchar):
                raise RebuildIntegrityError(
                    f"Pre-condition failed at line {ln+1}: expected {it['kind']} starting with {qchar}, got: {orig_stripped[:60]}"
                )
        by_line[ln] = it

    failed: list[dict] = []

    for i, raw in enumerate(orig_lines):
        if i not in by_line:
            continue
        it = by_line[i]
        tr = mapping_by_slot.get(it["slot_key"])
        if tr is None or not str(tr).strip():
            failed.append(it)
            lines[i] = raw
            continue
        qchar = it.get("quote_char", '"')
        tr_clean = strip_accidental_prefix_and_quotes(str(tr), it.get("speaker_raw") or it.get("speaker"))
        if not tr_clean.strip():
            failed.append(it)
            lines[i] = raw
            continue
        tr_safe = escape_renpy_string(tr_clean, qchar)
        suffix = it.get("suffix", "")
        bom_prefix = "\ufeff" if (i == 0 and raw.startswith("\ufeff")) else ""
        if it["kind"] == "dialogue":
            rebuilt_line = f'{bom_prefix}{it["indent"]}{it["speaker_raw"]} {qchar}{tr_safe}{qchar}{suffix}'
        elif it["kind"] in ("narrator", "menu_choice"):
            rebuilt_line = f'{bom_prefix}{it["indent"]}{qchar}{tr_safe}{qchar}{suffix}'
        else:
            rebuilt_line = raw
        lines[i] = rebuilt_line

    if len(lines) != len(orig_lines):
        raise RebuildIntegrityError(f"Line count drift detected: {len(lines)} != {len(orig_lines)}")
    for i, it in by_line.items():
        qchar = it.get("quote_char", '"')
        bom_prefix = "\ufeff" if (i == 0 and orig_lines[i].startswith("\ufeff")) else ""
        if it["kind"] == "dialogue":
            expected_prefix = f'{bom_prefix}{it["indent"]}{it["speaker_raw"]} {qchar}'
            if not lines[i].startswith(expected_prefix):
                raise RebuildIntegrityError(f"Speaker corruption at line {i+1}: {lines[i]}")
    for i in range(len(orig_lines)):
        if i not in by_line and lines[i] != orig_lines[i]:
            raise RebuildIntegrityError(f"Non-dialogue code line mutated at line {i+1}")

    return "\n".join(lines), failed
