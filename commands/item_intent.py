"""只抽取当前发言人的申请；不提供工具、不传入其他群员或完整会话。"""
import asyncio
import json

from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def item_skill():
    """随插件加载规则正文，不依赖全局 Skill 安装或文件执行工具。"""
    path = Path(__file__).resolve().parents[1] / "skills/minecraft-items/SKILL.md"
    text = path.read_text(encoding="utf-8-sig")
    _, marker, instructions = text.partition("\n---\n")
    if not marker or not instructions.strip():
        raise ValueError("missing minecraft-items skill")
    return instructions.strip()


async def parse_intent(context, origin, text, draft, operations=False, pending=None):
    provider = await context.get_current_chat_provider_id(umo=origin)
    data = {"message": text, "draft": draft.describe() if draft else None}
    prompt = item_skill()
    if operations:
        from .game_rules import RULES, LIMITS
        from .mc_players import ALIASES
        data["servers"] = ALIASES
        data["pending_operation"] = pending
        data["rules"] = {k: v + ("（整数）" if k in LIMITS else "（开关）") for k, v in RULES.items()}
        path = Path(__file__).resolve().parents[1] / "skills/minecraft-operations/SKILL.md"
        prompt += "\n" + path.read_text(encoding="utf-8").split("---", 2)[-1]
    response = await asyncio.wait_for(context.llm_generate(
        chat_provider_id=provider, system_prompt=prompt,
        prompt=json.dumps(data, ensure_ascii=False),
    ), timeout=15)
    raw = (response.completion_text or "").strip()
    if raw.startswith("```"):
        raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    obj = json.loads(raw)
    if operations and isinstance(obj, dict) and obj.get("mode") == "ops" and isinstance(obj.get("action"), str):
        return obj
    if not isinstance(obj, dict) or obj.get("mode") not in ("request", "choose", "cancel", "chat"):
        raise ValueError("invalid intent")
    return obj
