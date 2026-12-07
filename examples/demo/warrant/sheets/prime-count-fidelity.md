# Fidelity check: the prime count

The text says "primes below one million". The question is whether the code
counts exactly that.

- [ ] "Below" means strictly less than N in the code (`sieve` has indices 0..N-1)
- [ ] 0 and 1 are not counted
- [ ] The inner loop starts at i² and that loses no composite
- [ ] The number in the claim is the number the script prints (run it)

By hand: the primes below 30 are 2, 3, 5, 7, 11, 13, 17, 19, 23, 29. Count
them and compare with `count_primes(30)`.
