#!/usr/bin/env python3
"""从上游 Screenshot2Books 底稿增量同步到本档案库。

安全保证：
- 不覆盖任何已存在的 entries/ 文件正文与手工校对（即使上游插入新块导致重排也不重编号旧条目）。
- 新增内容写入新文件，分配不冲突的新 id 与文件名，最后统一重建四份索引与 related。
- 写入前做块级无损覆盖校验：上游 sanhuyi.md 的每一个非空文本块，其文字都必须能在
  「现有 entries 正文 + 本次新增条目正文」中找到（98% 以上 12 字片段命中），
  若新块被拼接进了与旧条目重叠的候选链，会额外补建条目兜底，绝不丢字。

用法：
  python3 scripts/sync.py                 # 从本机上游路径同步一次
  python3 scripts/sync.py --remote        # 从 GitHub raw 地址同步一次
  python3 scripts/sync.py --source PATH   # 指定其他文件或 URL
  python3 scripts/sync.py --dry-run       # 只预览将新增哪些条目，不写盘
  python3 scripts/sync.py --watch         # 持续监听上游文件，稳定后自动同步
"""

import argparse
import collections
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

from build import (
    FM_ORDER,
    clean_body_text,
    ingest_text,
    load_entries_from_disk,
    verify_no_loss,
    write_indexes,
)
from common import clean_lines_to_text, dump_frontmatter, norm_text, parse_blocks, parse_frontmatter

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "sync.config.json"


def load_config():
    cfg = {
        "local_path": "",
        "remote_url": "",
        "target": "sanhuyi.md",
        "watch_interval": 15,
        "settle_seconds": 8,
    }
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    return cfg


def is_url(s):
    return s.startswith("http://") or s.startswith("https://")


def resolve_source(args, cfg):
    if args.source:
        return args.source
    if args.remote:
        return cfg["remote_url"]
    env_src = os.environ.get("SANHUYI_SOURCE", "").strip()
    if env_src:
        return env_src
    local = cfg.get("local_path", "")
    if local and Path(local).exists():
        return local
    return cfg.get("remote_url") or local


def fetch_source(source):
    if is_url(source):
        req = urllib.request.Request(source, headers={"User-Agent": "sanhuyi-archive-sync/1.0"})
        with urllib.request.urlopen(req, timeout=40) as resp:
            return resp.read().decode("utf-8")
    return Path(source).read_text(encoding="utf-8")


def source_fingerprint(source):
    if is_url(source):
        text = fetch_source(source)
        return hashlib.sha256(text.encode("utf-8")).hexdigest(), text
    p = Path(source)
    st = p.stat()
    return f"{st.st_mtime_ns}:{st.st_size}", None


def shingle_set(s, size=10, step=4):
    if not s:
        return set()
    if len(s) < size:
        return {s}
    out = {s[i:i + size] for i in range(0, len(s) - size + 1, step)}
    out.add(s[-size:])
    return out


def read_existing_entries():
    entries = []
    for path in sorted((ROOT / "entries").glob("**/*.md")):
        text = path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(text)
        clean = clean_body_text({"body": body})
        entries.append({
            "path": path,
            "rel": path.relative_to(ROOT).as_posix(),
            "meta": meta,
            "norm": norm_text(clean),
            "shingles": shingle_set(norm_text(clean)),
            "files": set(meta.get("source_files", [])),
        })
    return entries


def candidate_matches_existing(item, existing, inv_index, file_index):
    cn = norm_text(clean_body_text(item))
    cfs = set(item["meta"].get("source_files", []))
    if not cn:
        return None

    pool = collections.Counter()
    for sh in shingle_set(cn):
        for idx in inv_index.get(sh, ()):
            pool[idx] += 1
    for idx in {i for fn in cfs for i in file_index.get(fn, ())}:
        pool.setdefault(idx, 0)

    best_idx, best_score = None, 0.0
    cand_sh = shingle_set(cn)
    for idx in pool:
        ex = existing[idx]
        en = ex["norm"]
        if not en:
            continue
        if len(cn) >= 24 and cn in en:
            score = 1.0
        elif len(en) >= 24 and en in cn and len(en) >= 0.6 * len(cn):
            score = 0.95
        else:
            inter = len(cand_sh & ex["shingles"])
            cont = inter / max(1, len(cand_sh))
            score = cont if cont >= 0.55 else 0.0
        if score > best_score:
            best_idx, best_score = idx, score
    return best_idx if best_score > 0 else None


def uncovered_blocks(blocks, corpus_texts):
    corpus_norm = norm_text("".join(corpus_texts))
    uncovered = set()
    for i, b in enumerate(blocks):
        bn = b["norm"]
        if not bn:
            continue
        positions = list(range(0, max(1, len(bn) - 11), 5))
        hits = sum(1 for p in positions if bn[p:p + 12] in corpus_norm)
        if hits / max(1, len(positions)) < 0.98:
            uncovered.add(i)
    return uncovered


def select_new_items(items, blocks, existing):
    inv_index = collections.defaultdict(list)
    file_index = collections.defaultdict(list)
    for i, ex in enumerate(existing):
        for sh in ex["shingles"]:
            inv_index[sh].append(i)
        for fn in ex["files"]:
            file_index[fn].append(i)

    selected = []
    selected_ids = set()
    for k, it in enumerate(items):
        if candidate_matches_existing(it, existing, inv_index, file_index) is None:
            selected.append(it)
            selected_ids.add(k)

    corpus = [ex["norm"] for ex in existing] + [norm_text(clean_body_text(it)) for it in selected]
    todo = uncovered_blocks(blocks, corpus)

    while todo:
        best_k, best_hit = None, -1
        for k, it in enumerate(items):
            if k in selected_ids:
                continue
            hit = sum(1 for m in it["members"] if m in todo)
            if hit > best_hit or (hit == best_hit and best_k is not None and len(it["body"]) > len(items[best_k]["body"])):
                if hit > 0:
                    best_k, best_hit = k, hit
        if best_k is not None:
            selected.append(items[best_k])
            selected_ids.add(best_k)
            corpus.append(norm_text(clean_body_text(items[best_k])))
            todo = uncovered_blocks(blocks, corpus)
            continue

        # 兜底：按单个块正文补齐，确保任何非空块文字都不丢失
        added_fallback = False
        for bi in sorted(todo):
            txt = blocks[bi]["clean"]
            if txt and norm_text(txt) not in norm_text("".join(corpus)):
                selected.append({"meta": None, "body": txt, "members": [bi]})
                corpus.append(norm_text(txt))
                added_fallback = True
        todo = uncovered_blocks(blocks, corpus)
        if not added_fallback:
            break

    return selected, sorted(todo)


def allocate_identity(item, used_paths, next_num):
    meta = item.get("meta")
    if meta is None:
        from build import body_char_count, classify_entry, detect_companies, detect_topics, extract_date, make_title

        text = item["body"].strip()
        date, date_source = extract_date(text, "2025-01-01")
        cls = classify_entry(text, text)
        body = text + "\n\n<!-- source: sanhuyi.md | sync fallback | proofread: false -->\n"
        meta = {
            "title": make_title(text, date),
            "author": cls["author"],
            "attribution": cls["attribution"],
            "date": date,
            "date_source": date_source,
            "recorded_at": f"{date} 00:00:00",
            "year": int(date[:4]),
            "category": cls["category"],
            "topics": detect_topics(text),
            "companies": detect_companies(text),
            "source_block_count": 1,
            "source_files": [],
            "char_count": body_char_count(body),
            "proofread": False,
        }
        item = {**item, "meta": meta, "body": body}

    new_id = f"SHY-{next_num[0]:04d}"
    next_num[0] += 1

    date = meta["date"]
    year_dir = date[:4]
    seq = 1
    while True:
        rel = f"entries/{year_dir}/{date}-{seq:02d}.md"
        if rel not in used_paths:
            break
        seq += 1
    used_paths.add(rel)

    item["meta"] = dict(meta, id=new_id)
    item["file"] = rel
    return item


def sync_once(source, dry_run=False):
    cfg = load_config()
    source_text = fetch_source(source)
    target = ROOT / cfg.get("target", "sanhuyi.md")
    old_raw = target.read_text(encoding="utf-8") if target.exists() else ""
    sha = hashlib.sha256(source_text.encode("utf-8")).hexdigest()

    if source_text == old_raw:
        print(f"[sync] 底稿无变化（sha256={sha[:12]}），无需同步。")
        return {"changed": False, "added": [], "uncovered": []}

    blocks = parse_blocks(source_text)
    for b in blocks:
        b["clean"] = clean_lines_to_text(b["lines"])
        b["norm"] = norm_text(b["clean"])

    items = ingest_text(source_text)
    existing = read_existing_entries()
    to_add, remaining = select_new_items(items, blocks, existing)

    used_paths = {ex["rel"] for ex in existing}
    max_id = 0
    for ex in existing:
        m = re.match(r"^SHY-(\d+)$", str(ex["meta"].get("id", "")))
        if m:
            max_id = max(max_id, int(m.group(1)))
    next_num = [max_id + 1]
    to_add = [allocate_identity(it, used_paths, next_num) for it in to_add]

    old_block_count = len(parse_blocks(old_raw))
    print(f"[sync] 底稿片段 {old_block_count} -> {len(blocks)}；合并候选 {len(items)} 篇；"
          f"现有条目 {len(existing)} 篇保持不变，本次新增 {len(to_add)} 篇。")
    for it in to_add:
        print(f"  + {it['meta']['id']} {it['file']} [{it['meta']['char_count']} 字] {it['meta']['title']}")
    if remaining:
        print(f"  警告：仍有 {len(remaining)} 个片段未完全覆盖，块索引：{remaining[:10]}")

    if not dry_run:
        for it in to_add:
            meta = {k: it["meta"].get(k) for k in FM_ORDER if k in it["meta"] and it["meta"][k] is not None}
            content = dump_frontmatter(meta, FM_ORDER) + "\n\n" + it["body"]
            p = ROOT / it["file"]
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")

        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(source_text, encoding="utf-8")
        os.replace(tmp, target)

        entries = load_entries_from_disk()
        write_indexes(entries)
        print(f"[sync] 已写入底稿、{len(to_add)} 篇新条目并重建四份索引（总条目 {len(entries)}）。")

    return {
        "changed": True,
        "added": [it["file"] for it in to_add],
        "uncovered": remaining,
        "sha256": sha,
    }


def watch(source, interval, settle_seconds):
    print(f"[watch] 开始监听 {source}（轮询间隔 {interval}s，静默 {settle_seconds}s 后同步），Ctrl+C 停止。")
    last_fp = None
    pending_fp = None
    pending_since = 0.0
    while True:
        try:
            fp, prefetched = source_fingerprint(source)
            now = time.time()
            if fp != last_fp:
                if fp != pending_fp:
                    pending_fp = fp
                    pending_since = now
                elif now - pending_since >= settle_seconds:
                    if is_url(source) or Path(source).exists():
                        try:
                            sync_once(source)
                            last_fp = fp
                            pending_fp = None
                        except Exception as exc:
                            print(f"[watch] 同步出错（将在下次变化时重试）：{exc}")
                            last_fp = fp
                            pending_fp = None
            time.sleep(interval)
        except KeyboardInterrupt:
            print("\n[watch] 已停止。")
            return
        except FileNotFoundError as exc:
            print(f"[watch] 源文件暂不可读：{exc}，{interval}s 后重试")
            time.sleep(interval)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", help="上游文件路径或 URL（覆盖配置文件与 SANHUYI_SOURCE 环境变量）")
    parser.add_argument("--remote", action="store_true", help="使用配置中的 GitHub raw 地址")
    parser.add_argument("--dry-run", action="store_true", help="只打印将新增哪些条目，不修改任何文件")
    parser.add_argument("--watch", action="store_true", help="持续监听上游变化并自动同步")
    parser.add_argument("--interval", type=float, help="watch 模式轮询间隔秒数")
    parser.add_argument("--settle", type=float, help="watch 模式检测到变化后的静默等待秒数")
    args = parser.parse_args()

    cfg = load_config()
    source = resolve_source(args, cfg)
    if not source:
        sys.exit("未配置上游来源：请设置 sync.config.json 的 local_path 或用 --source 指定。")

    if args.watch:
        interval = args.interval or float(cfg.get("watch_interval", 15))
        settle = args.settle or float(cfg.get("settle_seconds", 8))
        watch(source, interval, settle)
    else:
        sync_once(source, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
