"""Count lines, words, characters and sentences in a text, estimate reading time, and list
the most frequent words.

A word is a run of letters or digits, with inner apostrophes kept (``don't`` is one word).
Sentences are split at ``.``, ``!`` and ``?``, so abbreviations like "e.g." over-count.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from _common import EXIT_OK, ensure_utf8_output, fail, int_range, make_parser, read_text

WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
SENTENCE_END = re.compile(r"[.!?]+")


@dataclass(frozen=True)
class TextStats:
    lines: int
    words: int
    characters: int
    characters_no_spaces: int
    sentences: int
    unique_words: int
    average_word_length: float
    most_common: list[tuple[str, int]]


def analyze_text(text: str, top: int = 10) -> TextStats:
    words = [word.lower() for word in WORD.findall(text)]
    sentences = [part for part in SENTENCE_END.split(text) if WORD.search(part)]
    return TextStats(
        lines=len(text.splitlines()),
        words=len(words),
        characters=len(text),
        characters_no_spaces=sum(not char.isspace() for char in text),
        sentences=len(sentences),
        unique_words=len(set(words)),
        average_word_length=round(sum(map(len, words)) / len(words), 1) if words else 0.0,
        most_common=Counter(words).most_common(top),
    )


def reading_time(word_count: int, words_per_minute: int = 200) -> str:
    if word_count == 0:
        return "nothing to read"
    minutes = math.ceil(word_count / words_per_minute)
    return "about 1 minute" if minutes == 1 else f"about {minutes} minutes"


def main(argv: Sequence[str] | None = None) -> int:
    ensure_utf8_output()
    parser = make_parser(__file__, __doc__ or "")
    parser.add_argument("file", help="text file, or - for standard input")
    parser.add_argument(
        "--top", type=int_range(0, 1000), default=10, help="frequent words to list (default: 10)"
    )
    parser.add_argument(
        "--wpm", type=int_range(1, 2000), default=200, help="reading speed (default: 200)"
    )
    args = parser.parse_args(argv)

    try:
        text = read_text(args.file)
    except (OSError, UnicodeDecodeError) as error:
        return fail(parser, f"cannot read {args.file}: {error}")

    stats = analyze_text(text, args.top)
    print(f"Lines:            {stats.lines}")
    print(f"Words:            {stats.words}")
    print(f"Unique words:     {stats.unique_words}")
    print(f"Characters:       {stats.characters} ({stats.characters_no_spaces} without spaces)")
    print(f"Sentences:        {stats.sentences}")
    print(f"Avg word length:  {stats.average_word_length}")
    print(f"Reading time:     {reading_time(stats.words, args.wpm)}")
    if stats.most_common:
        print("\nMost common words:")
        for word, count in stats.most_common:
            print(f"  {word:<15} {count}")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
