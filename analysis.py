"""Local, rule-based evidence extraction and research-question synthesis."""

import re
from itertools import combinations

LIMIT = re.compile(
    r"(?i)\blimitations?\s*(?::|\b(?:include|is|was|were|of|are)\b)|"
    r"\b(?:future (?:work|research|studies) (?:should|could|will|may|need)|"
    r"did not (?:measure|assess|evaluate|examine|test|include|compare|track|record|collect|study|report|investigate|follow)|"
    r"(?:we|study) (?:could not|were unable to|was unable to)|not (?:measured|assessed|included|evaluated|tracked)|"
    r"limited to|restricted to|only (?:included|sampled|measured|collected)|"
    r"further (?:research|studies) (?:is|are|should|could)|"
    r"did not use|(?:use[ds]?|relied on) self[- ]report(?:ed|ing)?|"
    r"(?:remains?|is still) (?:unknown|unclear|unexplored))\b|"
    r"局限[性：:]?|未(?:测量|评估|检验|纳入|覆盖|追踪|比较|考察|报告|收集|检验)|"
    r"仅(?:纳入|限于|测量|考察|覆盖)|未来(?:研究|工作|可|应)|仍(?:待|不清楚|未知)|尚未"
)
RESULT = re.compile(r"(?i)\b(?:results?|findings?|found|reported|observed|increas\w*|decreas\w*|reduc\w*|"
                    r"improv\w*|significant|effect|measured|assessed|tested|conducted)\b|结果|发现|显著|提高|降低|测量")
POS = re.compile(r"(?i)\b(?:increas\w*|improv\w*|positive (?:effect|association)|higher)\b|提高|增加|改善|正向")
NEG = re.compile(r"(?i)\b(?:decreas\w*|reduc\w*|lower|negative (?:effect|association)|"
                 r"no (?:significant )?(?:effect|difference|improvement|increase)|did not (?:increase|improve))\b|未显著|没有显著|无显著|降低|减少")
MEASURE = re.compile(r"(?i)\b(?:measured|assessed|evaluated|examined|included|tested|tracked|reported|compared|collected)\b|测量|评估|检验|纳入|覆盖|跟踪|比较|收集")
FIELD = {
    "question": re.compile(r"(?i)\b(?:research question|we (?:ask|aim|investigate)|aim of (?:this|the) study|objective)\b|研究问题|研究目的|旨在"),
    "object": re.compile(r"(?i)\b(?:participants?|sample|population|recruited|enrolled|students?|patients?)\b|受试者|样本|对象|招募|学生"),
    "method": re.compile(r"(?i)\b(?:methods?|experiment|design|randomiz\w*|survey|interviews?|regression|dataset)\b|方法|实验|调查|访谈|数据集|随机"),
    "finding": RESULT,
    "limitation": LIMIT,
}
DIMENSIONS = [
    ("时间与随访", re.compile(r"(?i)long[- ]term|follow[- ]up|longitudinal|delayed|weeks? later|sustain|peak period|"
                              r"seasonal|winter|summer|长期|随访|追踪|延时|季节|高峰期")),
    ("人群与情境", re.compile(r"(?i)population|sample|participants?|generaliz|schools?|regions?|context|cohort|rural|urban|"
                              r"人群|样本|地区|学校|场景|情境|群体|农村|城市|老年")),
    ("方法与测量", re.compile(r"(?i)methods?|measur|compar|validat|instrument|design|control|"
                              r"方法|测量|比较|量表|验证|控制|对照|方法学")),
]
WORDS = re.compile(r"[a-z]{3,}|[\u3400-\u9fff]{2,}")
STOP = set("the was were this study studies future research should could would paper that these only does did not effect"
           " effects include included measured measure participants assess evaluated assess found results different about"
           " examined examine assess using use needs need evaluated showed sample data analysis limitation limitations"
           " our their does have been long term across comparing significant positive compared negative".split())
FUTURE = re.compile(r"(?i)\b(?:future (?:work|research|studies)|further (?:research|studies))\b|未来(?:研究|工作)")


def normalize(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def snippets(text):
    for sentence in re.split(r"(?<=[。！？!?])\s*|(?<=[.;])\s+(?=[A-Z\u3400-\u9fff])|\n\s*\n", text):
        phrase = normalize(sentence)
        if 9 <= len(phrase) <= 650:
            yield phrase
        elif len(phrase) > 650:
            for match in LIMIT.finditer(phrase):
                start = max(0, phrase.rfind(" ", 0, match.start() - 3) + 1)
                end = phrase.find(" ", min(len(phrase), match.end() + 170))
                yield phrase[start:(end if end > 0 else len(phrase))].strip()


def profile(pages):
    result = {}
    for i, page in enumerate(pages, 1):
        for quote in snippets(page):
            for field, matcher in FIELD.items():
                if field not in result and matcher.search(quote):
                    result[field] = {"page": i, "quote": quote}
    return result


def dimension(quote):
    return next((name for name, pattern in DIMENSIONS if pattern.search(quote)), "尚未回答的问题")


def tokens(text):
    words = set()
    for part in WORDS.findall(text.lower()):
        if part[0].isascii():
            if part not in STOP:
                words.add(part.rstrip("s"))
        else:
            words.update(part[i:i + 2] for i in range(len(part) - 1))
    return words


def target(quote):
    marker = LIMIT.search(quote)
    if marker:
        rest = quote[marker.end():].lstrip(" ，,：:")
        if len(rest) > 9:
            return rest.strip(" .。!！")[:115]
    return quote.strip(" .。!！")[:105]


def evidence(doc, page, quote, role):
    if page <= 0 or page > len(doc["pages"]) or quote not in normalize(doc["pages"][page - 1]):
        return None
    return {"document_id": doc["id"], "title": doc["title"], "page": page, "quote": quote,
            "role": role, "url": f"/api/documents/{doc['id']}/pdf#page={page}"}


def stance(quote):
    if NEG.search(quote):
        return "-"
    if POS.search(quote):
        return "+"
    return ""


def qualify(candidate, conditions):
    if conditions["data_access"] == "no" or (conditions["weeks"] and conditions["weeks"] < candidate["weeks"]):
        return "不可行"
    if conditions["data_access"] == "yes" and conditions["weeks"]:
        return "可行"
    return "有条件"


def analyze(documents, topic, conditions):
    limits, findings = [], []
    for doc in documents:
        seen = set()
        for page, body in enumerate(doc["pages"], 1):
            for quote in snippets(body):
                if quote in seen:
                    continue
                seen.add(quote)
                if LIMIT.search(quote):
                    item = evidence(doc, page, quote, "支持")
                    if item:
                        limits.append(item)
                elif RESULT.search(quote):
                    item = evidence(doc, page, quote, "比较")
                    if item:
                        findings.append(item)
        if len(limits) >= 300 and len(findings) >= 300:
            break
    limits, findings = limits[:300], findings[:300]
    primary = [e for e in limits if not FUTURE.search(e["quote"])]
    limits = [
        e for e in limits
        if not FUTURE.search(e["quote"]) or not any(
            p["document_id"] == e["document_id"] and p["page"] == e["page"]
            and tokens(target(p["quote"])) & tokens(target(e["quote"]))
            for p in primary
        )
    ]
    gaps, candidates, used, topics = [], [], set(), []

    def add(source, category, detail, theme, refs, covered=False, comparison=""):
        if len(gaps) >= 20:
            return
        if not refs or (source == "跨文献推断" and len({r["document_id"] for r in refs}) < 2):
            return
        key = (category, re.sub(r"[^\w\u3400-\u9fff]+", "", theme.lower())[:100])
        if key in used:
            return
        current_words = tokens(theme)
        if any(category == previous_category and current_words & previous_words
               and len(current_words & previous_words) / max(1, min(len(current_words), len(previous_words))) >= 0.65
               for previous_category, previous_words in topics):
            return
        used.add(key)
        topics.append((category, current_words))
        gid = f"G{len(gaps) + 1}"
        next_step = f"核对「{theme}」相关研究的对象、方法和结果，补查可直接回答该问题的全文。"
        gap = {"id": gid, "type": category, "source": source, "title": detail, "dimension": comparison or category,
               "evidence": refs, "next_step": next_step, "status": "见到潜在覆盖，需核对可比性" if covered else "有原文依据"}
        gaps.append(gap)
        if covered:
            return
        weeks = 8 if category == "时间与随访" else 4 if category in {"人群与情境", "方法与测量"} else 2
        if source == "跨文献推断":
            question = f"统一对象、测量与分析口径后，关于「{theme}」的结果方向是否仍然不同？"
            method = "对照两篇原文的样本、测量和分析口径，必要时补查可复验资料。"
            required_data = "可比较的原始研究全文，以及对应的结果与测量说明。"
        elif category == "时间与随访":
            question = f"补充关于「{theme}」的追踪或分时段证据后，原文结论会如何变化？"
            method = "核对观察起点和终点，采用一致指标比较不同时间点或时段的结果。"
            required_data = "有明确观察时点的追踪或分时段材料。"
        elif category == "人群与情境":
            question = f"将「{theme}」涉及的人群或情境纳入后，能否重现原文的结果？"
            method = "明确补充的人群或情境，尽量沿用原文测量口径，再比较结论的适用范围。"
            required_data = "目标人群或新情境的样本，及可与原研究对照的指标。"
        elif category == "方法与测量":
            question = f"针对「{theme}」更换测量或比较方法后，原文结论是否仍能成立？"
            method = "说明原方法的限制，预先设定一种替代方法，比较两种方法的结果。"
            required_data = "能用原方法和替代方法同时分析的材料。"
        else:
            question = f"围绕「{theme}」，可获得的研究资料能否检验或回答原文留下的问题？"
            method = f"将原文局限转化为可检验的问题，先核查「{category}」及所需测量，再选择可执行的方法。"
            required_data = "与该问题直接对应、获准使用的资料或可复核全文。"
        item = {"id": f"T{len(candidates) + 1}", "gap_id": gid, "title": f"{category}研究：{theme}",
                "question": question, "scope": f"以「{theme}」对应的对象、材料或情境为边界，由试用者确认。",
                "value": "核实该局限是否影响原结论的解释或适用范围。", "data": required_data,
                "method": method, "time": f"规划估计至少 {weeks} 周（需按项目核实）", "weeks": weeks,
                "novelty_check": f"补查关键词「{theme}」，若已有同对象、同方法且直接回答该问题的研究，应缩小范围。",
                "next_step": next_step}
        item["feasibility"] = qualify(item, conditions)
        candidates.append(item)

    independent = [(l, r) for l, r in combinations(findings, 2)
                   if l["document_id"] != r["document_id"] and
                   l["quote"] != r["quote"] and stance(l["quote"]) and stance(r["quote"]) and
                   stance(l["quote"]) != stance(r["quote"])]
    for left, right in independent[:800]:
        common = tokens(left["quote"]) & tokens(right["quote"])
        if len(common) < 3:
            continue
        theme = "、".join(sorted(common, key=lambda x: (-len(x), x))[:5])
        add("跨文献推断", "结论不一致线索", f"两篇文献对近似主题报告不同方向：{theme}", theme,
            [dict(left, role="结果 A"), dict(right, role="潜在相反证据 B")],
            comparison="先核对研究对象、结果指标、测量时间和比较组。相反方向仅为待人工比较线索。")
        if len(gaps) >= 3:
            break

    topic_words = tokens(topic)
    limits.sort(key=lambda quote: -len(topic_words & tokens(quote["quote"])))
    for item in limits:
        theme = target(item["quote"])
        category = dimension(item["quote"])
        target_words = tokens(theme)
        counters = []
        if len(target_words) >= 2:
            for other in findings:
                shared = target_words & tokens(other["quote"])
                if (other["document_id"] != item["document_id"] and len(shared) >= 2
                        and len(shared) / len(target_words) >= 0.6 and MEASURE.search(other["quote"])):
                    counters.append(dict(other, role="可能已覆盖"))
                    break
        if counters:
            add("跨文献推断", category, f"原文局限已有潜在覆盖：{theme}", theme, [item, *counters], covered=True)
        else:
            add("作者明确提出", category, f"原文提示仍待考察：{theme}", theme, [item])

    rank = {"可行": 0, "有条件": 1, "不可行": 2}
    method_words = tokens(conditions.get("methods", ""))
    candidates.sort(key=lambda c: (rank[c["feasibility"]], -len(topic_words & tokens(c["title"])),
                                   -len(method_words & tokens(c["method"])),
                                   -len(next(g["evidence"] for g in gaps if g["id"] == c["gap_id"]))))
    candidates = candidates[:5]
    viable = [c for c in candidates if c["feasibility"] != "不可行"]
    recommended = viable[0] if viable else None
    follow_up = (
        recommended["next_step"] if recommended else
        "确认是否已有可获准使用的数据或公开资料，或扩大可投入时间。" if candidates else
        "补查报告研究对象、方法、结果或明确局限的全文，再更新纳入范围。"
    )
    reason = (
        f"依据 {recommended['gap_id']} 的可回查证据与当前资源条件。"
        f"若资料不可取得或无法投入至少 {recommended['weeks']} 周，应选择其他可行题或暂缓。"
        if recommended else "当前没有满足材料与资源条件的可推荐题。"
    )
    return {"gaps": gaps, "candidates": candidates, "recommendation": recommended["id"] if recommended else None,
            "recommendation_reason": reason, "follow_up": follow_up,
            "method_note": "本机规则筛查。缺口和题目需人工核查，仅代表已纳入文献的证据线索。"}
