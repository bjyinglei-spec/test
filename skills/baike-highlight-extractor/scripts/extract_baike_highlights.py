#!/usr/bin/env python3
import argparse
import html
import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

TYPE_ORDER = [
    "摘要",
    "猎奇/冷知识",
    "特征/核心内容",
    "与用户强相关",
    "未解之谜",
]

KEYWORDS: Dict[str, List[str]] = {
    "摘要": ["摘要", "简介", "概述", "基本信息", "定义", "统称", "是对"],
    "猎奇/冷知识": ["比例", "罕见", "冷知识", "惊人", "竟然", "传说", "首次", "仅", "独特", "趣闻"],
    "特征/核心内容": ["特征", "核心", "原理", "结构", "分类", "形态", "习性", "机制", "作用", "关键"],
    "与用户强相关": ["日常", "家庭", "季节", "春", "夏", "秋", "冬", "中国", "美国", "饮食", "健康", "养护", "生活", "工作", "城市", "天气"],
    "未解之谜": ["未解", "争议", "尚无定论", "仍然", "有待", "猜测", "未来", "待研究", "原因不明", "谜"],
}

STOP_PREFIX = re.compile(r"^(摘要[:：]?|据统计数据显示|统计数据显示|研究显示|研究发现|资料显示|通常认为|一般认为|事实上|实际上)")
SENT_SPLIT = re.compile(r"(?<=[。！？；!?;])\s*")
NUMBER_HINT = re.compile(r"(\d+(?:\.\d+)?%|\d+[:：]\d+|\d+(?:\.\d+)?倍|\d+年|\d+个)")
MD_IMAGE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
DATE_HINT = re.compile(r"(19|20)\d{2}[-/年]\d{1,2}[-/月]\d{1,2}")
REF_HINT = re.compile(r"\[\d+\]|doi|ISBN|参考资料|参考文献|外部链接|来源[:：]|http[s]?://", re.IGNORECASE)
BAD_TITLE_ENDINGS = ("的", "了", "和", "与", "及", "属", "属于", "为", "在", "对", "由", "是", "其", "该", "后")
NOISY_TITLE_PREFIX = re.compile(r"^(这点和你最相关[:：]\s*|未解[:：]\s*|摘要[:：]\s*)")
CAUSE_HINT = re.compile(r"(因为|由于|导致|因此|使得|机制|原理|决定|影响|触发)")
COMPARE_HINT = re.compile(r"(高于|低于|超过|不足|唯一|首次|仅|多于|少于)")
QUESTION_HINT = re.compile(r"(为何|为什么|如何|怎么|是否|何时|谁|哪)")
CARD_NOISE_HINT = re.compile(r"^(卡片示例|卡片\s*\d+|●?图片[:：]|●?标题[:：]|●?内容来源[:：]|●?【内容来源】[:：])")
SOURCE_LINE_HINT = re.compile(r"^●?【?内容来源】?[:：]\s*(.+)$")
CONTENT_LINE_HINT = re.compile(r"^●?内容[:：]\s*(.+)$")
GENERIC_TITLE_WORDS = ("核心速览", "全局介绍", "关键分类", "关键机制", "背后的机制", "日常饲养重点", "关键比例")
SECTION_HEADING_HINT = re.compile(r"^[一二三四五六七八九十]+、.+知识卡片提取$")
IMPACT_HINT = re.compile(r"(作案|致|死亡|死伤|受伤|爆炸|坠毁|失联|遇难|被捕|破产|塌方|事故)")
TIME_RANGE_TITLE_HINT = re.compile(r"^(从)?\d{4}年[^，。；;]{0,14}(至|到)\d{4}年")
YEAR_ONLY_HINT = re.compile(r"^\d{4}年(?:\d{1,2}月)?$")
ENTITY_YEAR_ONLY_HINT = re.compile(r"^[\u4e00-\u9fffA-Za-z·]{2,16}\d{4}年(?:\d{1,2}月)?$")
AGE_EVENT_HINT = re.compile(r"(\d{1,2}岁[^，。；;]{0,16}(?:参加|进入|加入|出道|成名|主演|获奖|创业|创立|发布|上线))")
YEAR_EVENT_HINT = re.compile(r"(\d{4}年(?:\d{1,2}月)?[^，。；;]{0,24}(?:参加|进入|加入|出道|成名|主演|获奖|创业|创立|发布|上线|公演|走红))")
FRAGMENT_START_HINT = re.compile(r"^(且|并|并且|而|但|但是|不过|因此|从而|所以|其中|则|又|同时|随后|然后|形成|特别是)")
INCOMPLETE_END_HINT = re.compile(r"(的|和|与|及|或|且|而|并|在|中|于|由|为|至|到)$")

DEFAULT_STRATEGY = {
    "title": {
        "max_len": 20,
        "preferred_min_len": 8,
        "preferred_max_len": 16,
        "prefix_repeat_limit": 2,
        "summary_title_templates": ["{entity}：核心速览", "{entity}：全局介绍"],
    },
    "selection": {
        "type_cap": {"摘要": 1, "猎奇/冷知识": 3, "特征/核心内容": 4, "与用户强相关": 3, "未解之谜": 2},
        "allow_same_paragraph_in_backfill": True,
    },
    "scoring": {
        "catalog_boost": {
            "摘要": ["摘要", "简介", "概述", "基本信息", "开篇", "定义", "词条"],
            "猎奇/冷知识": ["趣闻", "纪录", "冷知识", "首次", "奥秘", "数据"],
            "特征/核心内容": ["特征", "形态", "习性", "分类", "原理", "机制", "核心", "技能", "玩法"],
            "与用户强相关": ["交通", "饮食", "健康", "生活", "指南", "旅游", "使用", "注意事项"],
            "未解之谜": ["争议", "未解", "谜", "有待", "未来", "推测"],
        },
    },
}


def deep_merge(base: dict, incoming: dict) -> dict:
    out = dict(base)
    for k, v in incoming.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_strategy_config(path: Optional[str]) -> dict:
    if path:
        cfg_path = Path(path).expanduser().resolve()
    else:
        cfg_path = Path(__file__).resolve().parents[1] / "references" / "highlight_strategy.json"
    if not cfg_path.exists():
        return DEFAULT_STRATEGY
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return DEFAULT_STRATEGY
        return deep_merge(DEFAULT_STRATEGY, raw)
    except Exception:
        return DEFAULT_STRATEGY


STRATEGY = DEFAULT_STRATEGY


def clean_inline(text: str) -> str:
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\*([^*]+)\*", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", text)
    text = re.sub(r"^>+\s*", "", text)
    text = re.sub(r"^(?:[\-\*]\s+|\d+[\.\)]\s+)", "", text)
    text = re.sub(r"\[\d+\]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def is_reference_like(paragraph: str, catalog: str) -> bool:
    if any(k in catalog for k in ["参考资料", "参考文献", "外部链接", "来源"]):
        return True
    hit = 0
    hit += len(re.findall(r"\[\d+\]", paragraph))
    if DATE_HINT.search(paragraph):
        hit += 1
    if REF_HINT.search(paragraph):
        hit += 2
    if len(re.findall(r"http[s]?://", paragraph, flags=re.IGNORECASE)) >= 1:
        hit += 2
    return hit >= 3


def parse_markdown(md_text: str, fallback_name: str) -> Tuple[str, Optional[str], List[Dict[str, str]]]:
    lines = md_text.splitlines()
    heading_stack: Dict[int, str] = {}
    title = fallback_name
    cover_image = None

    first_img = MD_IMAGE.search(md_text)
    if first_img:
        cover_image = first_img.group(1).strip()

    blocks: List[Dict[str, str]] = []
    buf: List[str] = []

    last_block_idx: Optional[int] = None

    def normalize_catalog(raw: str) -> str:
        x = clean_inline(raw).strip(" -—–>：:")
        x = x.replace(" / ", "_").replace("/", "_")
        x = re.sub(r"\s*-\s*", "_", x)
        x = re.sub(r"\s+", "", x)
        return x or "未分类"

    def append_block(paragraph: str, catalog: str) -> None:
        nonlocal last_block_idx
        if len(paragraph) < 12:
            return
        if is_reference_like(paragraph, catalog):
            return
        blocks.append({"paragraph": paragraph, "catalog": catalog})
        last_block_idx = len(blocks) - 1

    def flush_buf() -> None:
        if not buf:
            return
        raw = " ".join(buf).strip()
        buf.clear()
        if not raw:
            return
        if raw.startswith("|") and raw.endswith("|"):
            return
        paragraph = clean_inline(raw)
        if CARD_NOISE_HINT.search(paragraph):
            return
        h2 = heading_stack.get(2, "")
        h3 = heading_stack.get(3, "")
        catalog_parts = [p for p in [h2, h3] if p]
        catalog = "_".join(catalog_parts) if catalog_parts else "未分类"
        append_block(paragraph, catalog)

    for line in lines:
        stripped = line.strip()
        if not stripped:
            flush_buf()
            continue
        if stripped.startswith("---"):
            flush_buf()
            continue
        section_m = re.match(r"^[一二三四五六七八九十]+、\s*([^\s（(]+).+知识卡片提取$", stripped)
        if section_m:
            flush_buf()
            heading_stack[2] = clean_inline(section_m.group(1))
            for k in list(heading_stack.keys()):
                if k > 2:
                    del heading_stack[k]
            continue
        source_m = SOURCE_LINE_HINT.match(stripped)
        if source_m:
            flush_buf()
            if last_block_idx is not None:
                blocks[last_block_idx]["catalog"] = normalize_catalog(source_m.group(1))
            continue
        content_m = CONTENT_LINE_HINT.match(stripped)
        if content_m:
            flush_buf()
            h2 = heading_stack.get(2, "")
            h3 = heading_stack.get(3, "")
            catalog_parts = [p for p in [h2, h3] if p]
            catalog = "_".join(catalog_parts) if catalog_parts else "未分类"
            append_block(clean_inline(content_m.group(1)), catalog)
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            flush_buf()
            level = len(m.group(1))
            head_text = clean_inline(m.group(2))
            heading_stack[level] = head_text
            for k in list(heading_stack.keys()):
                if k > level:
                    del heading_stack[k]
            if level == 1 and head_text:
                title = re.sub(r"\s*\([^)]*\)\s*", "", head_text).strip()
            continue
        if stripped.startswith("|") and stripped.endswith("|"):
            continue
        if CARD_NOISE_HINT.match(stripped):
            flush_buf()
            continue
        buf.append(stripped)

    flush_buf()
    return title, cover_image, blocks


def split_sentences(paragraph: str) -> List[str]:
    parts = [p.strip() for p in SENT_SPLIT.split(paragraph) if p.strip()]
    out = []
    for s in parts:
        s = s.strip("。；; ")
        if CARD_NOISE_HINT.match(s):
            continue
        if SECTION_HEADING_HINT.match(s):
            continue
        if SOURCE_LINE_HINT.match(s):
            continue
        if "【内容来源】" in s:
            continue
        if is_reference_like(s, ""):
            continue
        if len(s) >= 10:
            out.append(s)
    return out


def score_type(sentence: str, paragraph: str, catalog: str, idx: int) -> Dict[str, int]:
    text = f"{sentence} {paragraph} {catalog}"
    score = {k: 0 for k in TYPE_ORDER}
    for tag_type, words in KEYWORDS.items():
        for w in words:
            if w in text:
                score[tag_type] += 2
    if NUMBER_HINT.search(sentence):
        score["猎奇/冷知识"] += 2
    if "?" in sentence or "？" in sentence:
        score["未解之谜"] += 2
    if idx < 3:
        score["摘要"] += 2
    if any(k in catalog for k in ["摘要", "简介", "概述", "基本信息"]):
        score["摘要"] += 3
    if any(k in catalog for k in ["特征", "形态", "习性", "分类", "原理"]):
        score["特征/核心内容"] += 2
    if any(k in catalog for k in ["争议", "未解", "谜", "未来"]):
        score["未解之谜"] += 3
    for tag_type, words in STRATEGY["scoring"]["catalog_boost"].items():
        if any(w in catalog for w in words):
            score[tag_type] += 2
    if CAUSE_HINT.search(sentence):
        score["特征/核心内容"] += 2
    if COMPARE_HINT.search(sentence):
        score["猎奇/冷知识"] += 2
    if QUESTION_HINT.search(sentence):
        score["未解之谜"] += 1
    return score


def concise_summary(sentence: str) -> str:
    s = STOP_PREFIX.sub("", sentence).strip("，,。 ")
    s = re.sub(r"（[^）]*）", "", s)
    if "，" in s and len(s) > 34:
        s = s.split("，")[0]
    return s[:36].strip()


def normalize_text(text: str) -> str:
    text = re.sub(r"[^\w\u4e00-\u9fff]+", "", text)
    return text.lower().strip()


def too_similar(a: str, b: str) -> bool:
    na = normalize_text(a)
    nb = normalize_text(b)
    if not na or not nb:
        return False
    if len(na) >= 8 and len(nb) >= 8 and (na in nb or nb in na):
        return True
    sa, sb = set(na), set(nb)
    overlap = len(sa & sb) / max(1, len(sa | sb))
    return overlap >= 0.82


def limit_chars(text: str, n: int = 12) -> str:
    raw = re.sub(r"[，,。；;：:！!？?\s]+$", "", text.strip())
    return raw[:n]


def normalize_title(title: str) -> str:
    t = clean_inline(title)
    t = NOISY_TITLE_PREFIX.sub("", t)
    t = re.sub(r"\[[^\]]*\]", "", t).strip()
    t = re.sub(r"[（(][^）)]*$", "", t).strip()
    t = re.sub(r"\s*[—-]{1,2}\s*$", "", t).strip()
    t = re.sub(r"[，,。；;：:！!？?\s]+$", "", t).strip()
    if any(t.endswith(x) for x in BAD_TITLE_ENDINGS):
        t = re.sub(r"[的了和与及属为在对由是其该]+$", "", t).strip()
    return t


def safe_shorten_title(title: str, max_len: int = 24) -> str:
    t = normalize_title(title)
    if len(t) <= max_len:
        return t
    segs = [normalize_title(p) for p in re.split(r"[，,；;。!?！？]", t) if normalize_title(p)]
    for s in segs:
        if 6 <= len(s) <= max_len:
            return s
    cut = t[:max_len]
    cut = normalize_title(cut)
    if any(cut.endswith(x) for x in BAD_TITLE_ENDINGS):
        cut = re.sub(r"[的了和与及属为在对由是其该]+$", "", cut).strip()
    return cut


def complete_clause(base: str) -> str:
    parts = [p.strip() for p in re.split(r"[，,；;。!?！？]", base) if p.strip()]
    if not parts:
        return normalize_title(base)
    first = parts[0]
    if len(first) < 8 and len(parts) > 1:
        first = first + "，" + parts[1]
    if any(first.endswith(x) for x in BAD_TITLE_ENDINGS) and len(parts) > 1:
        first = first + "，" + parts[1]
    return normalize_title(first)


def ratio_to_percent_text(sentence: str) -> Optional[str]:
    pairs = re.findall(r"(\d+)\s*[:：]\s*(\d+)", sentence)
    if not pairs:
        return None
    values = []
    for a, b in pairs:
        x, y = int(a), int(b)
        if x <= 0 or y <= 0:
            continue
        values.append(round((x / (x + y)) * 100))
    if not values:
        return None
    lo, hi = min(values), max(values)
    return f"{lo}%" if lo == hi else f"{lo}%~{hi}%"


def compact_cn(text: str) -> str:
    out = re.sub(r"[A-Za-z0-9\"'“”‘’\(\)（）\s]+", "", text)
    out = out.replace("：", "").replace(":", "")
    return out.strip()


def first_nonempty(*values: str) -> str:
    for v in values:
        if v and v.strip():
            return v.strip()
    return ""


def is_generic_entry_title(title: str) -> bool:
    t = title.strip()
    return t in {"示例", "卡片示例"} or t.endswith("示例")


def infer_entity(default_title: str, catalog: str, sentence: str) -> str:
    if default_title and not is_generic_entry_title(default_title):
        return default_title
    if catalog and catalog != "未分类":
        head = catalog.split("_")[0].strip()
        if 1 < len(head) <= 20 and not SECTION_HEADING_HINT.match(head):
            return head
    m = re.match(r"^([\u4e00-\u9fffA-Za-z0-9《》]{2,16})[是为有与在起]", sentence)
    if m:
        return m.group(1).strip("《》")
    return default_title or ""


def strip_entity_prefix(text: str, entity: str) -> str:
    t = text.strip()
    if entity and t.startswith(entity):
        t = t[len(entity):].strip("：:，, ")
    return t


def summary_role_phrase(base: str, entity: str) -> Optional[str]:
    m = re.search(r"(常伴(?:有|随)?[^，。；;]{4,20})", base)
    if m and entity:
        phrase = normalize_title(m.group(1))
        phrase = phrase.replace("常伴有", "常伴")
        return f"{entity}{phrase}"
    if not entity:
        return None
    if "特别是在" in base:
        return None
    for key in ["是", "属于", "定位", "简称", "别名"]:
        if key == "是" and not re.search(rf"^{re.escape(entity)}\s*是", base):
            continue
        if key in base:
            right = base.split(key, 1)[1].strip("：:，,。；; ")
            right = re.split(r"[，,。；;]", right)[0].strip()
            right = re.sub(r"^(一位|一个|一种|一款|一座|一项)", "", right).strip()
            if 2 <= len(right) <= 14:
                return f"{entity}：{right}"
    return None


def semantic_clauses(base: str) -> List[str]:
    clauses = [normalize_title(x) for x in re.split(r"[，,；;。!?！？]", base) if normalize_title(x)]
    ranked = sorted(
        clauses,
        key=lambda c: (
            bool(IMPACT_HINT.search(c)),
            bool(NUMBER_HINT.search(c)),
            bool(CAUSE_HINT.search(c)),
            bool(COMPARE_HINT.search(c)),
            len(c),
        ),
        reverse=True,
    )
    return ranked[:3]


def extract_time_event_title(base: str, entity: str) -> Optional[str]:
    first_clause = normalize_title(base or "")
    if first_clause:
        clause = re.sub(r"^\d{4}年(?:\d{1,2}月)?[，,]?", "", first_clause).strip("，, ")
        clause = re.sub(r"[（(][^）)]*[）)]", "", clause)
        if "，" in clause:
            clause = clause.split("，", 1)[0]
        clause = clause.replace("年仅", "")
        if entity:
            clause = clause.replace(f"{entity}的", "").replace(entity, "")
        clause = normalize_title(clause)
        clause = re.sub(r"^(\d{1,2})岁的", r"\1岁", clause)
        if "主演" in clause and "《" in clause and "》" in clause:
            age = re.search(r"(\d{1,2}岁)", clause)
            work = re.search(r"《([^》]{1,20})》", clause)
            if work:
                if age:
                    return f"{age.group(1)}主演《{work.group(1)}》"
                return f"主演《{work.group(1)}》"
        if any(v in clause for v in ["参加", "加入", "进入", "出道", "主演", "获奖", "创立", "发布", "上线", "公演", "走红"]):
            if 5 <= len(clause) <= int(STRATEGY["title"]["max_len"]):
                return clause
    m = AGE_EVENT_HINT.search(base)
    if m:
        phrase = normalize_title(m.group(1))
        phrase = re.sub(r"^(\d{1,2})岁的", r"\1岁", phrase)
        if entity:
            phrase = phrase.replace(f"{entity}的", "").replace(entity, "")
        phrase = normalize_title(phrase)
        return phrase
    m = YEAR_EVENT_HINT.search(base)
    if m:
        phrase = normalize_title(m.group(1))
        if "，" in phrase:
            phrase = normalize_title(phrase.split("，", 1)[0])
        phrase = re.sub(r"^\d{4}年(?:\d{1,2}月)?", "", phrase).strip("，, ")
        if entity:
            phrase = phrase.replace(f"{entity}的", "").replace(entity, "")
        phrase = normalize_title(phrase)
        return phrase
    return None


def extract_impact_fact_title(base: str) -> Optional[str]:
    def normalize_casualty(text: str) -> str:
        x = text
        x = re.sub(r"(\d+)名[^，。；;]{0,4}?死亡", r"\1人死亡", x)
        x = re.sub(r"(\d+)名[^，。；;]{0,4}?受伤", r"\1人受伤", x)
        return normalize_title(x)

    # Example target: "作案40多起致9名女性死亡"
    crime = re.search(r"(作案[^，。；;]{0,16}?(?:起|案))", base)
    casualty = re.search(r"(致[^，。；;]{0,16}?(?:死亡|死伤|受伤|伤亡))", base)
    if crime and casualty:
        return normalize_casualty(f"{crime.group(1)}{casualty.group(1)}")
    # Other incident-style compact facts.
    m = re.search(r"(造成[^，。；;]{0,22}?(?:死亡|受伤|伤亡))", base)
    if m:
        return normalize_casualty(m.group(1))
    m = re.search(r"(导致[^，。；;]{0,22}?(?:死亡|受伤|伤亡|失联))", base)
    if m:
        return normalize_casualty(m.group(1))
    return None


def rewrite_title_with_templates(base: str, tag_type: str, entity: str) -> Optional[str]:
    # 1) 摘要类优先抽实体定位
    if tag_type == "摘要":
        summary = summary_role_phrase(base, entity)
        if summary:
            return summary

    # 2) 数字冲击类
    percent = ratio_to_percent_text(base)
    if percent and any(k in base for k in ["公猫", "母猫", "男性", "女性"]):
        target = "公猫" if "公猫" in base else ("男性" if "男性" in base else "一方")
        return f"{entity}{percent}为{target}" if entity else f"{percent}为{target}"
    if "比例约为" in base:
        m = re.search(r"(\d+\s*[:：]\s*\d+)", base)
        if m:
            token = m.group(1).replace("：", ":").replace(" ", "")
            if any(k in base for k in ["公猫", "母猫", "公母"]):
                return f"{entity}公母比{token}" if entity else f"公母比{token}"
            return f"比例达到{token}"

    # 3) 反常识/误区类
    if "并非特定品种" in base:
        return f"{entity}并非独立品种" if entity else "并非一个独立品种"
    if "常被称为" in base and "但" in base:
        return "你以为纯色，其实有纹"

    # 4) 机制解释类
    if "基因位于" in base and "染色体" in base:
        return "基因位于X染色体"
    if "起源于" in base:
        tail = re.search(r"起源于([^，。；;]{2,12})", base)
        if tail:
            return f"{entity}起源于{tail.group(1)}" if entity else f"起源于{tail.group(1)}"
    if any(k in base for k in ["导致", "触发", "死循环"]):
        return "触发后会连锁失控"

    # 5) 形态识别类
    if "仅在逆光下可见" in base:
        return "逆光才见关键特征"
    if "M" in base and "斑纹" in base:
        return "额头M纹是识别点"
    m_classify = re.search(r"(分[为成]?[一二三四五六七八九十0-9]+类)", base)
    if m_classify:
        return f"{entity}{m_classify.group(1)}" if entity else m_classify.group(1)

    # 6) 地域/生活相关类
    if "最常见" in base and "中国" in base and entity:
        return f"中国常见{entity}"
    if "城乡均随处可见" in base and entity:
        return f"城乡都能见到{entity}"
    if any(k in base for k in ["饮食", "食欲旺盛", "肥胖", "超重"]):
        return "日常饲养重点"

    # 7) 文化/传播类
    if "称为" in base and "或" in base and entity:
        return f"{entity}的常见别名"
    if any(k in base for k in ["影视", "动漫", "文化"]):
        return "文化形象与传播"

    # 8) 悬念类
    if "传说" in base and ("M" in base or "纹" in base):
        return "这条传说是真的吗"
    if any(k in base for k in ["争议", "尚无定论", "未解", "有待"]):
        return "这个问题仍无定论"

    # 9) 分类盘点类
    if any(k in base for k in ["分类", "类型"]) and entity:
        return f"{entity}有哪些类型"
    if any(k in base for k in ["辨析", "相似物种"]):
        return "一眼分清相似项"

    return None


def extract_mechanism_fact_title(base: str) -> Optional[str]:
    # Examples:
    # - 嫩叶含有...且更容易消化 -> 嫩叶更容易消化
    # - 面部...颜色...形成鲜明对比 -> 面部颜色对比鲜明
    pref = re.search(r"倾向于选择([^，。；;]{1,8})而非([^，。；;]{1,8})", base)
    if pref:
        liked = normalize_title(pref.group(1))
        if liked:
            return f"更喜欢{liked}"
    if "嫩叶" in base and "更容易消化" in base:
        return "嫩叶更容易消化"
    ratio = re.search(r"占其饮食的(\d+%\s*(?:至|到|~)\s*\d+%|\d+%)", base)
    if ratio:
        pct = ratio.group(1).replace(" ", "").replace("~", "至")
        if "树叶" in base:
            return normalize_title(f"树叶占饮食{pct}")
        return normalize_title(f"主食占饮食{pct}")
    m = re.search(r"由于[^，。；;]{0,18}导致的([^，。；;]{2,12})有限", base)
    if m:
        return normalize_title(f"{m.group(1)}有限")
    m = re.search(r"这种结构使得([^，。；;]{2,14})能够发出([^，。；;]{2,12})", base)
    if m:
        subj = normalize_title(m.group(1))
        sound = normalize_title(m.group(2))
        if subj and sound:
            return normalize_title(f"{subj}能发出{sound}")
    if "这种结构使得" in base and "发出" in base and ("吼叫" in base or "共鸣" in base):
        return "这种结构能放大吼叫声"
    if "形成鲜明对比" in base and "颜色" in base:
        if "面部" in base:
            return "面部颜色对比鲜明"
        return "毛色对比鲜明"
    m = re.search(r"([^，。；;]{0,20}颜色[^，。；;]{0,20})，?形成鲜明对比", base)
    if m:
        phrase = re.sub(r"[，,]+$", "", m.group(1))
        phrase = phrase.strip()
        if len(phrase) >= 3:
            return normalize_title(f"{phrase}对比鲜明")
    m = re.search(r"(选择[^，。；;]{0,8}而非[^，。；;]{0,8})", base)
    if m and "因为" in base:
        return normalize_title(m.group(1))
    # Scene + result completion, e.g. "特别是在1996年的特大洪水中...却安然无恙"
    scene = re.search(r"(?:特别是)?在(\d{4}年[^，。；;]{0,12}?洪水中)", base)
    if scene:
        if "安然无恙" in base:
            return normalize_title(f"在{scene.group(1)}安然无恙")
        stable = re.search(r"(屹立不倒|未受损|完好无损|仍然稳固|安然无恙)", base)
        if stable:
            return normalize_title(f"在{scene.group(1)}{stable.group(1)}")
    return None


def title_quality_score(candidate: str, tag_type: str, entity: str) -> int:
    c = normalize_title(candidate)
    score = 0
    n = len(c)
    preferred_min = int(STRATEGY["title"]["preferred_min_len"])
    preferred_max = int(STRATEGY["title"]["preferred_max_len"])
    if preferred_min <= n <= preferred_max:
        score += 6
    elif 6 <= n <= max(12, preferred_max):
        score += 5
    elif 6 <= n <= int(STRATEGY["title"]["max_len"]):
        score += 3
    else:
        score -= 4
    if any(c.endswith(x) for x in BAD_TITLE_ENDINGS):
        score -= 4
    if re.search(r"(这点和你最相关|未解[:：]|摘要[:：])", c):
        score -= 10
    if "关键知识点" in c:
        score -= 20
    if re.search(r"[\[\]【】<>]|--|——", c):
        score -= 3
    if DATE_HINT.search(c):
        score -= 3
    if entity and entity in c:
        score += 1
    if any(k in c for k in ["别名", "比例", "公母比", "起源于", "触发", "爆炸", "首席", "纪录"]):
        score += 4
    if IMPACT_HINT.search(c):
        score += 5
    if c.startswith("且") or c.startswith("形成"):
        score -= 12
    if "且更容易消化" in c:
        score -= 12
    if "嫩叶更容易消化" in c:
        score += 8
    if "对比鲜明" in c and "颜色" in c:
        score += 8
    if c == "形成鲜明对比":
        score -= 12
    if c.endswith("中"):
        score -= 10
    if INCOMPLETE_END_HINT.search(c):
        score -= 8
    if FRAGMENT_START_HINT.search(c):
        score -= 10
    if TIME_RANGE_TITLE_HINT.search(c):
        score -= 8
    if YEAR_ONLY_HINT.search(c) or ENTITY_YEAR_ONLY_HINT.search(c):
        score -= 14
    if entity and c.startswith(entity):
        tail = c[len(entity):].strip()
        if YEAR_ONLY_HINT.search(tail):
            score -= 12
    if any(k in c for k in GENERIC_TITLE_WORDS):
        score -= 8
    if c.endswith(("机制", "分类", "介绍", "速览")):
        score -= 5
    if NUMBER_HINT.search(c):
        score += 2
    if tag_type == "猎奇/冷知识" and re.search(r"(\d|%)", c):
        score += 2
    if tag_type == "未解之谜" and any(k in c for k in ["谜", "真相", "为何", "原因"]):
        score += 1
    if "，" in c and len(c) > 20:
        score -= 2
    return score


def build_title_candidates(base: str, tag_type: str, entity: str) -> List[str]:
    candidates: List[str] = []
    impact = extract_impact_fact_title(base)
    if impact:
        candidates.append(impact)
    mechanism = extract_mechanism_fact_title(base)
    if mechanism:
        candidates.append(mechanism)
    time_event = extract_time_event_title(base, entity)
    if time_event:
        candidates.append(time_event)
    templated = rewrite_title_with_templates(base, tag_type, entity)
    if templated:
        candidates.append(templated)
    readable = complete_clause(base)
    if readable:
        candidates.append(readable)
    if len(readable) > 0:
        candidates.append(limit_chars(readable, 18))
    for clause in semantic_clauses(base):
        if FRAGMENT_START_HINT.search(clause):
            continue
        clause = strip_entity_prefix(clause, entity)
        if 4 <= len(clause) <= int(STRATEGY["title"]["max_len"]):
            candidates.append(f"{entity}{clause}" if entity and len(clause) <= 10 and not clause.startswith(entity) else clause)

    # Secondary clause fallback for long comma sentences.
    segs = [p.strip() for p in re.split(r"[，,；;。!?！？]", base) if p.strip()]
    if len(segs) > 1 and len(segs[1]) >= 8:
        candidates.append(segs[0] + "，" + segs[1])
        if not FRAGMENT_START_HINT.search(segs[1]):
            candidates.append(segs[1])
    if segs:
        if not FRAGMENT_START_HINT.search(segs[0]):
            candidates.append(segs[0])

    num = NUMBER_HINT.search(base)
    if tag_type == "猎奇/冷知识" and num:
        token = num.group(0).replace("：", ":")
        ratio = re.search(r"(\d+\s*[:：]\s*\d+)", base)
        if ratio and any(k in base for k in ["公猫", "母猫", "公母"]):
            r = ratio.group(1).replace("：", ":").replace(" ", "")
            candidates.append(f"{entity}公母比{r}" if entity else f"公母比{r}")
        if not YEAR_ONLY_HINT.search(token):
            candidates.append(f"数字真相：{token}")
        if "比例" in base:
            candidates.append(f"关键比例是{token}")
    if tag_type == "未解之谜":
        if "为何" in base or "为什么" in base:
            candidates.append(readable)
        else:
            candidates.append(readable + "仍无定论")
    if tag_type == "与用户强相关":
        if "中国" in base:
            candidates.append("在中国这点很常见")
        if any(k in base for k in ["饮食", "肥胖", "健康", "生活"]):
            candidates.append("和日常生活强相关")

    cn = compact_cn(base)
    if cn and len(cn) <= int(STRATEGY["title"]["max_len"]):
        candidates.append(cn)
    return [normalize_title(x) for x in candidates if normalize_title(x)]


def make_tag_title(sentence: str, tag_type: str, entity: str = "") -> str:
    base = STOP_PREFIX.sub("", sentence).strip("，,。 ")
    base = re.sub(r"（[^）]*）", "", base)
    if len(base) >= 30:
        long_form = extract_mechanism_fact_title(base)
        if long_form:
            if long_form.startswith("更喜欢") and entity:
                return safe_shorten_title(f"{entity}{long_form}", int(STRATEGY["title"]["max_len"]))
            if entity and not any(long_form.startswith(x) for x in [entity, "在", "主食", "树叶", "毛色", "面部", "这种结构", "13岁", "18岁"]):
                # Make long-sentence rewrite read like a full user-facing statement.
                return safe_shorten_title(f"{entity}{long_form}", int(STRATEGY["title"]["max_len"]))
            return safe_shorten_title(long_form, int(STRATEGY["title"]["max_len"]))
    mechanism = extract_mechanism_fact_title(base)
    if mechanism and tag_type == "摘要":
        return safe_shorten_title(mechanism, int(STRATEGY["title"]["max_len"]))
    if tag_type == "摘要":
        s_title = summary_role_phrase(base, entity)
        if s_title:
            return safe_shorten_title(s_title, int(STRATEGY["title"]["max_len"]))
    impact = extract_impact_fact_title(base)
    if impact and tag_type in ("摘要", "猎奇/冷知识", "特征/核心内容"):
        return safe_shorten_title(impact, int(STRATEGY["title"]["max_len"]))
    if mechanism and tag_type in ("摘要", "猎奇/冷知识", "特征/核心内容", "与用户强相关"):
        if mechanism.startswith("更喜欢"):
            if entity:
                return safe_shorten_title(f"{entity}{mechanism}", int(STRATEGY["title"]["max_len"]))
            return safe_shorten_title(mechanism, int(STRATEGY["title"]["max_len"]))
        return safe_shorten_title(mechanism, int(STRATEGY["title"]["max_len"]))
    time_event = extract_time_event_title(base, entity)
    if time_event and tag_type in ("摘要", "特征/核心内容", "与用户强相关", "猎奇/冷知识"):
        return safe_shorten_title(time_event, int(STRATEGY["title"]["max_len"]))
    candidates = build_title_candidates(base, tag_type, entity)
    if not candidates:
        raw = safe_shorten_title(base, int(STRATEGY["title"]["max_len"]))
        if YEAR_ONLY_HINT.search(raw) or ENTITY_YEAR_ONLY_HINT.search(raw):
            fallback = extract_time_event_title(base, entity)
            if fallback:
                return safe_shorten_title(fallback, int(STRATEGY["title"]["max_len"]))
        return raw
    best = max(candidates, key=lambda c: title_quality_score(c, tag_type, entity))
    best = safe_shorten_title(best, int(STRATEGY["title"]["max_len"]))
    if INCOMPLETE_END_HINT.search(best):
        rewrite = extract_mechanism_fact_title(base) or extract_time_event_title(base, entity) or extract_impact_fact_title(base)
        if rewrite:
            if rewrite.startswith("更喜欢") and entity:
                return safe_shorten_title(f"{entity}{rewrite}", int(STRATEGY["title"]["max_len"]))
            if entity and not any(rewrite.startswith(x) for x in [entity, "在", "主食", "树叶", "毛色", "面部", "这种结构", "13岁", "18岁"]):
                return safe_shorten_title(f"{entity}{rewrite}", int(STRATEGY["title"]["max_len"]))
            return safe_shorten_title(rewrite, int(STRATEGY["title"]["max_len"]))
    if YEAR_ONLY_HINT.search(best) or ENTITY_YEAR_ONLY_HINT.search(best):
        fallback = extract_time_event_title(base, entity)
        if fallback:
            return safe_shorten_title(fallback, int(STRATEGY["title"]["max_len"]))
    return best


def information_density(sentence: str) -> int:
    score = 0
    if NUMBER_HINT.search(sentence):
        score += 2
    if CAUSE_HINT.search(sentence):
        score += 2
    if COMPARE_HINT.search(sentence):
        score += 1
    if "、" in sentence or "：" in sentence:
        score += 1
    return score


def quality(sentence: str) -> int:
    length = len(sentence)
    bonus = information_density(sentence)
    if 16 <= length <= 48:
        return 3 + bonus
    if 10 <= length <= 72:
        return 2 + bonus
    return 1 + bonus


def compose_summary_content(anchor_sentence: str, paragraph: str) -> str:
    sentences = split_sentences(paragraph)
    if not sentences:
        return concise_summary(anchor_sentence)

    def sentence_rank(s: str) -> Tuple[int, int]:
        return (
            information_density(s)
            + (2 if any(k in s for k in ["常伴", "伴有", "主要", "核心", "特征", "机制", "结构", "影响"]) else 0)
            + (1 if any(k in s for k in ["、", "等", "包括"]) else 0),
            len(s),
        )

    selected: List[str] = []
    if anchor_sentence in sentences:
        selected.append(anchor_sentence)
    ranked = sorted(sentences, key=sentence_rank, reverse=True)
    for s in ranked:
        if s in selected:
            continue
        selected.append(s)
        if len(selected) >= 3:
            break

    if anchor_sentence and anchor_sentence not in selected:
        selected.insert(0, anchor_sentence)
        selected = selected[:3]

    # Keep order as in original paragraph for readability.
    ordered = [s for s in sentences if s in set(selected)]
    text = "。".join(ordered).strip("。 ")
    if text:
        text = text + "。"
    if len(text) < 36:
        return paragraph
    return text


def compose_summary_content_from_blocks(anchor_sentence: str, blocks: List[Dict[str, str]]) -> str:
    sentence_pool: List[Tuple[int, str]] = []
    for idx, blk in enumerate(blocks[:8]):
        for s in split_sentences(blk["paragraph"]):
            if len(s) < 10:
                continue
            score = score_type(s, blk["paragraph"], blk["catalog"], idx)["摘要"] + information_density(s)
            if any(k in s for k in ["常伴", "主要", "特征", "机制", "结构", "影响"]):
                score += 2
            sentence_pool.append((score, s))

    if not sentence_pool:
        if blocks:
            return compose_summary_content(anchor_sentence, blocks[0]["paragraph"])
        return concise_summary(anchor_sentence)

    selected: List[str] = []
    if anchor_sentence:
        selected.append(anchor_sentence)
    for _, s in sorted(sentence_pool, key=lambda x: x[0], reverse=True):
        if s in selected:
            continue
        selected.append(s)
        if len(selected) >= 3:
            break

    order_map: Dict[str, int] = {}
    cursor = 0
    for blk in blocks:
        for s in split_sentences(blk["paragraph"]):
            if s not in order_map:
                order_map[s] = cursor
                cursor += 1
    selected = sorted(selected, key=lambda s: order_map.get(s, 10**9))
    text = "。".join([normalize_title(s) for s in selected if normalize_title(s)]).strip("。 ")
    if text:
        text = text + "。"
    return text


def build_item(title: str, sentence: str, paragraph: str, catalog: str, tag_type: str, entity_hint: str = "") -> Dict[str, str]:
    if tag_type == "摘要":
        content = compose_summary_content(sentence, paragraph)
    elif tag_type == "未解之谜":
        content = concise_summary(sentence)
    else:
        content = paragraph
    effective_entity = entity_hint or infer_entity(title, catalog, sentence)
    baike_name = effective_entity or title
    return {
        "baike": baike_name,
        "tag_title": make_tag_title(sentence, tag_type, entity=effective_entity),
        "tag_belong": sentence,
        "tag_content": content,
        "tag_catalog": catalog,
        "tag_type": tag_type,
    }


def choose_summary_sentence(blocks: List[Dict[str, str]]) -> Tuple[str, str]:
    best_sentence = ""
    best_catalog = "未分类"
    best_score = -1
    for idx, block in enumerate(blocks):
        paragraph = block["paragraph"]
        catalog = block["catalog"]
        for sent in split_sentences(paragraph):
            s = score_type(sent, paragraph, catalog, idx)
            value = s["摘要"] + quality(sent)
            if idx < 3:
                value += 2
            if value > best_score:
                best_score = value
                best_sentence = sent
                best_catalog = catalog
    return best_sentence, best_catalog


def select_highlights(title: str, blocks: List[Dict[str, str]], min_items: int, max_items: int) -> List[Dict[str, str]]:
    candidates: List[Dict[str, object]] = []
    for p_idx, block in enumerate(blocks):
        paragraph = block["paragraph"]
        catalog = block["catalog"]
        for sent in split_sentences(paragraph):
            scores = score_type(sent, paragraph, catalog, p_idx)
            best_type = max(TYPE_ORDER, key=lambda t: (scores[t], quality(sent)))
            candidates.append(
                {
                    "sentence": sent,
                    "paragraph": paragraph,
                    "catalog": catalog,
                    "scores": scores,
                    "best_type": best_type,
                    "q": quality(sent),
                }
            )

    if not candidates:
        return []

    selected: List[Dict[str, str]] = []
    used = set()
    used_norm: Set[str] = set()
    type_count = {t: 0 for t in TYPE_ORDER}
    para_count: Dict[str, int] = {}

    summary_sentence, summary_catalog = choose_summary_sentence(blocks)
    if summary_sentence:
        summary_entity = infer_entity(title, summary_catalog, summary_sentence)
        summary_paragraph = ""
        for blk in blocks:
            if summary_sentence in split_sentences(blk["paragraph"]):
                summary_paragraph = blk["paragraph"]
                break
        if not summary_paragraph and blocks:
            summary_paragraph = blocks[0]["paragraph"]
        summary_title = make_tag_title(summary_sentence, "摘要", entity=summary_entity) if summary_entity else "全局介绍"
        selected.append(
            {
                "baike": summary_entity or title,
                "tag_title": summary_title,
                "tag_belong": summary_sentence,
                "tag_content": compose_summary_content_from_blocks(summary_sentence, blocks),
                "tag_catalog": summary_catalog,
                "tag_type": "摘要",
            }
        )
        used.add(summary_sentence)
        used_norm.add(normalize_text(summary_sentence))
        type_count["摘要"] = 1

    def can_add(
        candidate: Dict[str, object],
        allow_same_paragraph: bool = False,
        allow_content_overlap: bool = False,
    ) -> bool:
        sent = str(candidate["sentence"])
        para = str(candidate["paragraph"])
        sent_norm = normalize_text(sent)
        if not sent_norm or sent_norm in used_norm:
            return False
        for x in selected:
            if too_similar(sent, x["tag_belong"]):
                return False
            if (not allow_content_overlap) and too_similar(para, x["tag_content"]):
                return False
        if not allow_same_paragraph and para_count.get(para, 0) >= 1:
            return False
        return True

    def pick_for(tag_type: str) -> Optional[Dict[str, object]]:
        ranked = sorted(
            [c for c in candidates if c["sentence"] not in used],
            key=lambda c: (c["scores"][tag_type], c["q"], len(c["sentence"])),
            reverse=True,
        )
        for c in ranked:
            if c["scores"][tag_type] <= 0:
                continue
            if not can_add(c, allow_same_paragraph=False):
                continue
            return c
        return None

    for t in TYPE_ORDER:
        if t == "摘要":
            continue
        c = pick_for(t)
        if c is None:
            continue
        used.add(c["sentence"])
        used_norm.add(normalize_text(c["sentence"]))
        type_count[t] += 1
        para_count[c["paragraph"]] = para_count.get(c["paragraph"], 0) + 1
        selected.append(build_item(title, c["sentence"], c["paragraph"], c["catalog"], t))

    # Ensure all 5 types exist whenever possible; if a type has no positive-score candidate,
    # backfill from remaining high-quality sentences with semantic relevance.
    for missing_type in TYPE_ORDER:
        if any(x["tag_type"] == missing_type for x in selected):
            continue
        ranked = sorted(
            [c for c in candidates if c["sentence"] not in used],
            key=lambda c: (c["q"], max(c["scores"].values()), len(c["sentence"])),
            reverse=True,
        )
        chosen = None
        for c in ranked:
            if not can_add(c, allow_same_paragraph=True, allow_content_overlap=True):
                continue
            if missing_type == "未解之谜":
                if any(k in c["sentence"] + c["paragraph"] for k in ["传说", "争议", "尚无", "谜", "有待"]):
                    chosen = c
                    break
            elif missing_type == "与用户强相关":
                if any(k in c["sentence"] + c["paragraph"] for k in ["生活", "饮食", "健康", "家庭", "中国", "城市", "季节"]):
                    chosen = c
                    break
            else:
                chosen = c
                break
        if chosen is None:
            continue
        used.add(chosen["sentence"])
        used_norm.add(normalize_text(chosen["sentence"]))
        type_count[missing_type] += 1
        para_count[chosen["paragraph"]] = para_count.get(chosen["paragraph"], 0) + 1
        selected.append(build_item(title, chosen["sentence"], chosen["paragraph"], chosen["catalog"], missing_type))

    ranked_all = sorted(
        [c for c in candidates if c["sentence"] not in used],
        key=lambda c: (max(c["scores"].values()), c["q"], len(c["sentence"])),
        reverse=True,
    )

    for c in ranked_all:
        if len(selected) >= max_items:
            break
        if not can_add(c, allow_same_paragraph=False):
            continue
        t = c["best_type"]
        if t == "摘要" and type_count["摘要"] >= 1:
            continue
        type_cap = int(STRATEGY["selection"]["type_cap"].get(t, 3))
        if type_count[t] >= type_cap:
            continue
        used.add(c["sentence"])
        used_norm.add(normalize_text(c["sentence"]))
        type_count[t] += 1
        para_count[c["paragraph"]] = para_count.get(c["paragraph"], 0) + 1
        selected.append(build_item(title, c["sentence"], c["paragraph"], c["catalog"], t))

    if len(selected) < min_items:
        for c in candidates:
            if c["sentence"] in used:
                continue
            if not can_add(c, allow_same_paragraph=bool(STRATEGY["selection"]["allow_same_paragraph_in_backfill"])):
                continue
            used.add(c["sentence"])
            used_norm.add(normalize_text(c["sentence"]))
            t = c["best_type"]
            if t == "摘要" and type_count["摘要"] >= 1:
                t = "特征/核心内容"
            type_count[t] += 1
            para_count[c["paragraph"]] = para_count.get(c["paragraph"], 0) + 1
            selected.append(build_item(title, c["sentence"], c["paragraph"], c["catalog"], t))
            if len(selected) >= min_items:
                break

    return diversify_titles(selected[:max_items], entity=title)


def diversify_titles(items: List[Dict[str, str]], entity: str) -> List[Dict[str, str]]:
    used_title: Set[str] = set()
    prefix_count: Dict[str, int] = {}
    repeat_limit = int(STRATEGY["title"]["prefix_repeat_limit"])
    max_len = int(STRATEGY["title"]["max_len"])
    for i, item in enumerate(items):
        title = normalize_title(item["tag_title"])
        prefix = title[:4]
        need_rewrite = False
        if title in used_title:
            need_rewrite = True
        if prefix and prefix_count.get(prefix, 0) >= repeat_limit and item["tag_type"] != "摘要":
            need_rewrite = True
        if need_rewrite:
            item_entity = infer_entity(entity, item["tag_catalog"], item["tag_belong"])
            alt = make_tag_title(item["tag_belong"], item["tag_type"], entity=item_entity)
            if alt in used_title or (alt[:4] and prefix_count.get(alt[:4], 0) >= repeat_limit):
                tail = item["tag_catalog"].split("_")[-1] if item["tag_catalog"] != "未分类" else item["tag_type"]
                alt = safe_shorten_title(f"{tail}：{compact_cn(item['tag_belong'])}", max_len)
            title = alt or title
        if title in used_title:
            title = safe_shorten_title(f"{title}{i + 1}", max_len)
        item["tag_title"] = title
        used_title.add(title)
        prefix_count[title[:4]] = prefix_count.get(title[:4], 0) + 1
    return items


def render_cards(title: str, items: List[Dict[str, str]], cover_image: Optional[str], use_source_image: bool = False) -> str:
    card_html = []
    for item in items:
        image_block = (
            f'<img class="cover" src="{html.escape(cover_image)}" alt="{html.escape(title)}">'
            if use_source_image and cover_image
            else f'<div class="cover placeholder"><div class="gen-title">根据文字生成图片</div><div class="gen-prompt">{html.escape(item["tag_title"])}</div></div>'
        )
        card_html.append(
            f"""
            <article class=\"card\">
              <div class=\"catalog\">{html.escape(item['tag_catalog'])} ›</div>
              {image_block}
              <h3>{html.escape(item['tag_title'])}</h3>
              <p>{html.escape(item['tag_content'])}</p>
            </article>
            """
        )

    return f"""<!doctype html>
<html lang=\"zh-CN\">
<head>
<meta charset=\"utf-8\">
<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">
<title>{html.escape(title)} - 知识卡片</title>
<style>
:root {{
  --bg: #efefef;
  --card: #f7f7f7;
  --text: #1d1d1f;
  --sub: #666;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: "PingFang SC","Noto Sans SC",sans-serif; background: var(--bg); color: var(--text); }}
.wrap {{ max-width: 1080px; margin: 0 auto; padding: 20px; }}
h1 {{ margin: 0 0 16px; font-size: 30px; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 16px; }}
.card {{ background: var(--card); border-radius: 20px; padding: 16px; box-shadow: 0 2px 10px rgba(0,0,0,.05); }}
.catalog {{ font-size: 14px; color: #333; font-weight: 700; margin-bottom: 12px; }}
.cover {{ width: 100%; height: 210px; object-fit: cover; border-radius: 12px; display: block; background: #dedede; margin-bottom: 14px; }}
.placeholder {{
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  gap: 10px;
  padding: 16px;
  color: #235f47;
  font-weight: 700;
  background: linear-gradient(140deg,#efe8dc,#dfebf6);
  border: 1px solid #bdd7f0;
}}
.gen-title {{ font-size: 14px; color: #2f6ea2; }}
.gen-prompt {{ font-size: 18px; color: #1f1f1f; text-align: center; line-height: 1.4; }}
h3 {{ margin: 0 0 8px; font-size: 22px; line-height: 1.35; }}
p {{ margin: 0; color: var(--sub); font-size: 18px; line-height: 1.55; }}
@media (max-width: 720px) {{
  h1 {{ font-size: 24px; }}
  .cover {{ height: 180px; }}
  h3 {{ font-size: 20px; }}
  p {{ font-size: 17px; }}
}}
</style>
</head>
<body>
  <main class=\"wrap\">
    <h1>{html.escape(title)} · 精华知识卡</h1>
    <section class=\"grid\">{''.join(card_html)}</section>
  </main>
</body>
</html>
"""


def collect_markdown_files(inputs: List[str]) -> List[Path]:
    files: List[Path] = []
    for raw in inputs:
        p = Path(raw).expanduser().resolve()
        if p.is_file() and p.suffix.lower() == ".md":
            files.append(p)
            continue
        if p.is_dir():
            files.extend(sorted([x for x in p.rglob("*.md") if x.is_file()]))
    dedup = []
    seen = set()
    for f in files:
        if f in seen:
            continue
        seen.add(f)
        dedup.append(f)
    return dedup


def process_file(path: Path, out_dir: Path, min_items: int, max_items: int, use_source_image: bool) -> Tuple[Path, Path, int]:
    text = path.read_text(encoding="utf-8")
    title, cover_image, blocks = parse_markdown(text, path.stem)
    items = select_highlights(title=title, blocks=blocks, min_items=min_items, max_items=max_items)

    out_dir.mkdir(parents=True, exist_ok=True)
    base = re.sub(r"[^\w\-\u4e00-\u9fff]+", "_", title).strip("_") or path.stem
    json_path = out_dir / f"{base}.highlights.json"
    html_path = out_dir / f"{base}.cards.html"

    json_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    html_path.write_text(render_cards(title, items, cover_image, use_source_image=use_source_image), encoding="utf-8")
    return json_path, html_path, len(items)


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract high-value highlight snippets from baike markdown files.")
    parser.add_argument("--input", nargs="+", required=True, help="One or multiple markdown files/directories")
    parser.add_argument("--output-dir", required=True, help="Output directory")
    parser.add_argument("--min-fragments", type=int, default=5)
    parser.add_argument("--max-fragments", type=int, default=10)
    parser.add_argument("--use-source-image", action="store_true", help="Use source markdown image if available")
    parser.add_argument("--strategy-config", help="Optional path to strategy json")
    args = parser.parse_args()
    global STRATEGY
    STRATEGY = load_strategy_config(args.strategy_config)

    min_items = max(1, args.min_fragments)
    max_items = max(min_items, args.max_fragments)

    md_files = collect_markdown_files(args.input)
    if not md_files:
        raise SystemExit("No markdown files found in --input.")

    out_dir = Path(args.output_dir).expanduser().resolve()
    for f in md_files:
        json_path, html_path, n = process_file(
            f,
            out_dir,
            min_items=min_items,
            max_items=max_items,
            use_source_image=args.use_source_image,
        )
        print(f"[OK] {f} -> {n} highlights")
        print(f"     JSON: {json_path}")
        print(f"     CARD: {html_path}")


if __name__ == "__main__":
    main()
