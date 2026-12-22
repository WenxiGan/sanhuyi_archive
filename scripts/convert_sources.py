#!/usr/bin/env python3
"""将本地 PDF / DOC / DOCX 原件转换为按原册组织的 Markdown 文档（sources/）。

提取方式：
- PDF：PyMuPDF（pip install pymupdf）精确文字层 + 逐字符坐标按视觉行重排标点，无需 OCR。
- DOCX：标准库 zipfile + XML 提取段落原文。
- DOC：macOS 自带 textutil 转为纯文本。

默认行为：若 sources/ 已有 Markdown 文件，只根据现有文件重建 SOURCES.md 与 SOURCES.json，
不覆盖人工修改；sources/ 为空时自动执行完整转换。传入 --rebuild 才会强制从原件重新生成并覆盖。
"""

import argparse
import collections
import difflib
import json
import re
import statistics
import subprocess
import sys
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import detect_companies, detect_topics
from common import dump_frontmatter, norm_text, parse_frontmatter

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_DIR = "散户乙_东财和雪球旧帖"

RADICAL_FIX = {
    "⻓": "长", "⻚": "页", "⻛": "风", "⻅": "见", "⺠": "民", "⻄": "西",
    "⻆": "角", "⻋": "车", "⻔": "门", "⻝": "食", "⻢": "马", "⻤": "鬼",
    "⻜": "飞", "⻰": "龙", "⻘": "青", "⻩": "黄", "⻦": "鸟", "⻨": "麦",
    "⻣": "骨", "⻬": "齐", "⻥": "鱼", "⻉": "贝", "⻙": "韦", "⻁": "虎",
    "⻮": "齿", "⺎": "兀",
}

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
FM_ORDER = [
    "title",
    "source_files",
    "doc_group",
    "date_start",
    "date_end",
    "period_basis",
    "pages",
    "companies",
    "topics",
    "char_count",
    "conversion",
    "proofread",
]
DATE_ONLY_RE = re.compile(r"^20\d{2}[-年.]\d{1,2}[-月.]\d{1,2}日?$")
DATE_DOTMD_RE = re.compile(r"^\d{1,2}-\d{1,2}\s+\d{1,2}:\d{2}$")


def clean_chars(s):
    out = []
    for ch in s:
        o = ord(ch)
        if o == 0xA0:
            out.append(" ")
        elif ch in RADICAL_FIX:
            out.append(RADICAL_FIX[ch])
        elif 0x2E80 <= o <= 0x2FDF or 0xF900 <= o <= 0xFAFF:
            out.append(unicodedata.normalize("NFKC", ch))
        elif 0xE000 <= o <= 0xF8FF:
            continue
        elif ch in ("\u200b", "\ufeff", "\xad"):
            continue
        else:
            out.append(ch)
    return "".join(out)


def join_span_texts(parts):
    buf = ""
    for p in parts:
        p = p.strip() if p.strip() else ""
        if not p:
            continue
        if buf and buf[-1].isascii() and buf[-1].isalnum() and p[0].isascii() and p[0].isalnum():
            buf += " " + p
        else:
            buf += p
    return buf.strip()


def extract_pdf_paragraphs(path):
    import pymupdf

    doc = pymupdf.open(path)
    all_page_rows = []
    for pno in range(len(doc)):
        page = doc[pno]
        page_h = page.rect.height
        spans = []
        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            for l in b.get("lines", []):
                for s in l.get("spans", []):
                    t = clean_chars(s.get("text", ""))
                    if not t.strip():
                        continue
                    x0, y0, x1, y1 = s["bbox"]
                    yc = (y0 + y1) / 2
                    if yc < 30 or yc > page_h - 28:
                        continue
                    spans.append((x0, yc, t))
        spans.sort(key=lambda s: (s[1], s[0]))
        rows = []
        for x0, yc, t in spans:
            if rows and abs(rows[-1]["yc"] - yc) <= 3.5:
                rows[-1]["items"].append((x0, t))
            else:
                rows.append({"yc": yc, "items": [(x0, t)]})
        page_rows = []
        for r in rows:
            r["items"].sort(key=lambda it: it[0])
            txt = join_span_texts([t for _, t in r["items"]])
            txt = txt.replace("  ", " ").strip()
            if txt:
                page_rows.append({"page": pno, "yc": r["yc"], "text": txt})
        all_page_rows.append(page_rows)

    # 剔除跨页重复出现的短导航/栏目标签
    line_pages = collections.defaultdict(set)
    for rows in all_page_rows:
        for r in rows:
            line_pages[r["text"]].add(r["page"])
    n_pages = max(1, len(doc))

    nav_exact = {"搜索", "发帖", "味更醇", "登录/注册", "下载App", "关注", "Q"}
    filtered_pages = []
    for rows in all_page_rows:
        kept = []
        for r in rows:
            t = r["text"]
            compact = re.sub(r"\s+", "", t)
            if "首页" in compact[:12] and "精华" in compact[:20] and "行情" in compact[:30]:
                continue
            if t in nav_exact:
                continue
            if "雪球基金第一课" in t or "加入微信学习群" in t or ("微信扫码" in t and "免费" in t):
                continue
            if "xueqiu.com/" in t and r["yc"] > 760:
                continue
            if len(t) <= 35 and len(line_pages[t]) >= max(4, 0.4 * n_pages):
                continue
            kept.append(r)
        filtered_pages.append(kept)

    gaps = []
    for rows in filtered_pages:
        for a, b in zip(rows, rows[1:]):
            d = b["yc"] - a["yc"]
            if 10 <= d <= 23:
                gaps.append(d)
    pitch = statistics.median(gaps) if gaps else 16.0

    paras = []
    for pno, rows in enumerate(filtered_pages):
        for r in rows:
            t = r["text"]
            if not paras:
                paras.append({"text": t, "last_yc": r["yc"], "page": pno})
                continue
            prev = paras[-1]
            if DATE_ONLY_RE.match(t) or DATE_ONLY_RE.match(prev["text"]):
                is_break = True
            elif pno != prev["page"]:
                is_break = prev["text"].rstrip()[-1] in "。！？；”’）" or bool(DATE_ONLY_RE.match(t))
            else:
                is_break = (r["yc"] - prev["last_yc"]) > 1.55 * pitch
            if is_break:
                paras.append({"text": t, "last_yc": r["yc"], "page": pno})
            else:
                prev["text"] = join_span_texts([prev["text"], t])
                prev["last_yc"] = r["yc"]

    result = []
    for p in paras:
        t = p["text"].strip()
        if DATE_ONLY_RE.match(t):
            dm = re.search(r"(20\d{2})[-年.](\d{1,2})[-月.](\d{1,2})", t)
            result.append(f"### {int(dm.group(1)):04d}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}")
        else:
            result.append(t)
    return result, len(doc)


def extract_docx_paragraphs(path):
    with zipfile.ZipFile(path) as z:
        xml_bytes = z.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    body = root.find(W_NS + "body")
    out = []
    for p in body.iter(W_NS + "p"):
        parts = []
        for node in p.iter():
            if node.tag == W_NS + "t" and node.text:
                parts.append(node.text)
            elif node.tag == W_NS + "tab":
                parts.append(" ")
            elif node.tag == W_NS + "br":
                parts.append("\n")
        s = clean_chars("".join(parts)).strip()
        if not s:
            continue
        if DATE_ONLY_RE.match(s):
            dm = re.search(r"(20\d{2})[-年.](\d{1,2})[-月.](\d{1,2})", s)
            out.append(f"### {int(dm.group(1)):04d}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}")
        else:
            out.append(s)
    return out


def extract_doc_paragraphs(path):
    proc = subprocess.run(
        ["textutil", "-convert", "txt", "-stdout", str(path)],
        capture_output=True,
        check=True,
    )
    raw = proc.stdout.decode("utf-8", errors="replace")
    out = []
    for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        s = clean_chars(line).strip()
        if not s:
            continue
        if DATE_DOTMD_RE.match(s):
            out.append(f"**{s}**")
        else:
            out.append(s)
    return out


def iso_date(y, m, d):
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


def filename_period(name):
    m = re.search(r"[（(](\d{4})[.](\d{1,2})[.](\d{1,2})\s*[-—~]\s*(\d{4})[.-](\d{1,2})[.-](\d{1,2})[）)]", name)
    if m:
        return iso_date(*m.groups()[:3]), iso_date(*m.groups()[3:])
    return None, None


def classify_source(rel_path):
    p = Path(rel_path)
    name = p.name
    if p.parent == Path("."):
        return {
            "key": "root-sanhuyi-docx",
            "group": "专题与汇编",
            "stem": "散户乙摘编",
            "title": "散户乙摘编（原文件：散户乙.docx）",
            "rank": 999,
            "priority": 10 if p.suffix == ".docx" else 5,
        }
    if "东财留言" in name:
        m = re.search(r"东财留言(\d+(?:\.\d+)?)", name)
        num = m.group(1) if m else "misc"
        stem = f"散户乙东财留言{num}"
        ds, de = filename_period(name)
        title = stem
        rank = float(num)
        return {
            "key": f"dongcai-{num}",
            "group": "东财留言",
            "stem": stem,
            "title": title,
            "rank": rank,
            "priority": 10 if p.suffix == ".docx" else 5,
        }
    if "雪球旧帖摘录" in name:
        m = re.search(r"摘录(\d+)", name)
        num = m.group(1) if m else "00"
        stem = f"散户乙雪球旧帖摘录{num}"
        return {
            "key": f"xq-{num}",
            "group": "雪球旧帖摘录",
            "stem": stem,
            "title": stem,
            "rank": int(num),
            "priority": 10 if p.suffix == ".docx" else 5,
        }
    if "女儿教育" in name:
        return {
            "key": "edu-daughter",
            "group": "专题与汇编",
            "stem": "关于女儿教育的系列文章",
            "title": "散户乙：关于女儿教育的系列文章",
            "rank": 1,
            "priority": 10 if p.suffix == ".docx" else 5,
        }
    if "近八年" in name:
        return {
            "key": "8y-6w",
            "group": "专题与汇编",
            "stem": "散户乙近八年6万字发言汇编",
            "title": "散户乙近八年6万字发言汇编（含补充发言）",
            "rank": 2,
            "priority": 10 if p.suffix == ".docx" else 5,
        }
    if "20万字" in name:
        return {
            "key": "20w-words",
            "group": "专题与汇编",
            "stem": "散户乙20万字发言记录",
            "title": "散户乙20万字发言记录",
            "rank": 3,
            "priority": 10 if p.suffix == ".docx" else 5,
        }
    if "2023发言" in name:
        return {
            "key": "speech-2023",
            "group": "专题与汇编",
            "stem": "散户乙2023发言",
            "title": "散户乙2023发言（一MAN）",
            "rank": 4,
            "priority": 10 if p.suffix == ".docx" else 5,
        }
    return {
        "key": name,
        "group": "专题与汇编",
        "stem": p.stem[:30],
        "title": p.stem[:40],
        "rank": 500,
        "priority": 5,
    }


def body_char_count(body):
    no_comments = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    return len(norm_text(no_comments))


def extract_body_dates(paras):
    years_dates = []
    for p in paras[:400]:
        clean_p = re.sub(r"修改于\s*20\d{2}[-年.]\d{1,2}[-月.]\d{1,2}[^\s]*\s*\d{0,2}:?\d{0,2}", "", p)
        for m in re.finditer(r"(20\d{2})[-年.](\d{1,2})[-月.](\d{1,2})日?", clean_p):
            y, mo, d = map(int, m.groups())
            if 2000 <= y <= 2026 and 1 <= mo <= 12 and 1 <= d <= 31:
                years_dates.append(f"{y:04d}-{mo:02d}-{d:02d}")
    if years_dates:
        return min(years_dates), max(years_dates), "正文可识别日期范围（仅供参考，部分原帖无年份）"
    return None, None, "未检出明确日期"


def extract_title_period(paras):
    candidates = [p for p in paras[:30] if "摘录" in p and len(p) <= 60]
    joined = "\n".join(candidates)
    m = re.search(r"(20\d{2})年(\d{1,2})月\s*[—\-~至]+\s*(20\d{2})年(\d{1,2})月", joined)
    if m:
        y1, m1, y2, m2 = map(int, m.groups())
        return f"{y1:04d}-{m1:02d}", f"{y2:04d}-{m2:02d}"
    return None, None


def convert_all(input_dir):
    input_dir = Path(input_dir)
    files = []
    if (ROOT / "散户乙.docx").exists():
        files.append(ROOT / "散户乙.docx")
    for p in sorted(input_dir.iterdir()):
        if p.is_file() and p.suffix.lower() in (".pdf", ".doc", ".docx") and not p.name.startswith("~$"):
            files.append(p)

    groups = collections.defaultdict(list)
    for p in files:
        rel_for_class = Path(p.name) if p.parent.resolve() == ROOT.resolve() else Path("sub") / p.name
        # root 判断：input_dir 内的文件父目录不是 ROOT；根目录散户乙.docx 的父目录是 ROOT
        cls = classify_source(rel_for_class)
        groups[cls["key"]].append((p, cls))

    items = []
    for key, members in sorted(groups.items(), key=lambda kv: (kv[1][0][1]["group"], kv[1][0][1]["rank"])):
        members.sort(key=lambda pc: -pc[1]["priority"])
        chosen_p, cls = members[0]
        all_names = [p.name for p, _ in members]
        ext = chosen_p.suffix.lower()
        pages = None
        if ext == ".pdf":
            paras, pages = extract_pdf_paragraphs(chosen_p)
            conversion = "pymupdf-text-layer"
        elif ext == ".docx":
            paras = extract_docx_paragraphs(chosen_p)
            conversion = "docx-xml"
        else:
            paras = extract_doc_paragraphs(chosen_p)
            conversion = "textutil-txt"

        # 若 docx 与 pdf 双版本并存，简单核验正文相似度并记录在说明中
        twin_note = None
        if len(members) > 1:
            other_p = members[1][0]
            other_paras = []
            if other_p.suffix.lower() == ".pdf":
                other_paras, _ = extract_pdf_paragraphs(other_p)
            elif other_p.suffix.lower() == ".docx":
                other_paras = extract_docx_paragraphs(other_p)
            a = norm_text("".join(paras))[:4000]
            b = norm_text("".join(other_paras))[:4000]
            sim = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0
            twin_note = f"同册存在 {other_p.name}，与主提取稿前4000字相似度 {sim:.2f}，已合并来源避免重复建册。"

        title = cls["title"]
        ds_fn, de_fn = filename_period(chosen_p.name)
        if cls["key"] == "dongcai-16.5":
            ds_fn, de_fn = "2010-01-23", "2010-02-10"
        elif cls["key"] == "dongcai-19.5":
            ds_fn, de_fn = "2012-10-17", "2013-02-21"
        if ds_fn and de_fn:
            ds, de = ds_fn, de_fn
            period_basis = "原文件标注区间"
        elif cls["group"] == "雪球旧帖摘录":
            ds, de = extract_title_period(paras)
            if ds and de:
                period_basis = "原整理册标题标注年月区间"
            else:
                ds, de, period_basis = extract_body_dates(paras)
        else:
            ds, de, period_basis = extract_body_dates(paras)
        if ds and de and cls["group"] != "东财留言" and period_basis != "原文件标注区间":
            title = f"{title}（{ds} 至 {de}）"
        if cls["group"] == "东财留言" and ds and de:
            title = f"{cls['stem']}（{ds} 至 {de}）"

        meta = {
            "title": title,
            "source_files": all_names,
            "doc_group": cls["group"],
            "date_start": ds or "",
            "date_end": de or "",
            "period_basis": period_basis if not twin_note else period_basis,
            "companies": detect_companies("\n".join(paras)),
            "topics": detect_topics("\n".join(paras)),
            "char_count": body_char_count("\n\n".join(paras)),
            "conversion": conversion,
            "proofread": False,
        }
        if pages is not None:
            meta["pages"] = pages
        body = "\n\n".join(paras) + "\n"
        items.append({
            "meta": meta,
            "body": body,
            "group": cls["group"],
            "rank": cls["rank"],
            "stem": cls["stem"],
            "twin_note": twin_note,
            "rel_path": f"sources/{cls['group']}/{cls['stem']}.md",
        })

    items.sort(key=lambda it: (["东财留言", "雪球旧帖摘录", "专题与汇编"].index(it["group"]), it["rank"]))
    return items


def load_sources_from_disk():
    sources_dir = ROOT / "sources"
    items = []
    for p in sorted(sources_dir.glob("**/*.md")):
        if p.name == "README.md":
            continue
        rel = p.relative_to(ROOT).as_posix()
        meta, body = parse_frontmatter(p.read_text(encoding="utf-8"))
        meta["char_count"] = body_char_count(body)
        order = FM_ORDER + [k for k in meta if k not in FM_ORDER]
        new_text = dump_frontmatter(meta, order) + "\n\n" + body.lstrip("\n")
        if new_text != p.read_text(encoding="utf-8"):
            p.write_text(new_text, encoding="utf-8")
        group = meta.get("doc_group", "专题与汇编")
        rank = 0
        m = re.search(r"(\d+(?:\.\d+)?)", p.stem)
        if m:
            rank = float(m.group(1))
        items.append({"meta": meta, "body": body, "file": rel, "group": group, "rank": rank})
    group_order = {"东财留言": 0, "雪球旧帖摘录": 1, "专题与汇编": 2}
    items.sort(key=lambda e: (group_order.get(e["group"], 9), e["rank"], e["file"]))
    return items


def write_source_indexes(items):
    total_chars = sum(e["meta"]["char_count"] for e in items)
    md = [
        "# SOURCES · 完整原始文档转换稿",
        "",
        "本目录（`sources/`）由本地 PDF / DOC / DOCX 原件提取生成，**按原始整理册一册一篇 Markdown 保留完整结构**。本索引由 `python3 scripts/convert_sources.py` 自动生成，请勿手改。",
        "",
        f"- 文档册数：**{len(items)}**",
        f"- 非空白字符总数：**{total_chars:,}**",
        "",
        "> **与 `entries/` 的区别**：`sources/` 保留整册原文（如东财留言 01–19、雪球旧帖摘录 00–15、20万字汇编），文字来自 PDF 精确文字层（PyMuPDF 按坐标还原标点）或 Word 原文，准确度高，适合系统通读；不同册之间内容存在重叠（例如《20万字发言记录》包含了大量东财留言内容），`sources/` 与 `entries/` 之间也未做跨文档去重，统计字数或引用时请勿重复计算。部分册前部还带有原整理者的按语、转载说明（如“笔者”“炎荷居”整理注记），阅读时请注意与散户乙原文区分。",
        "",
    ]
    groups_order = ["东财留言", "雪球旧帖摘录", "专题与汇编"]
    for g in groups_order:
        sub = [e for e in items if e["group"] == g]
        md.append(f"## {g}（{len(sub)} 册）")
        md.append("")
        md.append("| 册名 | 日期区间 | 字数 | 页数 | 提取方式 |")
        md.append("| --- | --- | ---: | ---: | --- |")
        for e in sub:
            m = e["meta"]
            period = f"{m.get('date_start', '')} ~ {m.get('date_end', '')}".strip(" ~")
            pages = m.get("pages", "")
            conv = m.get("conversion", "")
            md.append(f"| [{m['title']}]({e['file']}) | {period} | {m['char_count']:,} | {pages} | {conv} |")
        md.append("")
    (ROOT / "SOURCES.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    payload = {
        "schema_version": 1,
        "description": "完整原始文档转换稿索引。按原始册组织，册与册之间以及与 entries/ 之间存在内容重叠，请勿跨库简单累加字数。",
        "document_count": len(items),
        "total_char_count": total_chars,
        "documents": [
            {**e["meta"], "file": e["file"]}
            for e in items
        ],
    }
    (ROOT / "SOURCES.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", default=DEFAULT_INPUT_DIR, help="PDF/DOC/DOCX 所在目录（根目录的散户乙.docx 也会自动纳入）")
    parser.add_argument("--rebuild", action="store_true", help="强制从原件重新转换并覆盖 sources/ 下对应文件")
    args = parser.parse_args()

    has_md = any((ROOT / "sources").glob("**/*.md"))
    if args.rebuild or not has_md:
        items = convert_all(args.input_dir)
        for it in items:
            out = ROOT / it["rel_path"]
            out.parent.mkdir(parents=True, exist_ok=True)
            meta = {k: it["meta"].get(k) for k in FM_ORDER if k in it["meta"] and it["meta"][k] is not None}
            out.write_text(dump_frontmatter(meta, FM_ORDER) + "\n\n" + it["body"], encoding="utf-8")
            if it["twin_note"]:
                print(it["twin_note"])
        loaded = load_sources_from_disk()
        write_source_indexes(loaded)
        print(f"已从原件转换 {len(items)} 册，写入 {ROOT / 'sources'}；总非空白字符 {sum(x['meta']['char_count'] for x in loaded):,}。")
    else:
        loaded = load_sources_from_disk()
        write_source_indexes(loaded)
        print(f"已按现有 sources/ 重建 SOURCES 索引，共 {len(loaded)} 册（未改动正文）。")


if __name__ == "__main__":
    main()
