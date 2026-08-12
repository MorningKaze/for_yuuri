import json
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import quote
from urllib.request import Request, urlopen

from ..utils.sql_ops import SqlOps


_osu_api_key = ""
_osu_user_agent = "yuuri"


def configure_osu_api(api_key: str = "", user_agent: str = "yuuri"):
    global _osu_api_key, _osu_user_agent
    _osu_api_key = api_key or ""
    _osu_user_agent = user_agent or "yuuri"

OSU_HELP = """Foryuuri made by mgKze
/osu bind xxx 绑定 osu! id
/osu unbind 解绑
/osu profile 查询 osu! 信息（仅支持 std）
/osu recent 查询最近游玩数据（24h 内）"""

OSU_RECENT_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <style>
        * { box-sizing: border-box; }
        body {
            margin: 0;
            width: 1080px;
            min-height: 520px;
            font-family: "Microsoft YaHei", "Segoe UI", Arial, sans-serif;
            color: #fff;
            background: #111;
        }
        .card {
            position: relative;
            width: 1080px;
            min-height: 520px;
            overflow: hidden;
            background-image:
                linear-gradient(120deg, rgba(19, 20, 35, 0.92), rgba(42, 21, 56, 0.82)),
                url("{{ cover_url }}");
            background-size: cover;
            background-position: center;
            padding: 34px;
        }
        .glass {
            min-height: 452px;
            border: 1px solid rgba(255, 255, 255, 0.18);
            border-radius: 28px;
            background: rgba(255, 255, 255, 0.12);
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.38);
            backdrop-filter: blur(14px);
            padding: 30px;
        }
        .header {
            display: flex;
            gap: 24px;
            align-items: center;
        }
        .cover {
            width: 210px;
            height: 118px;
            border-radius: 18px;
            object-fit: cover;
            box-shadow: 0 12px 32px rgba(0, 0, 0, 0.42);
        }
        .song { flex: 1; min-width: 0; }
        .title {
            font-size: 34px;
            font-weight: 800;
            line-height: 1.18;
            text-shadow: 0 2px 8px rgba(0, 0, 0, 0.45);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .artist {
            margin-top: 8px;
            color: rgba(255, 255, 255, 0.82);
            font-size: 20px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .meta {
            display: flex;
            gap: 12px;
            margin-top: 16px;
            flex-wrap: wrap;
        }
        .pill {
            padding: 7px 13px;
            border-radius: 999px;
            background: rgba(255, 102, 170, 0.22);
            border: 1px solid rgba(255, 255, 255, 0.16);
            font-size: 16px;
        }
        .main {
            display: grid;
            grid-template-columns: 1fr 230px;
            gap: 24px;
            margin-top: 28px;
        }
        .score-box {
            border-radius: 22px;
            padding: 24px;
            background: rgba(0, 0, 0, 0.28);
        }
        .label {
            color: rgba(255, 255, 255, 0.66);
            font-size: 16px;
            letter-spacing: 0.06em;
            text-transform: uppercase;
        }
        .score {
            margin-top: 6px;
            font-size: 46px;
            font-weight: 900;
            letter-spacing: 0.02em;
        }
        .sub-stats {
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 14px;
            margin-top: 20px;
        }
        .stat {
            border-radius: 16px;
            padding: 14px 16px;
            background: rgba(255, 255, 255, 0.12);
        }
        .stat-name {
            color: rgba(255, 255, 255, 0.62);
            font-size: 14px;
        }
        .stat-value {
            margin-top: 4px;
            font-size: 24px;
            font-weight: 800;
        }
        .rank-box {
            display: flex;
            flex-direction: column;
            justify-content: center;
            align-items: center;
            border-radius: 22px;
            background: linear-gradient(145deg, rgba(255, 102, 170, 0.42), rgba(125, 88, 255, 0.34));
            border: 1px solid rgba(255, 255, 255, 0.18);
        }
        .rank {
            font-size: 92px;
            font-weight: 950;
            line-height: 1;
            text-shadow: 0 8px 28px rgba(0, 0, 0, 0.38);
        }
        .rank-label {
            margin-top: 8px;
            color: rgba(255, 255, 255, 0.72);
            font-size: 16px;
            letter-spacing: 0.08em;
        }
        .hits {
            display: grid;
            grid-template-columns: repeat(6, 1fr);
            gap: 10px;
            margin-top: 22px;
        }
        .hit {
            border-radius: 15px;
            padding: 12px 8px;
            text-align: center;
            background: rgba(0, 0, 0, 0.24);
        }
        .hit-name {
            color: rgba(255, 255, 255, 0.58);
            font-size: 14px;
        }
        .hit-value {
            margin-top: 5px;
            font-size: 22px;
            font-weight: 800;
        }
        .footer {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-top: 24px;
            color: rgba(255, 255, 255, 0.62);
            font-size: 15px;
        }
    </style>
</head>
<body>
<div class="card">
    <div class="glass">
        <div class="header">
            <img class="cover" src="{{ cover_url }}" />
            <div class="song">
                <div class="title">{{ title }}</div>
                <div class="artist">{{ artist }} · {{ version }}</div>
                <div class="meta">
                    <div class="pill">★ {{ difficulty }}</div>
                    <div class="pill">osu!std</div>
                    <div class="pill">Beatmap #{{ beatmap_id }}</div>
                </div>
            </div>
        </div>

        <div class="main">
            <div class="score-box">
                <div class="label">Score</div>
                <div class="score">{{ score }}</div>
                <div class="sub-stats">
                    <div class="stat">
                        <div class="stat-name">Combo</div>
                        <div class="stat-value">{{ maxcombo }}x</div>
                    </div>
                    <div class="stat">
                        <div class="stat-name">Accuracy</div>
                        <div class="stat-value">{{ acc }}%</div>
                    </div>
                </div>
            </div>
            <div class="rank-box">
                <div class="rank">{{ rank }}</div>
                <div class="rank-label">RANK</div>
            </div>
        </div>

        <div class="hits">
            <div class="hit"><div class="hit-name">300</div><div class="hit-value">{{ count300 }}</div></div>
            <div class="hit"><div class="hit-name">激</div><div class="hit-value">{{ countgeki }}</div></div>
            <div class="hit"><div class="hit-name">100</div><div class="hit-value">{{ count100 }}</div></div>
            <div class="hit"><div class="hit-name">喝</div><div class="hit-value">{{ countkatu }}</div></div>
            <div class="hit"><div class="hit-name">50</div><div class="hit-value">{{ count50 }}</div></div>
            <div class="hit"><div class="hit-name">Miss</div><div class="hit-value">{{ countmiss }}</div></div>
        </div>

        <div class="footer">
            <div>Generated by Yuuri~</div>
            <div>osu! id: {{ osu_id }}</div>
        </div>
    </div>
</div>
</body>
</html>
"""


def handle_osu_command(args, qq: str) -> str:
    if not args:
        return OSU_HELP

    sub_command = args[0].lower()

    if sub_command == "bind":
        if len(args) < 2 or not args[1].strip():
            return "请使用 /osu bind xxx 绑定 osu! id~"
        return bind_osu(args[1].strip(), qq)

    if sub_command == "profile":
        return profile_osu(qq)

    if sub_command == "recent":
        return recent_osu(qq)

    if sub_command == "unbind":
        return unbind_osu(qq)

    return OSU_HELP


def bind_osu(osu_id: str, qq: str) -> str:
    with SqlOps() as sql:
        sql.create_tables()

        if sql.is_player_exist(osu_id):
            return "此 osu! id 已被绑定~"

        if sql.find_player_by_qq(qq) != "null":
            return "你的 QQ 已经绑定过了哦~"

        profile = check_profile(osu_id)
        if profile == "null":
            return f"没有找到 osu! id 叫 {osu_id} 的 osu 玩家哦~"
        if not profile:
            return "查询 osu! 玩家信息失败，请稍后再试~"

        if sql.add_osu(osu_id, qq):
            return f"已将你的 QQ {qq} 绑定到 osu! id {osu_id}"
        return "绑定失败!"


def profile_osu(qq: str) -> str:
    with SqlOps() as sql:
        sql.create_tables()
        osu_id = sql.find_player_by_qq(qq)

    if osu_id == "null":
        return "请先使用 /osu bind xxx 指令绑定 osu! id~"

    profile = check_profile(osu_id)
    if profile == "null":
        return f"没有找到 osu! id 叫 {osu_id} 的 osu 玩家哦~"
    if not profile:
        return "查询 osu! 信息失败，请稍后再试~"
    return profile


def recent_osu(qq: str) -> str:
    data = get_recent_render_data(qq)
    if not data.get("ok"):
        return data.get("message", "未查询到最近（24h 内）游玩数据~")

    return (
        f"{data['cover_url']}\n"
        f"歌名: {data['title']}\t难度: {data['difficulty']}*\n"
        f"总分: {data['score']}\t评级: {data['rank']}\n"
        f"300: {data['count300']}\t激: {data['countgeki']}\n"
        f"100: {data['count100']}\t喝: {data['countkatu']}\n"
        f"50:  {data['count50']}\tmiss: {data['countmiss']}\n"
        f"Combo: {data['maxcombo']}\tAcc: {data['acc']}%\n"
        f"Generated by Yuuri~"
    )


def get_recent_render_data(qq: str) -> dict:
    with SqlOps() as sql:
        sql.create_tables()
        osu_id = sql.find_player_by_qq(qq)

    if osu_id == "null":
        return {
            "ok": False,
            "message": "请先使用 /osu bind xxx 指令绑定 osu! id~",
        }

    return check_recent_data(osu_id)


def unbind_osu(qq: str) -> str:
    with SqlOps() as sql:
        sql.create_tables()
        osu_id = sql.find_player_by_qq(qq)

        if osu_id == "null":
            return "你还没有绑定 osu! id~"

        if sql.del_osu(osu_id):
            return "解绑成功~"
        return "解绑失败~"


def check_profile(osu_id: str) -> str:
    try:
        data = _osu_api_get("get_user", {"u": osu_id})
        if not data:
            return "null"

        user = data[0]
        username = user.get("username", "null")
        pp_raw = _int_text(user.get("pp_raw", "0"))
        pp_rank = user.get("pp_rank", "null")
        level = _int_text(user.get("level", "0"))

        return (
            f"玩家ID: {username}\n"
            f"等级: {level}\n"
            f"PP: {pp_raw}\n"
            f"排名: {pp_rank}"
        )
    except Exception:
        return ""


def check_recent(osu_id: str) -> str:
    data = check_recent_data(osu_id)
    if not data.get("ok"):
        return data.get("message", "未查询到最近（24h 内）游玩数据~")

    return (
        f"{data['cover_url']}\n"
        f"歌名: {data['title']}\t难度: {data['difficulty']}*\n"
        f"总分: {data['score']}\t评级: {data['rank']}\n"
        f"300: {data['count300']}\t激: {data['countgeki']}\n"
        f"100: {data['count100']}\t喝: {data['countkatu']}\n"
        f"50:  {data['count50']}\tmiss: {data['countmiss']}\n"
        f"Combo: {data['maxcombo']}\tAcc: {data['acc']}%\n"
        f"Generated by Yuuri~"
    )


def check_recent_data(osu_id: str) -> dict:
    try:
        recent_data = _osu_api_get("get_user_recent", {"u": osu_id})
        if not recent_data:
            return {
                "ok": False,
                "message": "未查询到最近（24h 内）游玩数据~",
            }

        recent = recent_data[0]
        beatmap_id = recent.get("beatmap_id")
        beatmap_data = _osu_api_get("get_beatmaps", {"b": beatmap_id})
        if not beatmap_data:
            return {
                "ok": False,
                "message": "查询谱面信息失败，请稍后再试~",
            }

        beatmap = beatmap_data[0]
        title = beatmap.get("title_unicode") or beatmap.get("title") or "未知曲目"
        artist = beatmap.get("artist_unicode") or beatmap.get("artist") or "未知艺术家"
        version = beatmap.get("version") or "Unknown"
        beatmapset_id = beatmap.get("beatmapset_id")
        difficulty = _round_text(beatmap.get("difficultyrating", "0"), "0.01")

        score = recent.get("score", "0")
        maxcombo = recent.get("maxcombo", "0")
        count50 = recent.get("count50", "0")
        count100 = recent.get("count100", "0")
        count300 = recent.get("count300", "0")
        countmiss = recent.get("countmiss", "0")
        countkatu = recent.get("countkatu", "0")
        countgeki = recent.get("countgeki", "0")
        rank = recent.get("rank", "N/A")
        acc = _calculate_accuracy(count50, count100, count300, countmiss)
        cover_url = f"https://assets.ppy.sh/beatmaps/{beatmapset_id}/covers/cover.jpg"

        return {
            "ok": True,
            "osu_id": osu_id,
            "title": title,
            "artist": artist,
            "version": version,
            "difficulty": difficulty,
            "score": _format_number(score),
            "score_raw": score,
            "rank": rank,
            "count300": count300,
            "countgeki": countgeki,
            "count100": count100,
            "countkatu": countkatu,
            "count50": count50,
            "countmiss": countmiss,
            "maxcombo": maxcombo,
            "acc": acc,
            "cover_url": cover_url,
            "beatmap_id": beatmap_id,
            "beatmapset_id": beatmapset_id,
        }
    except Exception:
        return {
            "ok": False,
            "message": "未查询到最近（24h 内）游玩数据~",
        }


def _osu_api_get(api_name: str, params: dict):
    if not _osu_api_key:
        raise RuntimeError("osu! API key 未配置")

    params = {**params, "k": _osu_api_key}
    query = "&".join(f"{key}={quote(str(value))}" for key, value in params.items())
    request = Request(
        f"https://osu.ppy.sh/api/{api_name}?{query}",
        headers={
            "User-Agent": _osu_user_agent,
            "Accept": "application/json",
        },
    )
    with urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8", errors="ignore"))


def _calculate_accuracy(count50: str, count100: str, count300: str, countmiss: str) -> str:
    c50 = int(count50)
    c100 = int(count100)
    c300 = int(count300)
    cmiss = int(countmiss)
    total_hits = c50 + c100 + c300 + cmiss
    if total_hits == 0:
        return "0.00"

    acc = Decimal(c50 * 50 + c100 * 100 + c300 * 300) / Decimal(total_hits) / Decimal(3)
    return str(acc.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _round_text(value: str, quantize: str) -> str:
    return str(Decimal(value).quantize(Decimal(quantize), rounding=ROUND_HALF_UP))


def _int_text(value: str) -> str:
    return str(int(Decimal(value)))


def _format_number(value: str) -> str:
    try:
        return f"{int(value):,}"
    except Exception:
        return value
