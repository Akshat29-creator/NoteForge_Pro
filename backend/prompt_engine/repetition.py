"""Streaming repetition detector (repeated n-grams or identical non-blank lines)."""

from __future__ import annotations

import re
from collections import Counter


class RepetitionDetector:
    """Watches streamed text incrementally and flags degeneration loops early."""

    def __init__(self, *, ngram_size: int = 8, max_ngram_repeats: int = 3, max_identical_lines: int = 3) -> None:
        self.ngram_size = max(4, ngram_size)
        self.max_ngram_repeats = max(2, max_ngram_repeats)
        self.max_identical_lines = max(2, max_identical_lines)
        self._buf = ""
        self._last_checked_words = 0
        self._ngram_counts: Counter[tuple[str, ...]] = Counter()
        self._line_counts: Counter[str] = Counter()
        self.tripped_reason: str | None = None

    def feed(self, chunk: str) -> str | None:
        """Append chunk; return reason string if repetition loop detected, else None."""
        if self.tripped_reason:
            return self.tripped_reason
        self._buf += chunk

        # Check complete lines
        while "\n" in self._buf:
            line, rest = self._buf.split("\n", 1)
            self._buf = rest
            norm_ln = line.strip()
            if len(norm_ln) >= 20 and norm_ln not in {":::", "```"} and not norm_ln.startswith("|---"):
                self._line_counts[norm_ln] += 1
                if self._line_counts[norm_ln] >= self.max_identical_lines:
                    self.tripped_reason = f"Identical line repeated {self._line_counts[norm_ln]} times"
                    return self.tripped_reason
            self._check_ngrams(norm_ln)
            if self.tripped_reason:
                return self.tripped_reason

        # Also catch single-paragraph runaway n-grams without newlines
        if len(self._buf) > 240:
            self._check_ngrams(self._buf)
        return self.tripped_reason

    def _check_ngrams(self, text: str) -> None:
        words = re.findall(r"[a-zA-Z0-9_]+", text.lower())
        if len(words) < self.ngram_size:
            return
        n = self.ngram_size
        for i in range(len(words) - n + 1):
            ng = tuple(words[i : i + n])
            self._ngram_counts[ng] += 1
            if self._ngram_counts[ng] >= self.max_ngram_repeats:
                self.tripped_reason = f"Repeated {n}-gram detected ({self._ngram_counts[ng]}x)"
                return


def detect_repetition(text: str, *, ngram_size: int = 8, max_ngram_repeats: int = 3, max_identical_lines: int = 3) -> str | None:
    det = RepetitionDetector(ngram_size=ngram_size, max_ngram_repeats=max_ngram_repeats, max_identical_lines=max_identical_lines)
    return det.feed(text + "\n")
