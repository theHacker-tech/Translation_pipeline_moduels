"""Tier 1: Unifies non-dialogue Ren'Py code strings inside `if renpy.loadable("patch.rpy"): ... else:`
blocks for ALL `*_name`, `*_quest*`, `*_title`, and `*_rel*` variables so patch.rpy never leaks
contradictory family labels ($ Mom_name -> "Linda", $ Dad_name -> "Bob", $ Liza_name -> "Liza",
$ sis_name -> "Caroline", $ bro_name -> "[player_name]", etc.).
[v2.1.4 Forge v1.3: full character & relationship-map unification while shielding Sara/Caroline
biological-parent quest lines from else: landlady leaks]"""
import re

PATCH_IF_RE  = re.compile(r'^\ufeff?(\s*)if\s+(not\s+)?renpy\.loadable\(\s*["\']patch\.rpy["\']\s*\)\s*:(?:\s*#.*)?$')
ELSE_LINE_RE = re.compile(r'^(\s*)else\s*:(?:\s*#.*)?$')

PRIOR_MARKER_LINE_RE = re.compile(
    r'^\ufeff?\s*#\s*(?:RELATIONSHIP UNFIXED|UNTRANSLATED|ENGLISH_OVERLOAD)(?:\s*\[[^\]]*\])?\s*:.*$'
)

# Matches `$ *_name`, `$ *_quest*`, `$ *_title`, `$ *_rel*` assignments (double or single quoted)
_UNIFIABLE_VAR_RE = re.compile(
    r"""^(\s*\$\s*([A-Za-z_]\w*(?:quest\w*|_name|_title|_rel(?:ation)?\w*|_label\w*|_speaker\w*|_nick\w*)|mom|dad|linda|bob|liza|lisa|yazmin|jazmin|yasmin|sara|caroline|sis|sister|bro|brother|aunt|auntie|aunty|nephew|son)\s*=\s*)(["'])((?:(?!\3)[^\\]|\\.)*)\3(\s*(?:#.*)?)$""",
    re.IGNORECASE,
)

# v2.1.11: Fallback canonical defaults for unpaired/standalone character-label assignments
_CANON_VAR_FALLBACK = {
    "mom_name": "Linda",
    "mom": "Linda",
    "dad_name": "Bob",
    "dad": "Bob",
    "liza_name": "Liza",
    "lisa_name": "Liza",
    "aunt_name": "Liza",
    "auntie_name": "Liza",
    "aunty_name": "Liza",
    "aunt": "Liza",
    "auntie": "Liza",
    "aunty": "Liza",
    "sis_name": "Caroline",
    "sister_name": "Caroline",
    "bro_name": "[player_name]",
    "brother_name": "[player_name]",
}
_FAMILY_LEAK_VAL_RE = re.compile(
    r"^(?:mom|mum|mummy|mother|maa|dad|daddy|father|papa|aunt(?:\s+liza|\s+lisa)?|auntie(?:\s+liza|\s+lisa)?|aunty(?:\s+liza|\s+lisa)?|sis(?:ter)?|bro(?:ther)?|nephew|son)$",
    re.IGNORECASE,
)

# Sara/Caroline quest variables are ONLY protected if the else: value injects landlady-to-daughter poison
# (e.g. "landlady", "tenant", "rent", "parents"); ALL *_name variables ($ Mom_name, $ Dad_name, $ Liza_name,
# $ sis_name, $ bro_name, etc.) are unconditionally unified to match Story Bible v1.3!
_DAUGHTER_QUEST_VAR_RE = re.compile(
    r"^(?:sr\d*|sara|car|caroline|c_r\d+)_?.*quest",
    re.IGNORECASE,
)
_LANDLADY_POISON_RE = re.compile(
    r"\b(?:landlady|tenant|boarder|rent|tuition|scholarship|call\s+your\s+parents|your\s+parents)\b",
    re.IGNORECASE,
)

def strip_prior_audit_markers(text: str) -> str:
    return "\n".join(ln for ln in text.split("\n") if not PRIOR_MARKER_LINE_RE.match(ln))

def _direct_child_indent(lines: list[str], idxs: list[int], base_indent: int) -> int | None:
    """Return the indentation level of direct child statements in a branch block."""
    for idx in idxs:
        raw = lines[idx]
        st = raw.lstrip()
        if st and not st.startswith("#"):
            ind = len(raw) - len(st)
            if ind > base_indent:
                return ind
    return None

def unify_patch_code_vars(text: str) -> tuple[str, int]:
    """Mirror clean non-family `else:` values into `patch.rpy` branches for paired top-level
    `$ *_name`, `$ *_quest*`, `$ *_title`, and `$ *_rel*` string assignments.
    - Unifies $ Mom_name -> "Linda", $ Dad_name -> "Bob", $ Liza_name -> "Liza",
      $ sis_name -> "Caroline", $ bro_name -> "[player_name]", and all contradictory character labels.
    - Preserves case-sensitive variable keys and top-level direct children only.
    - Shields Sara/Caroline quest vars ONLY if the else: string contains landlady-to-daughter poison."""
    lines = text.split("\n")
    n = len(lines)
    changed = 0
    i = 0
    while i < n:
        pm = PATCH_IF_RE.match(lines[i])
        if not pm:
            i += 1
            continue
        base_indent = len(pm.group(1))
        inverted = bool(pm.group(2))
        if_lines, else_lines = [], []
        j = i + 1
        section = "if"  # "if" | "elif" | "else"
        while j < n:
            raw = lines[j]
            st = raw.lstrip()
            if st and not st.startswith("#"):
                ind = len(raw) - len(st)
                em = ELSE_LINE_RE.match(raw)
                if em and len(em.group(1)) == base_indent and section != "else":
                    section = "else"
                    j += 1
                    continue
                elif_m = re.match(r"^(\s*)elif\b", raw)
                if elif_m and len(elif_m.group(1)) == base_indent and section != "else":
                    section = "elif"
                    j += 1
                    continue
                if ind <= base_indent:
                    break
            if section == "else":
                else_lines.append(j)
            elif section == "if":
                if_lines.append(j)
            j += 1

        patch_idxs = else_lines if inverted else if_lines
        clean_idxs = if_lines if inverted else else_lines

        clean_top_ind = _direct_child_indent(lines, clean_idxs, base_indent)
        patch_top_ind = _direct_child_indent(lines, patch_idxs, base_indent)

        clean_by_var: dict[str, tuple[str, str]] = {}
        if clean_top_ind is not None:
            for ci in clean_idxs:
                raw_c = lines[ci]
                if len(raw_c) - len(raw_c.lstrip()) != clean_top_ind:
                    continue
                m = _UNIFIABLE_VAR_RE.match(raw_c)
                if m:
                    var_name = m.group(2)
                    c_str = m.group(4)
                    if _DAUGHTER_QUEST_VAR_RE.match(var_name) and _LANDLADY_POISON_RE.search(c_str):
                        continue
                    clean_by_var[var_name] = (m.group(3), c_str)

        if patch_top_ind is not None and clean_by_var:
            for pi in patch_idxs:
                raw_p = lines[pi]
                if len(raw_p) - len(raw_p.lstrip()) != patch_top_ind:
                    continue
                m = _UNIFIABLE_VAR_RE.match(raw_p)
                if m:
                    var_name = m.group(2)
                    clean_val = clean_by_var.get(var_name)
                    if clean_val is not None:
                        c_quote, c_str = clean_val
                        if m.group(4) != c_str:
                            p_quote = m.group(3)
                            val_out = c_str if p_quote == c_quote else c_str.replace(p_quote, "\\" + p_quote)
                            lines[pi] = f"{m.group(1)}{p_quote}{val_out}{p_quote}{m.group(5)}"
                            changed += 1
        # v2.1.11: Also normalize unpaired family-label assignments inside patch_idxs
        if patch_top_ind is not None:
            for pi in patch_idxs:
                raw_p = lines[pi]
                if len(raw_p) - len(raw_p.lstrip()) != patch_top_ind:
                    continue
                m = _UNIFIABLE_VAR_RE.match(raw_p)
                if m and m.group(2) not in clean_by_var:
                    vlow = m.group(2).lower()
                    cur_v = m.group(4).strip()
                    canon_v = _CANON_VAR_FALLBACK.get(vlow)
                    if canon_v and _FAMILY_LEAK_VAL_RE.fullmatch(cur_v) and cur_v != canon_v:
                        p_quote = m.group(3)
                        lines[pi] = f"{m.group(1)}{p_quote}{canon_v}{p_quote}{m.group(5)}"
                        changed += 1
        i = j

    # v2.1.11: Normalize standalone script `$ Mom_name = "Mom"` / `$ Dad_name = "Dad"` leaks
    for idx, raw_ln in enumerate(lines):
        m = _UNIFIABLE_VAR_RE.match(raw_ln)
        if not m:
            continue
        vlow = m.group(2).lower()
        cur_v = m.group(4).strip()
        canon_v = _CANON_VAR_FALLBACK.get(vlow)
        if canon_v and _FAMILY_LEAK_VAL_RE.fullmatch(cur_v) and cur_v != canon_v:
            p_quote = m.group(3)
            lines[idx] = f"{m.group(1)}{p_quote}{canon_v}{p_quote}{m.group(5)}"
            changed += 1
    return "\n".join(lines), changed
