"""只解释引用回复，不接触游戏或数据库。"""
import asyncio
import json
from pathlib import Path

from astrbot.api import logger


SKILL = Path(__file__).resolve().parents[1] / "skills/minecraft-approval/SKILL.md"


async def interpret_reply(context, origin, request, body):
    try:
        provider = await context.get_current_chat_provider_id(umo=origin)
        response = await asyncio.wait_for(context.llm_generate(
            chat_provider_id=provider,
            system_prompt=SKILL.read_text(encoding="utf-8").split("---", 2)[-1].strip(),
            prompt=json.dumps({"request": request, "reply": body}, ensure_ascii=False),
        ), timeout=15)
        value = response.completion_text.strip()
        if value in ("approve", "reject", "hold", "clarify", "chat"):
            return value
        logger.warning("审批意图返回格式不符")
    except Exception as exc:
        logger.warning(f"审批意图解析失败：{type(exc).__name__}")
    return None
