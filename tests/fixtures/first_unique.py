"""Return the first character that occurs once, or None if there is none.

Examples: 'swiss' -> 'w', 'aabb' -> None.
"""

from collections import Counter


def first_unique(text):
    counts = Counter(text)
    return next((char for char in text if counts[char] == 1), None)
