"""Java 1.21.1 游戏规则目录，模型和执行器共用。"""
import re

from .rcon_log import run_logged

RULES = {
    "announceAdvancements": "进度公告",
    "blockExplosionDropDecay": "方块爆炸掉落衰减",
    "commandBlockOutput": "命令方块输出",
    "commandModificationBlockLimit": "命令修改方块上限",
    "disableElytraMovementCheck": "禁用鞘翅移动检查",
    "disableRaids": "禁用袭击",
    "doDaylightCycle": "昼夜循环",
    "doEntityDrops": "非生物实体掉落",
    "doFireTick": "火焰蔓延",
    "doImmediateRespawn": "立即重生",
    "doInsomnia": "幻翼生成",
    "doLimitedCrafting": "限制合成",
    "doMobLoot": "生物战利品",
    "doMobSpawning": "生物自然生成",
    "doPatrolSpawning": "巡逻队生成",
    "doTileDrops": "方块掉落",
    "doTraderSpawning": "流浪商人生成",
    "doVinesSpread": "藤蔓蔓延",
    "doWardenSpawning": "监守者生成",
    "doWeatherCycle": "天气循环",
    "drowningDamage": "溺水伤害",
    "fallDamage": "摔落伤害",
    "fireDamage": "火焰伤害",
    "forgiveDeadPlayers": "原谅死亡玩家",
    "freezeDamage": "冰冻伤害",
    "globalSoundEvents": "全局音效",
    "keepInventory": "死亡保留物品",
    "lavaSourceConversion": "熔岩源再生",
    "logAdminCommands": "管理员命令日志",
    "maxCommandChainLength": "命令链长度上限",
    "maxCommandForkCount": "命令分支上限",
    "maxEntityCramming": "实体挤压上限",
    "mobExplosionDropDecay": "生物爆炸掉落衰减",
    "mobGriefing": "生物破坏",
    "naturalRegeneration": "自然回血",
    "playersNetherPortalCreativeDelay": "创造模式地狱门等待刻数",
    "playersNetherPortalDefaultDelay": "普通模式地狱门等待刻数",
    "playersSleepingPercentage": "玩家睡眠百分比",
    "projectilesCanBreakBlocks": "弹射物破坏方块",
    "randomTickSpeed": "随机刻速度",
    "reducedDebugInfo": "精简调试信息",
    "sendCommandFeedback": "命令反馈",
    "showDeathMessages": "死亡消息",
    "spawnChunkRadius": "出生区块半径",
    "spawnRadius": "出生点散布半径",
    "spectatorsGenerateChunks": "旁观者生成区块",
    "tntExplosionDropDecay": "TNT 爆炸掉落衰减",
    "universalAnger": "普遍愤怒",
    "waterSourceConversion": "水源再生",
}
# 运维范围，不代表各服务端版本的理论极限。
LIMITS = {
    "playersSleepingPercentage": 101, "randomTickSpeed": 100,
    "spawnChunkRadius": 32, "spawnRadius": 10000, "maxEntityCramming": 10000,
    "playersNetherPortalCreativeDelay": 72000, "playersNetherPortalDefaultDelay": 72000,
    "maxCommandChainLength": 65536, "maxCommandForkCount": 65536,
    "commandModificationBlockLimit": 32768,
}


def handle(client, data, server):
    key = data.get("rule")
    if not isinstance(key, str) or key not in RULES:
        return "你想查或改哪条游戏规则？"
    label = RULES[key]
    write = data["action"] == "rule_set"
    value = data.get("value")
    if write:
        if key in LIMITS:
            if type(value) is not int or not 0 <= value <= LIMITS[key]:
                return f"{label}要调到多少？可以填 0 到 {LIMITS[key]} 的整数。"
        elif type(value) is not bool:
            return f"{label}要开启还是关闭？"
        run_logged(client, server, "gamerule", key, str(value).lower())
    # 不凭写指令的回显判断成功，重新查询实际值。
    raw = re.sub("§.", "", run_logged(client, server, "gamerule", key) or "").strip()
    match = re.search(r"(?<!\w)(true|false|-?\d+)\s*[。.]?$", raw, re.I)
    if not match or key.lower() not in raw.lower():
        return f"没查到{label}，这个服可能不支持这条规则。"
    actual = match[1].lower()
    display = {"true": "开启", "false": "关闭"}.get(actual, actual)
    if key == "playersSleepingPercentage":
        display += "%"
    if write and actual != str(value).lower():
        return f"{label}没改成，现在是{display}。"
    return f"{label}现在是{display}。"
