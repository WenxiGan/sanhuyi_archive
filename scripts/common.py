import difflib
import json
import re

TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
FN_RE = re.compile(r"^<!-- filename: (.*) -->$")

WATERMARK_TARGETS = ("醉眼看人間", "醉眼看人间")
WM_SUFFIX_RE = re.compile(
    r"\s*(?:修改于.*|昨天.*|\d+小时前.*|\d+分钟前.*|\d{1,2}-\d{1,2}.*|作者.*|的动态|动态|\d+)$"
)


def parse_blocks(raw):
    blocks = []
    cur = None
    for lineno, line in enumerate(raw.split("\n"), start=1):
        stripped = line.strip()
        if TS_RE.match(stripped):
            if cur is not None:
                blocks.append(cur)
            cur = {"ts": stripped, "line": lineno, "files": [], "lines": []}
        elif cur is not None:
            m = FN_RE.match(stripped)
            if m:
                cur["files"].append(m.group(1))
            else:
                cur["lines"].append(line)
    if cur is not None:
        blocks.append(cur)
    return blocks


def is_watermark_line(line):
    t = line.strip()
    if not t or len(t) > 26:
        return False
    compact = t.replace(" ", "").replace("*", "")
    if "仅代表个人观点，与雪球" in compact or "所有文章仅代表个人观点" in compact:
        return True
    if compact in ("发讨论…", "发讨论⋯", "广予茶座"):
        return True
    if "，" in t or "。" in t:
        return False
    c2 = WM_SUFFIX_RE.sub("", compact)
    c3 = re.sub(r"^(?:雪球|雪取|以雪取|必雪取)[：:]?", "", c2)
    for cand in (c2, c3):
        if len(cand) < 3 or len(cand) > 15:
            continue
        if "醉眼" in cand and "人" in cand:
            return True
        for target in WATERMARK_TARGETS:
            if difflib.SequenceMatcher(None, cand, target).ratio() >= 0.58:
                return True
    return False


def clean_lines_to_text(lines):
    filtered = []
    for i, l in enumerate(lines):
        s = l.strip()
        if is_watermark_line(l):
            prev = lines[i - 1].strip().replace(" ", "") if i > 0 else ""
            if s.replace(" ", "") == "广予茶座" and prev in ("价", "值", "价值"):
                if filtered and filtered[-1].strip() in ("价", "值", "价值"):
                    filtered.pop()
            continue
        filtered.append(l.rstrip())
    s = "\n".join(filtered).strip()
    if not s:
        return ""
    paras = re.split(r"\n\s*\n", s)
    out = []
    for p in paras:
        parts = [x.strip() for x in p.split("\n") if x.strip()]
        buf = ""
        for part in parts:
            if not buf:
                buf = part
            elif (
                part[0].isdigit() and re.match(r"^\d{4}-", part)
            ) or part.startswith("修改于"):
                buf += " " + part
            elif (
                buf[-1].isascii()
                and buf[-1].isalnum()
                and part[0].isascii()
                and part[0].isalnum()
            ):
                buf += " " + part
            else:
                buf += part
        if buf:
            out.append(buf)
    return "\n\n".join(out)


def norm_text(s):
    return re.sub(r"\s+", "", s)


def count_nonws_prefix(raw_text, n_norm):
    c = 0
    for idx, ch in enumerate(raw_text):
        if not ch.isspace():
            c += 1
            if c == n_norm:
                return idx + 1
    return len(raw_text)


def overlap_chars(a_norm, b_norm, min_k=24, max_window=600):
    if len(b_norm) >= 10 and b_norm in a_norm:
        return len(b_norm)
    max_k = min(len(a_norm), len(b_norm), max_window)
    for k in range(max_k, min_k - 1, -1):
        if a_norm.endswith(b_norm[:k]):
            return k
    return 0


def yaml_quote(value):
    return json.dumps(value, ensure_ascii=False)


def dump_frontmatter(meta, order):
    lines = ["---"]
    for key in order:
        if key not in meta or meta[key] is None:
            continue
        val = meta[key]
        if isinstance(val, bool):
            lines.append(f"{key}: {'true' if val else 'false'}")
        elif isinstance(val, int):
            lines.append(f"{key}: {val}")
        elif isinstance(val, list):
            lines.append(f"{key}: {json.dumps(val, ensure_ascii=False)}")
        else:
            lines.append(f"{key}: {yaml_quote(str(val))}")
    lines.append("---")
    return "\n".join(lines)


def parse_frontmatter(text):
    if not text.startswith("---\n"):
        raise ValueError("missing frontmatter")
    end = text.find("\n---\n", 4)
    if end == -1:
        raise ValueError("unterminated frontmatter")
    raw_fm = text[4:end]
    meta = {}
    for line in raw_fm.split("\n"):
        if not line.strip() or ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if val.startswith('"') or val.startswith("["):
            meta[key] = json.loads(val)
        elif val in ("true", "false"):
            meta[key] = val == "true"
        else:
            try:
                meta[key] = int(val)
            except ValueError:
                meta[key] = val
    body = text[end + 5:]
    return meta, body
