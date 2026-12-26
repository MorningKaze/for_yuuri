"""原版 1.21.1 模拟申请；模型解释语义，程序决定候选、数量和归属。"""
import json
import re
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

CATALOG = json.loads(
    (Path(__file__).resolve().parents[1] / "resources/items/vanilla_1.21.1.json").read_text(encoding="utf-8")
)
INDEX = {}
ALIASES = {
    "绿宝": ("emerald",), "水": ("water_bucket",),
    "小黑的蛋": ("enderman_spawn_egg", "ender_pearl"),
    "小黑珍珠": ("ender_pearl",), "小黑眼珠": ("ender_pearl",),
    "末影球": ("ender_pearl",), "钻": ("diamond",),
    "钻镐": ("diamond_pickaxe",), "钻剑": ("diamond_sword",),
    "橡木": ("oak_log", "oak_wood", "oak_planks"),
    "橡木头": ("oak_log", "oak_wood"), "砍树那个": ("oak_log",),
    "六面树皮": ("oak_wood",), "橡木板": ("oak_planks",),
}


def normalize(value):
    return "".join(value.lower().removeprefix("minecraft:").split())


for key, (name, english, label, _) in CATALOG.items():
    for word in (key, name, english, label):
        INDEX.setdefault(normalize(word), set()).add(key)


@dataclass
class Pending:
    choices: tuple
    selected: str
    count: int
    unit: str
    source: str
    expires: float
    reply_id: str = ""

    def describe(self):
        options = "、".join(f"{CATALOG[k][2]}({k})" for k in self.choices)
        item = self.selected or ("待选：" + options if options else "未定")
        return f"物品={item}；数量={self.count or '未定'}；单位={self.unit or '未定'}"

    def question(self):
        if not self.selected:
            labels = "、".join(CATALOG[k][2] for k in self.choices)
            if len(self.choices) == 1:
                question = f"你指的是{labels}吗？"
            elif labels:
                question = f"你要哪一种：{labels}？"
            else:
                question = "能再描述一下用途，或者告诉我具体的原版物品名吗？"
        else:
            label = CATALOG[self.selected][2]
            if not self.count:
                question = f"{label}要多少呀？直接说数字就好。"
            else:
                question = f"{label}是要 {self.count} 个还是 {self.count} 组？"
        return question


class ItemRequests:
    def __init__(self):
        self.waiting = {}

    def active(self, scope):
        now = monotonic()
        for key in [k for k, p in self.waiting.items() if p.expires <= now]:
            del self.waiting[key]
        return self.waiting.get(scope)

    def resolve(self, scope, source, text, mode, word, suggestion, count, unit, quote, amount,
                basis="unknown", alternatives=None):
        """模型解释本轮增量；只合并当前真实发送者的未过期草稿。"""
        old = self.active(scope)
        if not all(isinstance(v, str) for v in (mode, word, suggestion, unit, amount)):
            return "参数不完整，未建单。"
        if not text.strip() or mode not in ("request", "choose", "cancel"):
            return "本条没有有效申请，未建单。"
        if quote is not None and (not old or not old.reply_id or quote != old.reply_id or mode == "request"):
            return "这不是你当前的追问。不会替别人申请；新申请请单独发送。"
        if mode == "cancel":
            self.waiting.pop(scope, None)
            return "已取消本人待确认的草稿，不影响已提交的审批。"
        if old and source == old.source:
            return "请等待玩家下一条回复。"
        if mode == "choose" and not old:
            return "没有本人的有效草稿，请重新说明物品和数量。"
        if mode == "request":
            old = None
        body = normalize(text)
        raw = normalize(word)
        evidence = normalize(amount)
        if old and old.selected and evidence and raw == evidence:
            raw = ""
        if raw and raw not in body:
            if old and old.selected and evidence:
                raw = ""
            else:
                return "物品需要来自本人这条消息，未提交。"
        if evidence and evidence not in body:
            return "数量没有出现在本人本条消息中，未提交。"
        if not re.fullmatch(r"0|[1-9][0-9]?", str(count)) or int(count) > 64:
            return "请提供 1–64 的整数数量。"
        count = int(count)
        if unit not in ("item", "stack", "unknown"):
            return "请确认单位是个还是组。"
        if not old and not raw and not evidence:
            return "请本人说明想申请的物品或数量。"

        selected = old.selected if old else ""
        choices = old.choices if old else ()
        quantity = old.count if old else 0
        measure = old.unit if old else ""
        # 未提供新数量时不接受模型从群聊历史补出的数字。
        if evidence:
            digits = re.findall(r"[0-9]+", evidence)
            if len(digits) > 1 or (digits and int(digits[0]) != count):
                count = 0
            if count:
                quantity = count
            elif not (old and old.count and not old.unit and unit != "unknown"):
                quantity = 0
            if unit != "unknown":
                measure = unit

        if raw:
            proposed = normalize(suggestion)
            if proposed not in CATALOG:
                proposed = ""
            supplied = alternatives if isinstance(alternatives, list) else []
            valid = tuple(dict.fromkeys(
                normalize(k) for k in supplied[:4]
                if isinstance(k, str) and normalize(k) in CATALOG
            ))
            exact = tuple(sorted(INDEX.get(raw, ())))
            aliases = ALIASES.get(raw, ())
            # 优先处理原玩家明确纠正。旧候选只是上下文，不是允许的全部物品。
            if len(exact) == 1 and (basis == "correct" or (len(aliases) < 2 and basis not in ("purpose", "ambiguous"))):
                selected = exact[0]
            elif basis == "purpose" and proposed:
                selected = proposed
            elif basis == "select" and choices:
                matches = [k for k in choices if k in (aliases or exact)]
                if len(matches) == 1:
                    selected = matches[0]
                elif proposed in choices:
                    selected = proposed
                else:
                    return old
            elif basis == "ambiguous" and valid:
                selected, choices = "", valid
            elif len(exact) == 1 and not aliases:
                selected = exact[0]
            elif len(aliases) == 1 and raw != "水":
                selected = aliases[0]
            elif aliases:
                selected, choices = "", aliases
            elif len(exact) > 1 and proposed in exact:
                selected, choices = "", (proposed,)
            elif proposed:
                # 模型仅猜测到的 ID，先让玩家确认；不再用名称子串强制筛选。
                selected, choices = "", (proposed,)
            else:
                selected, choices = "", valid
            if selected:
                choices = ()
        if selected in ("air", "bundle"):
            return "空气或实验性收纳袋不在当前模拟范围。"
        if quantity and not measure:
            measure = "item"
        if not selected or not quantity:
            draft = Pending(choices, selected, quantity, measure, source,
                            monotonic() + 300)
            self.waiting[scope] = draft
            return draft
        total = quantity * (CATALOG[selected][3] if measure == "stack" else 1)
        if total > 64:
            return f"换算后是 {total} 个，超过单次申请上限 64，未建单。"
        self.waiting.pop(scope, None)
        return selected, total
