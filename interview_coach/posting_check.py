# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import string

MINIMUM_WORDS = 150
MINIMUM_ENGLISH_SHARE = 0.15

# no a/in/on/or/as/has/will: same word in French/German/Spanish/Italian
COMMON_ENGLISH_WORDS = frozenset(
    {
        "about",
        "and",
        "are",
        "at",
        "be",
        "by",
        "can",
        "for",
        "from",
        "have",
        "is",
        "it",
        "not",
        "of",
        "our",
        "that",
        "the",
        "their",
        "they",
        "this",
        "to",
        "we",
        "what",
        "which",
        "who",
        "with",
        "would",
        "you",
        "your",
    }
)


class PostingRefused(Exception):
    pass


class EmptyPosting(PostingRefused):
    def __init__(self) -> None:
        super().__init__(
            "The job posting is empty. Paste the full text of the job posting."
        )


class PostingTooShort(PostingRefused):
    def __init__(self) -> None:
        super().__init__(
            f"The job posting is too short to be a job posting "
            f"(under {MINIMUM_WORDS} words). Paste the full text of the job posting."
        )


class PostingNotEnglish(PostingRefused):
    def __init__(self) -> None:
        super().__init__(
            "The job posting is not in English. "
            "The coach only works with English job postings."
        )


def _check_posting(job_posting: str) -> None:
    words = job_posting.lower().split()
    if not words:
        raise EmptyPosting
    if len(words) < MINIMUM_WORDS:
        raise PostingTooShort
    if _english_share(words) < MINIMUM_ENGLISH_SHARE:
        raise PostingNotEnglish


def _english_share(words: list[str]) -> float:
    english = sum(
        word.strip(string.punctuation) in COMMON_ENGLISH_WORDS for word in words
    )
    return english / len(words)
