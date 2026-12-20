"""Robots.txt compliance checker."""

from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser


class RobotsChecker:
    """Caches and evaluates robots.txt rules per domain."""

    def __init__(self, user_agent: str) -> None:
        self.user_agent = user_agent
        self._parsers: dict[str, RobotFileParser] = {}

    def load_text(self, base_url: str, robots_text: str) -> None:
        domain = urlparse(base_url).netloc.lower()
        parser = RobotFileParser()
        parser.parse(robots_text.splitlines())
        self._parsers[domain] = parser

    def is_allowed(self, url: str) -> bool:
        domain = urlparse(url).netloc.lower()
        parser = self._parsers.get(domain)
        if parser is None:
            # No robots.txt loaded: allow conservatively only when caller enables crawling
            return True
        return parser.can_fetch(self.user_agent, url) or parser.can_fetch("*", url)

    def get_crawl_delay(self, base_url: str) -> float | None:
        domain = urlparse(base_url).netloc.lower()
        parser = self._parsers.get(domain)
        if parser is None:
            return None
        delay = parser.crawl_delay(self.user_agent)
        if delay is None:
            delay = parser.crawl_delay("*")
        return float(delay) if delay is not None else None
