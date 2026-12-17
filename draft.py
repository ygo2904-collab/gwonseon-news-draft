"""Collect headlines from configured public RSS and Atom feeds."""
import argparse
import json
import sys
from urllib.error import URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

ATOM = "{http://www.w3.org/2005/Atom}"
MAX_BYTES = 2 * 1024 * 1024


def web_url(url):
    parsed = urlsplit(url)
    return parsed.scheme in {"https", "http"} and bool(parsed.hostname)


def entries(content, base_url):
    if len(content) > MAX_BYTES:
        raise ValueError("피드가 2MB를 초과합니다.")
    # Reject DTDs before parsing, including in UTF-16/32 feeds.
    if b"\\x00" in content.replace(b"\\x00", b"").upper():
        raise ValueError("DOCTYPE이 포함된 피드는 지원하지 않습니다.")
    root = ElementTree.fromstring(content)
    if root.tag == "rss":
        items = root.findall("./channel/item")
        title_tag, link_tag = "title", "link"
    elif root.tag == ATOM + "feed":
        items = root.findall(ATOM + "entry")
        title_tag, link_tag = ATOM + "title", ATOM + "link"
    else:
        raise ValueError("RSS 2.0 또는 Atom 피드가 필요합니다.")

    for item in items:
        title = " ".join(item.findtext(title_tag, "").split())
        for link in item.findall(link_tag):
            if link.get("rel", "alternate") != "alternate":
                continue
            href = (link.get("href") or link.text or "").strip()
            if not href:
                continue
            url = urljoin(base_url, href)
            if title and web_url(url):
                yield title, url
                break


def collect(sources, keywords):
    seen = set()
    results = []
    failures = 0
    for source in sources:
        try:
            request = Request(source["url"], headers={"User-Agent": "GwonseonNewsDraft/1.0"})
            with urlopen(request, timeout=15) as response:
                items = list(entries(response.read(MAX_BYTES + 1), response.geturl()))
        except (OSError, URLError, ValueError, ElementTree.ParseError) as error:
            failures += 1
            print(f'⚠ {source["name"]}: {error}', file=sys.stderr)
            continue

        for title, url in items:
            if url in seen or (keywords and not any(word in title.casefold() for word in keywords)):
                continue
            seen.add(url)
            results.append((source["name"], title, url))
    return results, failures


def load_config(path):
    with open(path, encoding="utf-8") as file:
        config = json.load(file)
    if not isinstance(config, dict):
        raise ValueError("설정은 JSON 객체여야 합니다.")
    sources = config.get("sources")
    keywords = config.get("keywords", [])
    if not isinstance(sources, list) or not sources:
        raise ValueError("sources에 공식 피드를 한 개 이상 입력하세요.")
    for source in sources:
        if not isinstance(source, dict) or not all(
            isinstance(source.get(key), str) and source[key].strip()
            for key in ("name", "url")
        ) or not web_url(source["url"]):
            raise ValueError("각 출처에는 이름과 HTTP(S) 피드 주소가 필요합니다.")
    if not isinstance(keywords, list) or any(not isinstance(word, str) for word in keywords):
        raise ValueError("keywords는 문자열 목록이어야 합니다.")
    return sources, [word.strip().casefold() for word in keywords if word.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", help="JSON 설정 파일")
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    if args.limit &lt; 1:
        parser.error("--limit은 1 이상이어야 합니다.")
    try:
        sources, keywords = load_config(args.config)
    except (OSError, ValueError) as error:
        parser.exit(2, f"설정 오류: {error}\n")

    articles, failures = collect(sources, keywords)
    if not articles:
        print("초안에 넣을 소식을 수집하지 못했습니다.", file=sys.stderr)
        return 1 if failures else 0
    print("제목: 권선구 생활노트 | 지역 소식 모음\n")
    print("이웃 여러분, 관심 가는 지역 소식을 모아봤어요.")
    for name, title, url in articles[:args.limit]:
        print(f"- {title} ({name})\n  {url}")
    print("\n자세한 내용은 원문에서 확인해 주세요.")
    print("이웃 여러분은 어떤 소식이 가장 궁금하신가요?")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
