from count_primes import count_primes


def test_small_cases_by_hand():
    assert [count_primes(n) for n in (0, 2, 3, 10, 30)] == [0, 0, 1, 4, 10]
