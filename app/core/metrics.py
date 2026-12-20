"""Lightweight Prometheus-compatible metrics collector (zero external dependency)."""

import threading
from collections import Counter


LATENCY_BUCKETS_MS = (5, 10, 25, 50, 100, 250, 500, 1000)


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.search_requests_total = 0
        self.search_zero_results_total = 0
        self.search_cache_hits_total = 0
        self.search_cache_misses_total = 0
        self.ask_requests_total = 0
        self.suggest_requests_total = 0
        self.by_mode: Counter[str] = Counter()
        self.latency_sum_ms = 0.0
        self.latency_count = 0
        self.latency_buckets: Counter[int] = Counter()

    def record_search(self, mode: str, latency_ms: float, result_count: int, cache_hit: bool) -> None:
        with self._lock:
            self.search_requests_total += 1
            self.by_mode[mode] += 1
            if result_count == 0:
                self.search_zero_results_total += 1
            if cache_hit:
                self.search_cache_hits_total += 1
            else:
                self.search_cache_misses_total += 1
            self.latency_sum_ms += latency_ms
            self.latency_count += 1
            for b in LATENCY_BUCKETS_MS:
                if latency_ms <= b:
                    self.latency_buckets[b] += 1

    def record_ask(self) -> None:
        with self._lock:
            self.ask_requests_total += 1

    def record_suggest(self) -> None:
        with self._lock:
            self.suggest_requests_total += 1

    def render_prometheus(self, extra_gauges: dict[str, int | float] | None = None) -> str:
        lines: list[str] = []
        with self._lock:
            lines.extend([
                "# HELP vtu_search_requests_total Total search API requests.",
                "# TYPE vtu_search_requests_total counter",
                f"vtu_search_requests_total {self.search_requests_total}",
                "# HELP vtu_search_zero_results_total Total searches returning zero results.",
                "# TYPE vtu_search_zero_results_total counter",
                f"vtu_search_zero_results_total {self.search_zero_results_total}",
                "# HELP vtu_search_cache_hits_total Total search cache hits.",
                "# TYPE vtu_search_cache_hits_total counter",
                f"vtu_search_cache_hits_total {self.search_cache_hits_total}",
                "# HELP vtu_search_cache_misses_total Total search cache misses.",
                "# TYPE vtu_search_cache_misses_total counter",
                f"vtu_search_cache_misses_total {self.search_cache_misses_total}",
                "# HELP vtu_ask_requests_total Total grounded citation Q&A requests.",
                "# TYPE vtu_ask_requests_total counter",
                f"vtu_ask_requests_total {self.ask_requests_total}",
                "# HELP vtu_suggest_requests_total Total autocomplete suggest requests.",
                "# TYPE vtu_suggest_requests_total counter",
                f"vtu_suggest_requests_total {self.suggest_requests_total}",
                "# HELP vtu_search_requests_by_mode_total Search requests broken down by mode.",
                "# TYPE vtu_search_requests_by_mode_total counter",
            ])
            for mode, count in sorted(self.by_mode.items()):
                lines.append(f'vtu_search_requests_by_mode_total{{mode="{mode}"}} {count}')

            lines.extend([
                "# HELP vtu_search_latency_ms Search request latency histogram in milliseconds.",
                "# TYPE vtu_search_latency_ms histogram",
            ])
            for b in LATENCY_BUCKETS_MS:
                lines.append(f'vtu_search_latency_ms_bucket{{le="{b}"}} {self.latency_buckets[b]}')
            lines.append(f'vtu_search_latency_ms_bucket{{le="+Inf"}} {self.latency_count}')
            lines.append(f"vtu_search_latency_ms_sum {round(self.latency_sum_ms, 3)}")
            lines.append(f"vtu_search_latency_ms_count {self.latency_count}")

        if extra_gauges:
            for name, value in extra_gauges.items():
                lines.append(f"# TYPE {name} gauge")
                lines.append(f"{name} {value}")

        return "\n".join(lines) + "\n"


_METRICS = MetricsRegistry()


def get_metrics() -> MetricsRegistry:
    return _METRICS
