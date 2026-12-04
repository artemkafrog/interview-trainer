"""Merge overlapping closed intervals and return them in sorted order.

Example: [[1, 3], [2, 6], [8, 10]] -> [[1, 6], [8, 10]].
Intervals that touch at an endpoint count as overlapping.
"""


def merge_intervals(intervals):
    result = []
    for start, end in sorted(intervals):
        if result and start <= result[-1][1]:
            result[-1][1] = max(result[-1][1], end)
        else:
            result.append([start, end])
    return result
