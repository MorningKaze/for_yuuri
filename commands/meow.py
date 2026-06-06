import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

_cat_api_key = ""
_cat_user_agent = "yuuri"


def configure_cat_api(api_key: str = "", user_agent: str = "yuuri"):
    global _cat_api_key, _cat_user_agent
    _cat_api_key = api_key or ""
    _cat_user_agent = user_agent or "yuuri"


def get_cat_pic_url() -> str:
    """从 TheCatAPI 获取一张猫猫图 URL。"""
    query = urlencode({"api_key": _cat_api_key}) if _cat_api_key else ""
    cat_api_url = "https://api.thecatapi.com/v1/images/search"
    if query:
        cat_api_url = f"{cat_api_url}?{query}"

    request = Request(
        cat_api_url,
        headers={
            "User-Agent": _cat_user_agent,
            "Accept": "application/json",
        },
    )

    with urlopen(request, timeout=10) as response:
        data = json.loads(response.read().decode("utf-8"))

    if not isinstance(data, list) or not data:
        raise ValueError("TheCatAPI 返回为空")

    cat_pic_url = data[0].get("url")
    if not cat_pic_url:
        raise ValueError("TheCatAPI 返回中没有图片 URL")

    return cat_pic_url
