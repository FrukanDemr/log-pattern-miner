"""Online, bounded-history log template clustering and anomaly signals."""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import asdict, dataclass
import math
from typing import Any

from .normalizer import normalize_tokens

WILDCARD = "<*>"


def _normalized_entropy(values: list[str] | tuple[str, ...] | deque[str]) -> float:
    """Shannon entropy normalized to 0..1 over observed categories."""
    counts = Counter(values)
    categories = len(counts)
    if categories <= 1:
        return 0.0
    total = sum(counts.values())
    entropy = -sum((n / total) * math.log2(n / total) for n in counts.values())
    return min(1.0, entropy / math.log2(categories))


@dataclass(slots=True)
class LogTemplate:
    template_id: str
    tokens: list[str]
    count: int = 0
    first_seen: int = 0
    last_seen: int = 0

    @property
    def text(self) -> str:
        return " ".join(self.tokens)


@dataclass(slots=True)
class LogEvent:
    line_number: int
    source: str
    template_id: str
    template: str
    count: int
    frequency_score: float
    entropy_score: float
    anomaly_score: float
    anomaly: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class TemplateMiner:
    """Group similar normalized log lines while retaining only templates/counts.

    The candidate index is intentionally simple: token count plus first token,
    with an additional bucket for templates whose first token generalized to
    ``<*>``. It is a small online prototype, not a full Drain tree.
    """

    def __init__(
        self,
        *,
        similarity_threshold: float = 0.50,
        anomaly_threshold: float = 0.80,
        window_size: int = 256,
    ) -> None:
        if not 0.0 <= similarity_threshold <= 1.0:
            raise ValueError("similarity_threshold must be between 0 and 1")
        if not 0.0 <= anomaly_threshold <= 1.0:
            raise ValueError("anomaly_threshold must be between 0 and 1")
        if window_size < 1:
            raise ValueError("window_size must be at least 1")

        self.similarity_threshold = similarity_threshold
        self.anomaly_threshold = anomaly_threshold
        self.window_size = window_size
        self.total_events = 0
        self.anomaly_count = 0
        self._templates: dict[str, LogTemplate] = {}
        self._by_length_first: dict[tuple[int, str], list[str]] = defaultdict(list)
        self._wildcard_first: dict[int, list[str]] = defaultdict(list)
        self._recent_ids: deque[str] = deque(maxlen=window_size)

    @property
    def templates(self) -> tuple[LogTemplate, ...]:
        """Templates in creation order; each object contains only masked tokens."""
        return tuple(self._templates.values())

    @staticmethod
    def _match_score(existing: list[str], incoming: list[str]) -> tuple[float, int]:
        if len(existing) != len(incoming):
            return 0.0, 0
        exact_stable_matches = sum(
            1 for old, new in zip(existing, incoming) if old != WILDCARD and old == new
        )
        if exact_stable_matches == 0:
            return 0.0, 0
        compatible = sum(
            1 for old, new in zip(existing, incoming) if old == WILDCARD or old == new
        )
        return compatible / max(1, len(existing)), exact_stable_matches

    def _candidate_ids(self, tokens: list[str]) -> list[str]:
        candidates = self._by_length_first.get((len(tokens), tokens[0]), ())
        wildcard = self._wildcard_first.get(len(tokens), ())
        return list(dict.fromkeys((*candidates, *wildcard)))

    def _find_template(self, tokens: list[str]) -> LogTemplate | None:
        best: tuple[float, int, LogTemplate] | None = None
        for template_id in self._candidate_ids(tokens):
            template = self._templates[template_id]
            score, stable_matches = self._match_score(template.tokens, tokens)
            if score < self.similarity_threshold or stable_matches == 0:
                continue
            candidate = (score, template.count, template)
            if best is None or candidate[:2] > best[:2]:
                best = candidate
        return best[2] if best else None

    def _new_template(self, tokens: list[str], line_number: int) -> LogTemplate:
        template_id = f"T{len(self._templates) + 1:06d}"
        template = LogTemplate(template_id, list(tokens), first_seen=line_number, last_seen=line_number)
        self._templates[template_id] = template
        if tokens[0] == WILDCARD:
            self._wildcard_first[len(tokens)].append(template_id)
        else:
            self._by_length_first[(len(tokens), tokens[0])].append(template_id)
        return template

    def _generalize(self, template: LogTemplate, incoming: list[str]) -> None:
        old_first = template.tokens[0]
        for index, (old, new) in enumerate(zip(template.tokens, incoming)):
            if old != WILDCARD and old != new:
                template.tokens[index] = WILDCARD
        if old_first != WILDCARD and template.tokens[0] == WILDCARD:
            self._wildcard_first[len(template.tokens)].append(template.template_id)

    def parse(self, line: str, *, source: str = "<stdin>") -> LogEvent:
        """Process one line and return its masked template and anomaly signal."""
        line_number = self.total_events + 1
        tokens = normalize_tokens(line)
        template = self._find_template(tokens)
        if template is None:
            template = self._new_template(tokens, line_number)
        else:
            self._generalize(template, tokens)

        # Both signals use only history before this event is added.
        frequency_score = 1.0 / (template.count + 1)
        entropy_score = _normalized_entropy(self._recent_ids)
        anomaly_score = min(1.0, 0.80 * frequency_score + 0.20 * entropy_score)

        template.count += 1
        template.last_seen = line_number
        self.total_events = line_number
        anomaly = anomaly_score >= self.anomaly_threshold
        if anomaly:
            self.anomaly_count += 1
        self._recent_ids.append(template.template_id)

        return LogEvent(
            line_number=line_number,
            source=source,
            template_id=template.template_id,
            template=template.text,
            count=template.count,
            frequency_score=round(frequency_score, 6),
            entropy_score=round(entropy_score, 6),
            anomaly_score=round(anomaly_score, 6),
            anomaly=anomaly,
        )

    def summary(self) -> dict[str, Any]:
        """Return a compact report without retaining input lines."""
        return {
            "lines": self.total_events,
            "templates": len(self._templates),
            "anomalies": self.anomaly_count,
            "template_counts": [
                {"template_id": item.template_id, "count": item.count, "template": item.text}
                for item in sorted(self._templates.values(), key=lambda item: (-item.count, item.template_id))
            ],
        }
