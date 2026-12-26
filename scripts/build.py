#!/usr/bin/env python3
"""索引构建与条目初始化脚本。

默认（无参数）：
- 若 entries/ 已有 Markdown 条目：不改动条目正文，只根据现有条目重建四份索引
  （CATALOG.md、CATALOG.json、TOPICS.md、COMPANIES.md），并同步 char_count 与 related 近重复链接。
- 若 entries/ 为空或不存在：先从 sanhuyi.md 做无损去重拼接生成条目，再生成索引。

--rebuild-entries：强制用 sanhuyi.md 重新生成并覆盖对应条目文件（会覆盖对应条目的手工修改，慎用）。
"""

import argparse
import collections
import difflib
import json
import re
from datetime import datetime
from pathlib import Path

from common import (
    clean_lines_to_text,
    count_nonws_prefix,
    dump_frontmatter,
    norm_text,
    overlap_chars,
    parse_blocks,
    parse_frontmatter,
)

ROOT = Path(__file__).resolve().parent.parent

TAXONOMY = {
    "投资本质": {
        "股权思维": [r"股权思维", r"股权", r"股东思维", r"当股东", r"企业的一部分"],
        "赚股数": [r"赚股数", r"股数.{0,6}增加", r"增加.{0,6}股数", r"积累股数", r"股数.{0,4}增长"],
        "赚差价": [r"赚差价", r"差价", r"低买高卖", r"高抛低吸", r"波段", r"价差", r"倒差价"],
        "企业所有权": [r"企业所有权", r"买公司", r"买下.{0,6}公司", r"拥有.{0,8}公司", r"私有化", r"非上市公司"],
    },
    "企业分析": {
        "定量与定性": [r"定量", r"定性", r"财务报表", r"财报", r"年报", r"毛利率", r"净利率", r"负债率"],
        "ROE": [r"ROE", r"roe", r"净资产收益率"],
        "ROA": [r"ROA", r"roa", r"总资产收益率", r"资产回报率"],
        "自由现金流": [r"自由现金流", r"现金流"],
    },
    "投资估值": {
        "股息率": [r"股息率", r"分红率", r"股息", r"分红.{0,8}收益"],
        "市净率": [r"市净率", r"\bPB\b", r"\bpb\b", r"倍PB", r"破净"],
        "投资回报率": [r"投资回报率", r"回报率", r"市盈率", r"\bPE\b", r"\bpe\b"],
        "机会成本": [r"机会成本", r"存银行", r"银行存款", r"存款利率", r"国债", r"理财收益"],
    },
    "投资实践": {
        "分红再投资": [r"分红再投资", r"分红.{0,6}再?买", r"红利再投资", r"分红.{0,4}投"],
        "集中持仓": [r"集中持仓", r"集中投资", r"满仓", r"重仓", r"分散投资", r"仓位"],
        "换股": [r"换股", r"换仓", r"调仓", r"卖出.{0,10}买入"],
        "融资": [r"融资", r"杠杆", r"借钱", r"抵押.{0,4}买"],
    },
    "市场认知": {
        "股价波动": [r"股价波动", r"波动", r"大跌", r"大涨", r"暴跌", r"下跌", r"涨停", r"跌停"],
        "牛熊周期": [r"牛市", r"熊市", r"牛熊", r"周期", r"底部", r"顶部", r"抄底", r"逃顶"],
        "市场情绪": [r"市场情绪", r"恐慌", r"贪婪", r"乐观", r"悲观", r"市场先生", r"共识", r"情绪"],
    },
    "宏观经济": {
        "中国经济": [r"中国经济", r"宏观经济", r"宏观", r"\bGDP\b", r"经济增速", r"内需", r"外贸"],
        "通缩": [r"通缩", r"通胀", r"通货膨胀", r"通货紧缩", r"物价"],
        "消费": [r"消费降级", r"消费升级", r"消费疲软", r"消费场景", r"消费力", r"刺激消费", r"消费者"],
        "社会发展": [r"社会发展", r"老龄化", r"人口结构", r"出生率", r"人工智能", r"科技进步"],
    },
    "投资成长": {
        "投资经历": [r"2013", r"2014", r"2008", r"刚入市", r"入市", r"投资生涯", r"投资经历", r"一三年", r"08年"],
        "认知转变": [r"认知.{0,4}变", r"转变", r"醒悟", r"悟到", r"想明白", r"思想.{0,4}变化", r"转变观念"],
        "错误与反思": [r"错误", r"犯错", r"反思", r"教训", r"失误", r"错的离谱", r"错.{0,4}离谱", r"后悔"],
    },
    "人生哲学": {
        "财富观": [r"财富", r"有钱人", r"穷人", r"富人", r"金钱", r"财务自由"],
        "幸福": [r"幸福", r"快乐", r"开心"],
        "教育": [r"教育", r"孩子", r"女儿", r"儿子", r"读书", r"学校", r"家长"],
        "生活方式": [r"生活方式", r"退休", r"养生", r"身体健康", r"喝茶", r"旅游", r"旅行", r"钓鱼"],
    },
}

COMPANY_REGISTRY = [
    {"name": "泸州老窖", "codes": "000568", "aliases": "泸州老窖、老窖", "pattern": r"泸州老窖|老窖"},
    {"name": "贵州茅台", "codes": "600519", "aliases": "贵州茅台、茅台", "pattern": r"茅台"},
    {"name": "中国神华", "codes": "601088 / 01088", "aliases": "中国神华、神华", "pattern": r"神华"},
    {"name": "五粮液", "codes": "000858", "aliases": "五粮液", "pattern": r"五粮液"},
    {"name": "长江电力", "codes": "600900", "aliases": "长江电力", "pattern": r"长江电力"},
    {"name": "陕西煤业", "codes": "601225", "aliases": "陕西煤业、陕煤", "pattern": r"陕西煤业|陕煤"},
    {"name": "洋河股份", "codes": "002304", "aliases": "洋河股份、洋河", "pattern": r"洋河"},
    {"name": "山西汾酒", "codes": "600809", "aliases": "山西汾酒、汾酒", "pattern": r"汾酒"},
    {"name": "中国海油", "codes": "600938 / 00883", "aliases": "中国海油、中海油、海油", "pattern": r"中国海油|中海油|海油"},
    {"name": "腾讯控股", "codes": "00700", "aliases": "腾讯控股、腾讯", "pattern": r"腾讯"},
]

TOPIC_RES = {
    f"{t1}/{t2}": [re.compile(p) for p in pats]
    for t1, subs in TAXONOMY.items()
    for t2, pats in subs.items()
}
COMPANY_RES = [(c["name"], re.compile(c["pattern"])) for c in COMPANY_REGISTRY]

ATTRIBUTION_LABELS = {
    "self": "散户乙本人",
    "mixed": "对话/群聊/含他人发言",
    "third-party": "明确他人内容",
    "uncertain": "归属待考",
}

DATE_SOURCE_LABELS = {
    "post": "雪球帖子时间戳",
    "title": "标题或文首标注日期",
    "screenshot": "截图记录时间（非确切发言时间）",
}

FM_ORDER = [
    "id",
    "title",
    "author",
    "attribution",
    "date",
    "date_source",
    "recorded_at",
    "recorded_until",
    "year",
    "category",
    "topics",
    "companies",
    "related",
    "source_block_count",
    "source_files",
    "char_count",
    "proofread",
]

SPEAKER_RE = re.compile(r"(?m)^[\s*>]*([一-龥]{1,4})[\s*]*[：:]")
SPEAKER_STOPWORDS = {
    "总结", "观点", "逻辑", "理由", "结论", "核心", "本质", "风险", "注", "备注",
    "说明", "标题", "目录", "第一", "第二", "第三", "散户乙", "原文", "转载", "来源",
    "投资", "价值", "问题", "回答", "问", "答", "来说", "比如", "例如", "关键", "前提",
    "背景", "原因", "影响", "意义", "作用", "好处", "坏处", "收益", "成本", "价格",
    "公司", "股票", "股市", "企业", "行业", "市场", "散户", "股民", "条件", "标准",
    "原则", "方法", "策略", "情况", "例子", "答案", "方式", "过程", "结果", "目的",
    "感受", "重点", "要点", "提示", "补充", "正文", "内容", "回复", "评论", "楼主",
}
SPEAKER_END_BAD = ("说", "是", "的", "了", "明", "题", "点", "法", "看", "言", "想", "事")

KNOWN_XUEQIU_AUTHORS = {
    "大道无形我有型": ("段永平（大道无形我有型）", "third-party"),
    "披着虎皮的猪": ("披着虎皮的猪（雪球用户）", "third-party"),
    "觉寤": ("觉寤（雪球用户）", "third-party"),
    "公子是长安": ("公子是长安（雪球用户）", "third-party"),
    "长线渔民": ("长线渔民（雪球用户）", "third-party"),
    "超级鹿鼎公": ("超级鹿鼎公（雪球用户）", "third-party"),
    "老吳酿股": ("老吳酿股（雪球用户）", "third-party"),
    "雪球投资第一课②": ("雪球投资第一课（雪球官方账号）", "third-party"),
    "平常心-自己地飞翔": ("平常心-自己地飞翔（雪球用户）", "third-party"),
    "醉眼看人間": ("醉眼看人间（转载账号发布，内容归属待核）", "uncertain"),
    "醉眼看人间": ("醉眼看人间（转载账号发布，内容归属待核）", "uncertain"),
}

ORAL_PATTERNS = [r"是不是", r"我跟你讲", r"然后呢", r"什么的"]


def merge_blocks(blocks):
    for b in blocks:
        b["clean"] = clean_lines_to_text(b["lines"])
        b["norm"] = norm_text(b["clean"])

    pairs = []
    for i, a in enumerate(blocks):
        if not a["norm"]:
            continue
        an_tail = a["norm"][-600:]
        for j, b in enumerate(blocks):
            if i == j or not b["norm"]:
                continue
            if b["norm"][:24] not in an_tail and b["norm"] not in a["norm"]:
                continue
            k = overlap_chars(a["norm"], b["norm"], min_k=24)
            if k > 0:
                pairs.append((k, i, j))
    pairs.sort(key=lambda x: -x[0])

    rep = list(range(len(blocks)))

    def find(x):
        while rep[x] != x:
            rep[x] = rep[rep[x]]
            x = rep[x]
        return x

    cdata = {
        i: {"members": [i], "text": blocks[i]["clean"], "norm": blocks[i]["norm"]}
        for i in range(len(blocks))
        if blocks[i]["norm"]
    }
    has_succ, has_pred = set(), set()
    for _, i, j in pairs:
        ri, rj = find(i), find(j)
        if ri == rj or ri not in cdata or rj not in cdata:
            continue
        if ri in has_succ or rj in has_pred:
            continue
        a, b = cdata[ri], cdata[rj]
        ok = overlap_chars(a["norm"], b["norm"], min_k=24)
        if ok <= 0:
            continue
        if b["norm"] in a["norm"]:
            new_text = a["text"]
        else:
            cut = count_nonws_prefix(b["text"], ok)
            new_text = a["text"] + b["text"][cut:]
        cdata[ri] = {
            "members": sorted(a["members"] + b["members"]),
            "text": new_text,
            "norm": norm_text(new_text),
        }
        has_succ.add(ri)
        has_pred.add(rj)
        rep[rj] = ri
        del cdata[rj]

    chains = sorted(cdata.values(), key=lambda c: min(c["members"]))
    for c in chains:
        c["t_first"] = min(blocks[m]["ts"] for m in c["members"])
        c["t_last"] = max(blocks[m]["ts"] for m in c["members"])

    stitched = []
    cur = None
    for c in chains:
        if cur is None:
            cur = c
            continue
        gap = (
            datetime.strptime(c["t_first"], "%Y-%m-%d %H:%M:%S")
            - datetime.strptime(cur["t_last"], "%Y-%m-%d %H:%M:%S")
        ).total_seconds()
        if -30 <= gap <= 120 and ends_open(cur["text"]) and not starts_header(c["text"]):
            bn = norm_text(c["text"])
            ov = overlap_chars(cur["norm"], bn, min_k=6, max_window=80)
            cut = count_nonws_prefix(c["text"], ov) if ov else 0
            cur["text"] = cur["text"] + c["text"][cut:]
            cur["norm"] = norm_text(cur["text"])
            cur["members"] = sorted(cur["members"] + c["members"])
            cur["t_last"] = max(cur["t_last"], c["t_last"])
        else:
            stitched.append(cur)
            cur = c
    if cur is not None:
        stitched.append(cur)
    return stitched


def ends_open(t):
    t = t.rstrip()
    return bool(t) and t[-1] not in "。！？!?…”’）)】》~～—"


def starts_header(t):
    non_empty = [x.strip() for x in t.split("\n") if x.strip()]
    if not non_empty:
        return False
    first = non_empty[0].lstrip("*#•· ")
    if re.match(r"^20\d{2}[-年]\d{1,2}[-月]\d{1,2}", first[:20]):
        return True
    return bool(len(first) <= 24 and "\n\n" in t[:120])


def detect_topics(text):
    return [
        key
        for key, regs in TOPIC_RES.items()
        if sum(1 for r in regs if r.search(text)) >= 1
    ]


def detect_companies(text):
    return [name for name, r in COMPANY_RES if r.search(text)]


XQ_DT_RE = re.compile(r"(20\d{2}-\d{1,2}-\d{1,2}\s+\d{1,2}:\d{2})(?!:\d{2})")
LOCATION_TAIL_RE = re.compile(
    r"^\s*[·•]?\s*(?:江苏|广东|浙江|美国|北京|上海|四川|山东|湖北|湖南|福建|辽宁|河南|河北|安徽|陕西|重庆|天津|香港|新加坡|日本|加拿大|澳大利亚)(?:\s|$|·|•)"
)


def detect_xueqiu_author(raw_text):
    lines = [l.strip() for l in raw_text.split("\n") if l.strip()]
    for i, l in enumerate(lines):
        m = XQ_DT_RE.search(l)
        if not m:
            continue
        tail = l[m.end():m.end() + 40]
        is_xq_style = bool(
            re.match(r"^\s*[·•]", tail)
            or LOCATION_TAIL_RE.match(tail)
            or "雪球" in tail
        )
        if not is_xq_style:
            continue
        before = re.sub(r"修改于|发布于", "", l[:m.start()]).strip(" *·•>#")
        cand = before
        if not cand:
            for j in range(i - 1, max(-1, i - 4), -1):
                prev = lines[j].strip(" *·•>#")
                if prev in ("关注", "正文"):
                    continue
                cand = prev
                break
        cand = re.sub(r"```[a-zA-Z]*", "", cand).strip()
        cand = re.sub(r"^[^@一-龥A-Za-z0-9]+", "", cand)
        cand = re.sub(r"\s*关注$", "", cand).strip()
        if not cand or len(cand) > 24 or re.search(r"[，。：；！？、（）()]", cand):
            continue
        if cand.startswith("@"):
            cand = cand[1:]
        return cand
    return None


def classify_entry(text, raw_text=""):
    raw_text = raw_text or text

    if re.search(r"莫尼什[\s*]*[：:]", text) or re.search(r"索尼娅[\s*]*[：:]", text):
        return {
            "author": "莫尼什·帕伯莱等（访谈整理）",
            "attribution": "third-party",
            "category": "qa",
        }

    if re.search(r"常老师[\s*]*[：:]", text):
        return {
            "author": "待考（常老师/学生问答）",
            "attribution": "uncertain",
            "category": "qa",
        }

    xq_author = detect_xueqiu_author(raw_text)
    if xq_author:
        if xq_author == "散户乙":
            return {"author": "散户乙", "attribution": "self", "category": "post"}
        if xq_author in KNOWN_XUEQIU_AUTHORS:
            author_name, attr = KNOWN_XUEQIU_AUTHORS[xq_author]
            return {"author": author_name, "attribution": attr, "category": "post"}
        return {
            "author": f"{xq_author}（雪球帖署名，归属待核）",
            "attribution": "uncertain",
            "category": "post",
        }

    duan_hits = len(re.findall(r"大道无形我有型", text))
    if re.search(r"大道无形我有型[\s\S]{0,40}(?:雪球十年知己|\d+小时前|回复@)", text) or (
        duan_hits >= 2 and "雪球" in text
    ) or "大道无形我有型作者" in text:
        return {
            "author": "段永平（大道无形我有型）",
            "attribution": "third-party",
            "category": "post",
        }

    if "披着虎皮的猪作者" in text or "披着虎皮的猪帖子" in text:
        return {
            "author": "披着虎皮的猪（雪球用户）",
            "attribution": "third-party",
            "category": "post",
        }

    group_names = ["通達侯", "善养浩然", "老猪", "风飘絮"]
    group_hit_count = sum(1 for g in group_names if g in text)
    if "价值投资读书会" in text or group_hit_count >= 2:
        return {
            "author": "多人（群聊记录，含通達侯等）",
            "attribution": "mixed",
            "category": "group-chat",
        }

    speakers = [
        m.group(1)
        for m in SPEAKER_RE.finditer(text)
        if m.group(1) not in SPEAKER_STOPWORDS and not m.group(1).endswith(SPEAKER_END_BAD)
    ]
    uniq_speakers = set(speakers)

    is_qa = bool(re.search(r"(?m)^[\s*>]*答[\s*]*[：:]", text) or re.search(r"问[\s*]*[：:]", text))
    other_speakers = {s for s in uniq_speakers if s != "散户乙"}
    if is_qa or len(other_speakers) >= 2 or (other_speakers and len(speakers) >= 2 and len(text) < 600):
        return {
            "author": "对话/问答整理（含他人发言，见正文）",
            "attribution": "mixed",
            "category": "qa" if is_qa else "note",
        }

    if re.search(r"20\d{2}-\d{1,2}-\d{1,2}\s+\d{1,2}:\d{2}", text[:600]) or "回复@" in text or re.search(r"^\s*@", raw_text):
        return {"author": "散户乙", "attribution": "self", "category": "post"}

    oral_score = sum(len(re.findall(p, text)) for p in ORAL_PATTERNS)
    if oral_score >= 3:
        return {"author": "散户乙", "attribution": "self", "category": "voice-transcript"}

    return {"author": "散户乙", "attribution": "self", "category": "note"}


def extract_date(text, fallback_date):
    m = re.search(r"(20\d{2})-(\d{1,2})-(\d{1,2})\s+\d{1,2}:\d{2}\s*[·•]?", text[:400])
    if m:
        y, mo, d = map(int, m.groups())
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}", "post"

    for line in text.split("\n")[:15]:
        s = line.strip().lstrip("*#•·").strip()
        dm = re.match(r"^(?:(20\d{2})年(\d{1,2})月(\d{1,2})日|(20\d{2})-(\d{1,2})-(\d{1,2}))(?!\s*[,，、])(?:\s|$|[^\d])", s)
        if dm:
            y, mo, d = (int(g) for g in dm.groups() if g is not None)
            if 2000 <= y <= 2026 and 1 <= mo <= 12 and 1 <= d <= 31:
                return f"{y:04d}-{mo:02d}-{d:02d}", "title"
        dm2 = re.search(r"(?:最新发言|发言|整理)\s*(20\d{2})年(\d{1,2})月(\d{1,2})日", s)
        if dm2:
            y, mo, d = map(int, dm2.groups())
            if 1 <= mo <= 12 and 1 <= d <= 31:
                return f"{y:04d}-{mo:02d}-{d:02d}", "title"

    return fallback_date, "screenshot"


TITLE_SKIP_LINES = {
    "正文", "标题", "全文", "关注", "转发", "评论", "原创", "价值", "散户乙", "散户乙：",
    "大道无形我有型", "醉眼看人間", "醉眼看人间", "披着虎皮的猪", "公子是长安", "老吳酿股",
    "帖子", "投资决策需建立在独立思考之上。",
}


def clean_title_lead(s):
    s = s.strip().lstrip("#").replace("`", "").replace("|", "｜").strip()
    # 整行是“昵称 + 日期时间 + 地区”的帖头则跳过
    if re.search(r"20\d{2}-\d{1,2}-\d{1,2}\s+\d{1,2}:\d{2}", s[:40]):
        after = re.split(r"20\d{2}-\d{1,2}-\d{1,2}\s+\d{1,2}:\d{2}", s, maxsplit=1)[1]
        if re.fullmatch(r"\s*(?:修改于)?\s*[·•]?\s*[一-龥·•\s]{0,20}", after) and not re.search(r"[，。！？]", s):
            return ""
    s = re.sub(r"^(?:修改于\s*)?20\d{2}[-年.]\d{1,2}[-月.]\d{1,2}日?\s*\d{1,2}:\d{2}\s*(?:[·•]\s*[一-龥]{1,4}(?:\s*[·•]\s*雪球[^ ]*)?|(?:江苏|广东|浙江|美国|北京|上海))?\s*", "", s)
    s = re.sub(r"^(?:20\d{2}年\d{1,2}月\d{1,2}日|20\d{2}-\d{1,2}-\d{1,2})\s*", "", s)
    s = re.sub(r"^(?:修改于|发布于)\s*\d+[^ ]*\s*", "", s)
    s = re.sub(r"^(?:\*\*)?(?:大道无形我有型|醉眼看人間|醉眼看人间|披着虎皮的猪|觉寤)(?:\*\*)?\s*(?:[：:]\s*)?", "", s)
    s = re.sub(r"^[,，\s]*(?:\d+\s*)?(?:\d+\s*(?:小时|分钟)前|昨天\s*\d{1,2}:\d{2}|\d{1,2}:\d{2})\s*", "", s)
    s = re.sub(r"^(?:，\s*)?(?:昨天|今天)\s*\d{1,2}:\d{2}\s*", "", s)
    s = re.sub(r"^散户乙\s*[：:]\s*", "", s)
    return s.strip("* ").strip()


def make_title(text, date):
    lines = [l.strip().lstrip("#").strip() for l in text.split("\n") if l.strip()]
    first = ""
    for l in lines:
        s = clean_title_lead(l)
        if not s or s in TITLE_SKIP_LINES or re.fullmatch(r"[\d\s:：.·•-]+", s):
            continue
        if re.fullmatch(r"[-\d]{2,10}\s*\d{1,2}:\d{2}\s*[·•]?\s*[一-龥]{0,4}", s):
            continue
        if re.fullmatch(r"[^，。\s]{1,8}[：:]", s):
            continue
        if len(s) <= 14 and ("⋯" in s or "…" in s) and not s.endswith("。"):
            continue
        first = s
        break
    if not first:
        first = f"无题片段（{date}）"

    plain = re.sub(r"\*+", "", first).strip()
    if len(plain) <= 36 and ("。" not in plain or plain.endswith("。")):
        title = plain.rstrip("。")
    else:
        cut = re.split(r"[。！？\n]", plain, maxsplit=1)[0].strip()
        title = cut if 8 <= len(cut) <= 36 else plain[:24] + "…"
    title = title.replace('"', "'")
    return title or f"无题片段（{date}）"


def body_char_count(body):
    no_comments = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    return len(norm_text(no_comments))


def verify_no_loss(blocks, merged):
    corpus_norm = norm_text("".join(c["text"] for c in merged))
    uncovered = []
    for i, b in enumerate(blocks):
        bn = b["norm"]
        if not bn:
            continue
        positions = list(range(0, max(1, len(bn) - 11), 5))
        hits = sum(1 for p in positions if bn[p:p + 12] in corpus_norm)
        ratio = hits / max(1, len(positions))
        if ratio < 0.98:
            uncovered.append((i, round(ratio, 3), b["clean"][:40]))
    return uncovered


def clean_body_text(it):
    return re.sub(r"<!--.*?-->", "", it["body"], flags=re.S).strip()


def compute_related(entries):
    """为条目计算近重复/片段重叠双向链接（只写 related 字段，不合并或删改正文）。"""
    norms = [norm_text(clean_body_text(e)) for e in entries]
    shingles = [
        set(t[i:i + 5] for i in range(max(1, len(t) - 4))) if t else set()
        for t in norms
    ]
    inv = collections.defaultdict(set)
    for i, sh in enumerate(shingles):
        for s in sh:
            inv[s].add(i)

    pair_hits = collections.Counter()
    for ids in inv.values():
        if 2 <= len(ids) <= 80:
            ids = sorted(ids)
            for a in range(len(ids)):
                for b in range(a + 1, len(ids)):
                    pair_hits[(ids[a], ids[b])] += 1

    scores = collections.defaultdict(list)
    for (i, j) in pair_hits:
        s, l = (i, j) if len(norms[i]) <= len(norms[j]) else (j, i)
        if len(norms[s]) < 60:
            continue
        denom = max(1, min(len(shingles[i]), len(shingles[j])))
        cont = len(shingles[s] & shingles[l]) / denom
        if cont < 0.5:
            continue
        sm = difflib.SequenceMatcher(None, norms[l], norms[s], autojunk=False)
        bm = [b for b in sm.get_matching_blocks() if b.size > 0]
        if not bm:
            continue
        cov = sum(b.size for b in bm) / len(norms[s])
        span_l = bm[-1].a + bm[-1].size - bm[0].a
        if cov >= 0.55 and span_l <= 1.6 * len(norms[s]) + 80:
            scores[i].append((cont, j))
            scores[j].append((cont, i))

    for i, e in enumerate(entries):
        eid = e["meta"].get("id")
        if not eid:
            e["meta"].pop("related", None)
            continue
        best_by_target = {}
        for sc, j in scores.get(i, []):
            oid = entries[j]["meta"].get("id")
            if not oid or oid == eid:
                continue
            best_by_target[oid] = max(best_by_target.get(oid, 0), sc)
        ordered = sorted(best_by_target.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
        rel_ids = sorted(oid for oid, _ in ordered)
        if rel_ids:
            e["meta"]["related"] = rel_ids
        else:
            e["meta"].pop("related", None)


def ingest(raw_path):
    raw = Path(raw_path).read_text(encoding="utf-8")
    return ingest_text(raw)


def ingest_text(raw):
    blocks = parse_blocks(raw)
    merged = merge_blocks(blocks)
    uncovered = verify_no_loss(blocks, merged)
    if uncovered:
        raise RuntimeError(f"拼接完整性校验未通过: {uncovered[:5]}")

    items = []
    for c in merged:
        text = c["text"].strip()
        member_blocks = [blocks[m] for m in sorted(c["members"], key=lambda m: blocks[m]["ts"])]
        t_first = member_blocks[0]["ts"]
        t_last = member_blocks[-1]["ts"]
        date, date_source = extract_date(text, t_first[:10])
        raw_joined = "\n".join("\n".join(blocks[m]["lines"]) for m in sorted(c["members"]))
        cls = classify_entry(text, raw_joined)
        source_files = []
        for b in member_blocks:
            for fn in b["files"]:
                if fn not in source_files:
                    source_files.append(fn)
        body = text + f"\n\n<!-- source: sanhuyi.md | blocks: {len(c['members'])} | proofread: false -->\n"
        meta = {
            "title": make_title(text, date),
            "author": cls["author"],
            "attribution": cls["attribution"],
            "date": date,
            "date_source": date_source,
            "recorded_at": t_first,
            "year": int(date[:4]),
            "category": cls["category"],
            "topics": detect_topics(text),
            "companies": detect_companies(text),
            "source_block_count": len(c["members"]),
            "source_files": source_files,
            "char_count": body_char_count(body),
            "proofread": False,
        }
        if t_last != t_first:
            meta["recorded_until"] = t_last
        items.append({
            "meta": meta,
            "body": body,
            "min_idx": min(c["members"]),
            "members": sorted(c["members"]),
        })

    items.sort(key=lambda it: (it["meta"]["date"], it["meta"]["recorded_at"], it["min_idx"]))
    date_seq = collections.Counter()
    for idx, it in enumerate(items, start=1):
        d = it["meta"]["date"]
        date_seq[d] += 1
        it["meta"]["id"] = f"SHY-{idx:04d}"
        year_dir = d[:4]
        it["file"] = f"entries/{year_dir}/{d}-{date_seq[d]:02d}.md"
    return items


def load_entries_from_disk():
    entries = []
    for path in sorted((ROOT / "entries").glob("**/*.md")):
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(text)
        entries.append({"path": path, "text": text, "meta": meta, "body": body, "file": rel})
    compute_related(entries)
    for e in entries:
        e["meta"]["char_count"] = body_char_count(e["body"])
        order = FM_ORDER + [k for k in e["meta"] if k not in FM_ORDER]
        new_text = dump_frontmatter(e["meta"], order) + "\n\n" + e["body"].lstrip("\n")
        if new_text != e["text"]:
            e["path"].write_text(new_text, encoding="utf-8")
        e.pop("path", None)
        e.pop("text", None)
    entries.sort(key=lambda e: (e["meta"]["date"], e["meta"].get("id", "")))
    return entries


def write_indexes(entries):
    total_chars = sum(e["meta"]["char_count"] for e in entries)
    by_attr = collections.Counter(e["meta"]["attribution"] for e in entries)
    by_ds = collections.Counter(e["meta"]["date_source"] for e in entries)

    cat = [
        "# CATALOG · 时间索引",
        "",
        "本文件由 `python3 scripts/build.py` 自动生成，请勿手改。",
        "",
        f"- 条目总数：**{len(entries)}**",
        f"- 非空白字符总数：**{total_chars:,}**",
        f"- 日期跨度：{min(e['meta']['date'] for e in entries)} ~ {max(e['meta']['date'] for e in entries)}",
        f"- 归属分布：" + "；".join(f"{ATTRIBUTION_LABELS.get(k, k)} {v}" for k, v in sorted(by_attr.items())),
        f"- 日期依据：" + "；".join(f"{DATE_SOURCE_LABELS.get(k, k)} {v}" for k, v in sorted(by_ds.items())),
        "",
        "> 说明：`日期` 列优先取原帖时间戳或文首标注日期；`date_source` 为 `screenshot` 的条目，日期仅为其截图记录时间，实际发言可能更早。完整截图时间见各文件 frontmatter 的 `recorded_at`。",
        "",
    ]
    by_year = collections.defaultdict(list)
    for e in entries:
        by_year[e["meta"]["date"][:4]].append(e)
    for year in sorted(by_year.keys()):
        cat.append(f"## {year} 年（{len(by_year[year])} 篇）")
        cat.append("")
        cat.append("| 日期 | 编号 | 标题 | 归属/作者 | 企业 | 字数 |")
        cat.append("| --- | --- | --- | --- | --- | ---: |")
        for e in by_year[year]:
            m = e["meta"]
            title_cell = m["title"].replace("|", "｜")
            author_cell = ("散户乙" if m["attribution"] == "self" else m["author"]).replace("|", "｜")
            comps = "、".join(m.get("companies", [])[:3]).replace("|", "｜")
            cat.append(f"| {m['date']} | {m.get('id', '')} | [{title_cell}]({e['file']}) | {author_cell} | {comps} | {m['char_count']} |")
        cat.append("")
    (ROOT / "CATALOG.md").write_text("\n".join(cat) + "\n", encoding="utf-8")

    catalog_json = {
        "schema_version": 1,
        "project": "sanhuyi-archive",
        "description": "散户乙投资思想档案结构化索引。原文见 entries 中各 Markdown 文件的 file 路径。",
        "entry_count": len(entries),
        "total_char_count": total_chars,
        "attribution_labels": ATTRIBUTION_LABELS,
        "date_source_labels": DATE_SOURCE_LABELS,
        "taxonomy": TAXONOMY,
        "company_registry": [
            {"name": c["name"], "codes": c["codes"], "aliases": c["aliases"]}
            for c in COMPANY_REGISTRY
        ],
        "entries": [
            {**e["meta"], "file": e["file"]}
            for e in entries
        ],
    }
    (ROOT / "CATALOG.json").write_text(
        json.dumps(catalog_json, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    tp = [
        "# TOPICS · 思想主题索引",
        "",
        "本文件由 `python3 scripts/build.py` 自动生成。一篇原文可同时出现在多个主题下，原文仅在 `entries/` 保存一份。",
        "",
        "## 主题总览",
        "",
        "| 一级主题 | 二级主题及条目数 |",
        "| --- | --- |",
    ]
    topic_map = {key: [] for key in TOPIC_RES}
    untagged = []
    for e in entries:
        tps = e["meta"].get("topics", [])
        matched = False
        for t in tps:
            if t in topic_map:
                topic_map[t].append(e)
                matched = True
        if not matched:
            untagged.append(e)
    for t1, subs in TAXONOMY.items():
        cell = "、".join(f"{t2}（{len(topic_map[f'{t1}/{t2}'])}）" for t2 in subs)
        tp.append(f"| {t1} | {cell} |")
    tp.append("")

    for t1, subs in TAXONOMY.items():
        tp.append(f"## {t1}")
        tp.append("")
        for t2 in subs:
            key = f"{t1}/{t2}"
            lst = topic_map[key]
            tp.append(f"### {t1} · {t2}（{len(lst)}）")
            tp.append("")
            for e in lst:
                m = e["meta"]
                flag = "" if m["attribution"] == "self" else f"（{m['author']}）"
                tp.append(f"- `{m['date']}` [{m['title']}]({e['file']}){flag}")
            tp.append("")

    tp.append(f"## 待分类（{len(untagged)}）")
    tp.append("")
    tp.append("以下条目未命中当前主题关键词规则，或属于第三方/待考内容，留待人工补充主题。")
    tp.append("")
    for e in untagged:
        m = e["meta"]
        tp.append(f"- `{m['date']}` [{m['title']}]({e['file']})（{m['author']}）")
    tp.append("")
    (ROOT / "TOPICS.md").write_text("\n".join(tp), encoding="utf-8")

    comp = [
        "# COMPANIES · 企业索引",
        "",
        "本文件由 `python3 scripts/build.py` 自动生成。企业标签基于原文关键词匹配（如“老窖”对应泸州老窖），可能存在少量 OCR 同音误识别（如“升华”指神华）未完全覆盖。",
        "",
        "| 企业 | 股票代码 | 匹配条目数 | 检索词说明 |",
        "| --- | --- | ---: | --- |",
    ]
    comp_map = {c["name"]: [] for c in COMPANY_REGISTRY}
    for e in entries:
        for name in e["meta"].get("companies", []):
            if name in comp_map:
                comp_map[name].append(e)
    for c in COMPANY_REGISTRY:
        comp.append(f"| [{c['name']}](#{c['name']}) | {c['codes']} | {len(comp_map[c['name']])} | {c['aliases']} |")
    comp.append("")
    for c in COMPANY_REGISTRY:
        lst = comp_map[c["name"]]
        comp.append(f"## {c['name']}")
        comp.append("")
        comp.append(f"- 股票代码：{c['codes']}")
        comp.append(f"- 匹配条目数：{len(lst)}")
        comp.append("")
        for e in lst:
            m = e["meta"]
            flag = "" if m["attribution"] == "self" else f"（{m['author']}）"
            comp.append(f"- `{m['date']}` [{m['title']}]({e['file']}){flag}")
        comp.append("")
    (ROOT / "COMPANIES.md").write_text("\n".join(comp), encoding="utf-8")


def write_entry_files(items, rebuild=False):
    written = 0
    for it in items:
        p = ROOT / it["file"]
        if p.exists() and not rebuild:
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        meta = {k: it["meta"].get(k) for k in FM_ORDER if k in it["meta"] and it["meta"][k] is not None}
        content = dump_frontmatter(meta, FM_ORDER) + "\n\n" + it["body"]
        p.write_text(content, encoding="utf-8")
        written += 1
    return written


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="sanhuyi.md", help="原始拼接稿路径（相对仓库根目录或绝对路径）")
    parser.add_argument("--rebuild-entries", action="store_true", help="强制用原始稿重新生成并覆盖对应条目（覆盖对应文件的手工修改）")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.is_absolute():
        input_path = ROOT / input_path

    has_entries = any((ROOT / "entries").glob("**/*.md"))
    if args.rebuild_entries or not has_entries:
        items = ingest(input_path)
        written = write_entry_files(items, rebuild=args.rebuild_entries)
        entries = load_entries_from_disk()
        write_indexes(entries)
        by_attr = collections.Counter(e["meta"]["attribution"] for e in entries)
        by_ds = collections.Counter(e["meta"]["date_source"] for e in entries)
        print(f"从原始稿识别 {len(items)} 篇，本次写入 {written} 篇；无损拼接校验通过。")
        print(f"当前索引条目总数: {len(entries)}；归属分布: {dict(by_attr)}；日期依据: {dict(by_ds)}")
    else:
        entries = load_entries_from_disk()
        write_indexes(entries)
        print(f"已按现有 entries/ 重建四份索引，共 {len(entries)} 篇（未改动条目正文）。")


if __name__ == "__main__":
    main()
