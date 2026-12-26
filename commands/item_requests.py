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


def candidates(word):
    word = normalize(word)
    if not word:
        return ()
    if word in ALIASES:
        return ALIASES[word]
    if word in INDEX:
        return tuple(sorted(INDEX[word]))
    if len(word) < 2:
        return ()
    return tuple(sorted({key for text, ids in INDEX.items() if word in text for key in ids}))


@dataclass(frozen=True)
class Pending:
    choices: tuple
    count: int
    unit: str
    source: str
    expires: float

    def describe(self):
        return "、".join(f"{CATALOG[k][2]}({k})" for k in self.choices)


class ItemRequests:
    def __init__(self):
        self.waiting = {}

    def active(self, scope):
        now = monotonic()
        for key in [k for k, p in self.waiting.items() if p.expires <= now]:
            del self.waiting[key]
        return self.waiting.get(scope)

    def resolve(self, scope, source, text, mode, word, suggestion, count, unit):
        pending = self.active(scope)
        if not all(isinstance(v, str) for v in (mode, word, suggestion, unit)):
            return "参数不完整，未建单。"
        if mode == "cancel":
            self.waiting.pop(scope, None)
            return "已取消待确认的物品选择，不影响已提交的审批。"
        if mode == "choose":
            if not pending or source == pending.source:
                return "没有可确认的上一条选择，请重新说明物品和数量。"
            options = candidates(suggestion or word)
            matches = [k for k in pending.choices if k in options]
            if len(matches) != 1:
                return "请追问是哪一种：" + pending.describe()
            key = matches[0]
            count, unit = pending.count, pending.unit
        elif mode == "request":
            if not re.fullmatch(r"[1-9][0-9]?", str(count)) or unit not in ("item", "stack"):
                return "请确认正整数数量和单位（个或组），未建单。"
            count = int(count)
            if count > 64:
                return "模拟审批每单最多 64 个物品。"
            raw = normalize(word)
            if not raw or raw not in normalize(text):
                return "请按玩家本条消息中的原始物品称呼查询，不要自行替换。"
            # 即使模型把“橡木”提前改写成 oak_log，也不跳过歧义确认。
            options = candidates(word)
            exact = raw in ALIASES or raw in INDEX
            if not options and suggestion:
                options = candidates(suggestion)
                exact = False
            if not options or len(options) > 8:
                return "原版库未找到明确物品或候选过多，请玩家补充具体名称。未建单。"
            if len(options) != 1 or not exact:
                self.waiting[scope] = p = Pending(options, count, unit, source, monotonic() + 300)
                return "尚未建单。请用中文简短追问，等待玩家下一条消息确认：" + p.describe()
            key = options[0]
        else:
            return "未知操作，未建单。"
        if key in ("air", "bundle"):
            return "空气或实验性收纳袋不在当前模拟范围。"
        quantity = count * (CATALOG[key][3] if unit == "stack" else 1)
        if quantity > 64:
            return f"换算后是 {quantity} 个，超过单次模拟上限 64，未建单。"
        self.waiting.pop(scope, None)
        return CATALOG[key][2], quantity
