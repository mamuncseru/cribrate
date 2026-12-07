"""Number of primes below N by the sieve of Eratosthenes."""
import sys


def count_primes(n: int) -> int:
    if n < 3:
        return 0
    sieve = bytearray([1]) * n
    sieve[0] = sieve[1] = 0
    for i in range(2, int(n**0.5) + 1):
        if sieve[i]:
            sieve[i * i::i] = bytearray(len(range(i * i, n, i)))
    return sum(sieve)


if __name__ == "__main__":
    print(count_primes(int(sys.argv[1]) if len(sys.argv) > 1 else 10**6))
