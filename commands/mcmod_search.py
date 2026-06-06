from html import unescape
from urllib.parse import quote
from urllib.request import Request, urlopen
import re


def search_mcmod(keyword: str, limit: int = 5):
    """先搜索整合包，再搜索其它内容；整合包结果优先展示。"""
    modpack_html_text = _fetch_mcmod_search_page(keyword, filter_type=2)
    normal_html_text = _fetch_mcmod_search_page(keyword)

    results = []
    results.extend(_parse_mcmod_results(modpack_html_text))
    results.extend(_parse_mcmod_results(normal_html_text))

    return _sort_mcmod_results(keyword, results)[:limit]


def _fetch_mcmod_search_page(keyword: str, filter_type: int | None = None):
    search_url = f"https://search.mcmod.cn/s?key={quote(keyword)}"
    if filter_type is not None:
        search_url += f"&filter={filter_type}&mold=0"

    request = Request(
        search_url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0 Safari/537.36"
            )
        },
    )

    with urlopen(request, timeout=10) as response:
        return response.read().decode("utf-8", errors="ignore")


def _parse_mcmod_results(html_text: str):
    results = []
    seen_urls = set()

    # 保留 Mod、整合包、物品/方块等 MC百科主站资料链接；过滤分类页和教程页。
    pattern = re.compile(
        r'<a[^>]+href=["\'](https?://www\.mcmod\.cn/(?!class/category/)(?:class|modpack|item)/\d+\.html)["\'][^>]*>(.*?)</a>',
        re.IGNORECASE | re.DOTALL,
    )
    for url, title_html in pattern.findall(html_text):
        if url in seen_urls:
            continue

        title = _clean_mcmod_text(title_html)
        if not title:
            title = url

        results.append((title, url))
        seen_urls.add(url)

    return results


def _sort_mcmod_results(keyword: str, results):
    keyword_normalized = _normalize_mcmod_text(keyword)
    keyword_parts = [
        _normalize_mcmod_text(part)
        for part in re.split(r"\s+", keyword)
        if part.strip()
    ]

    def score_result(result_with_index):
        index, (title, url) = result_with_index
        title_normalized = _normalize_mcmod_text(title)
        score = 0

        # 最高优先级：整合包。只要搜索结果里存在整合包，就排在 Mod、物品/方块等前面。
        if "/modpack/" in url:
            score += 10000

        # 同一类型内，标题直接包含完整搜索词的结果靠前。
        if keyword_normalized and keyword_normalized in title_normalized:
            score += 1000

        # 搜索词包含多个字段时，同一类型内按标题命中字段数排序。
        if keyword_parts:
            score += sum(80 for part in keyword_parts if part and part in title_normalized)

        # 分数相同时保持 MC百科原始搜索顺序。
        return score, -index

    unique_results = []
    seen_urls = set()
    for result in results:
        if result[1] in seen_urls:
            continue
        unique_results.append(result)
        seen_urls.add(result[1])

    indexed_results = list(enumerate(unique_results))
    sorted_results = sorted(indexed_results, key=score_result, reverse=True)
    return [result for _, result in sorted_results]


def _clean_mcmod_text(text: str):
    text = re.sub(r"<[^>]+>", "", text)
    text = unescape(text).strip()
    text = text.replace("_", "")
    return re.sub(r"\s+", " ", text)


def _normalize_mcmod_text(text: str):
    text = _clean_mcmod_text(text)
    return re.sub(r"[\s\[\]【】()（）:：_\-]+", "", text).lower()
