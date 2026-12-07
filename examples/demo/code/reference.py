"""Second implementation, by trial division, written from the sentence
"the number of primes p with p < N" without looking at the sieve."""
import sys

n = int(sys.argv[1])
print(sum(1 for k in range(2, n) if all(k % d for d in range(2, int(k**0.5) + 1))))
