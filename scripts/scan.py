#!/usr/bin/env python3
"""扫描原始截图拼接稿（默认 sanhuyi.md），输出片段、重复、重叠与时间分布统计（只读）。"""

import argparse
import collections
import json
import re
from pathlib import Path

from common import clean_lines_to_text, norm_text, overlap_chars, parse_blocks


def scan(input_path):
    raw = Path(input_path).read_text(encoding="utf-8")
    blocks = parse_blocks(raw)
    norms = [norm_text(clean_lines_to_text(b["lines"])) for b in blocks]
    ts_list = sorted(b["ts"] for b in blocks)
    months = collections.Counter(t[:7] for t in ts_list)
    counter = collections.Counter(n for n in norms if n)

    overlap_links = 0
    for i, a in enumerate(norms):
        for j, b in enumerate(norms):
            if i != j and overlap_chars(a, b, min_k=24) > 0:
                overlap_links += 1
                break

    inner_dates = 0
    for b in blocks:
        t = "\n".join(b["lines"])
        if re.search(r"20\d{2}[-年]\d{1,2}[-月]\d{1,2}", t):
            inner_dates += 1

    empty_blocks = sum(1 for n in norms if not n)
    return {
        "input": str(input_path),
        "block_count": len(blocks),
        "unique_normalized_blocks": len(counter),
        "exact_duplicate_blocks": sum(v - 1 for v in counter.values()),
        "empty_after_watermark_removal": empty_blocks,
        "timestamp_min": ts_list[0] if ts_list else None,
        "timestamp_max": ts_list[-1] if ts_list else None,
        "blocks_with_inner_dates": inner_dates,
        "blocks_with_overlap_successor_or_predecessor": overlap_links,
        "blocks_by_screenshot_month": dict(sorted(months.items())),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="sanhuyi.md")
    parser.add_argument("--json-out", help="可选：将统计结果写入 JSON 文件")
    args = parser.parse_args()

    result = scan(args.input)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    print(text)
    if args.json_out:
        Path(args.json_out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
