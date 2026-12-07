from count_primes import count_primes


def test_small_cases_by_hand():
    assert [count_primes(n) for n in (0, 2, 3, 10, 30)] == [0, 0, 1, 4, 10]


def test_against_trial_division():
    slow = sum(all(k % d for d in range(2, int(k**0.5) + 1)) for k in range(2, 5000))
    assert count_primes(5000) == slow
