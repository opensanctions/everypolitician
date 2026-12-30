import random
import threading
import time

import pytest

from pepkit.parallel import parallel_map


def test_results_follow_input_order() -> None:
    def slow(n: int) -> int:
        time.sleep(random.random() / 100)
        return n * 2

    assert list(parallel_map(slow, range(100), workers=8)) == [
        n * 2 for n in range(100)
    ]


def test_first_error_stops_remaining_calls() -> None:
    called: list[int] = []
    lock = threading.Lock()

    def fail_on_three(n: int) -> int:
        with lock:
            called.append(n)
        if n == 3:
            raise ValueError(n)
        time.sleep(0.01)
        return n

    with pytest.raises(ValueError, match="3"):
        list(parallel_map(fail_on_three, range(1000), workers=2))
    assert len(called) < 1000
