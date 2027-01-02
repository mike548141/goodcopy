"""How the time a function takes grows with its input.

A bound in seconds says as much about the machine as about the code. What the
tests mean is that twice the input takes about twice the time and not four times,
so that is what they ask.
"""
from __future__ import annotations

import gc
import time
from collections.abc import Callable
from typing import Any

#: Between 2, for time that grows with the length, and 4, for its square.
MOST = 3.0


def _takes(run: Callable[[Any], object], given: Any) -> float:
    gc.collect()
    start = time.process_time()
    try:
        run(given)
    except ValueError:          # a refusal is an answer, and has to come as soon
        pass
    return time.process_time() - start


def growth(run: Callable[[Any], object], make: Callable[[int], Any], n: int) -> float:
    """How many times as long ``run`` takes on ``make(2 * n)`` as on ``make(n)``.

    Other work on the machine can slow one run and not the next, so what is
    compared is the quickest of several, and it stops at an answer under ``MOST``.
    """
    short, long = make(n), make(2 * n)
    one = two = float("inf")
    for _ in range(5):
        one = min(one, _takes(run, short))
        two = min(two, _takes(run, long))
        one = min(one, _takes(run, short))
        if two < MOST * one:
            break
    return two / one
