"""原版 1.21.1 模拟申请；模型解释语义，程序决定候选、数量和归属。"""
import json
import re
import secrets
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


# 模型提出意图，建单前只核对发言人本条正文，不能从引用或聊天历史借用意愿。
SELF_REQUEST = re.compile(
    r"(?:^|[，。！？,!?、:：])(?:尤莉|机器人)?(?:麻烦|请|能不能|能否|可以|帮忙|再|也|能)*"
    r"(?:给我|发我|送我|赏我|奖励我|帮我申请|我(?:也|还|再)?(?:要|想要|想申请|申请|需要|缺|来)|申请)"
)
COMMENT = re.compile(r"应该是|可能是|大概是|好像是|他说|她说|[他她]要|[他她]的|不要|不用|别给|不想|取消|举例|比如|假如|如果")
AMOUNT = re.compile(r"([0-9]+|[一二两三四五六七八九十百]+)\s*(组|个|把|块|颗|张|桶|只|套|枚|根|瓶|件|本|箱)?")


def intent_problem(text, count, unit, word):
    compact = re.sub(r"\s+", "", text)
    if COMMENT.search(compact) or not SELF_REQUEST.search(compact):
        return "这条消息没有明确本人索要意愿。不要替别人申请，也不要声称已建单。"
    # 排除“三叉戟”等物品名称自身的数字。
    original = re.sub(r"\s+", "", word)
    prefix, sep, suffix = compact.rpartition(original) if original else ("", "", "")
    amounts = AMOUNT.findall(prefix + suffix if sep and prefix else compact)
    if len(amounts) > 1 or re.search(r"[0-9]+\.[0-9]+", compact):
        return "数量有歧义，未建单。请询问一个明确的数量，并请本人重新说明完整请求。"
    if amounts:
        number, measure = amounts[0]
        if number.isascii() and number != str(count):
            return "数量与原话不一致，请确认后重新申请。"
        if measure and (measure == "组") != (unit == "stack"):
            return "单位不一致，请确认按组还是按个。"
    return None


@dataclass(frozen=True)
class Pending:
    choices: tuple
    count: int
    unit: str
    source: str
    expires: float
    tag: str

    def question(self):
        labels = "、".join(CATALOG[k][2] for k in self.choices)
        prefix = "你指的是" if len(self.choices) == 1 else "你要哪一种："
        return f"{prefix}{labels}？请申请人本人回复。〔待选 {self.tag}〕"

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

    def resolve(self, scope, source, text, mode, word, suggestion, count, unit, quote=None):
        pending = self.active(scope)
        if not all(isinstance(v, str) for v in (mode, word, suggestion, unit)):
            return "参数不完整，未建单。"
        if mode == "cancel":
            self.waiting.pop(scope, None)
            return "已取消待确认的物品选择，不影响已提交的审批。"
        if mode == "choose":
            if not pending or source == pending.source:
                return "没有可确认的上一条选择，请重新说明物品和数量。"
            if quote is not None and quote != pending.question():
                return "引用的不是本人这一次的追问，未建单。"
            if SELF_REQUEST.search(text) or COMMENT.search(text) or re.search(r"[0-9一二两三四五六七八九十]+[个组桶]", text):
                return "无法确定是本人选择还是改数量，请本人重新说明完整申请。"
            direct = [k for k in pending.choices if k in candidates(text)]
            options = direct if len(direct) == 1 else candidates(suggestion or word)
            matches = [k for k in pending.choices if k in options]
            if len(matches) != 1:
                return "请追问是哪一种：" + pending.describe()
            key = matches[0]
            count, unit = pending.count, pending.unit
        elif mode == "request":
            if quote and "〔待选 " in quote and not re.search(r"我也(?:想)?要|也给我", text):
                return "引用追问不能发起新申请，请本人单独说清想要的物品。"
            problem = intent_problem(text, count, unit, word)
            if problem:
                return problem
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
            if len(options) != 1 or not exact or raw == "水":
                self.waiting[scope] = p = Pending(
                    options, count, unit, source, monotonic() + 300, secrets.token_hex(4).upper()
                )
                return p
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
