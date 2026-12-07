# The sum of the first n odd numbers

**Claim.** For every integer $n \ge 1$, $1 + 3 + \dots + (2n-1) = n^2$.

**Proof**, by induction on $n$, split into steps that can be checked one at
a time.

1. Base case: for $n = 1$ the left side is $1$ and the right side is $1^2 = 1$.
2. Induction hypothesis: assume $1 + 3 + \dots + (2n-1) = n^2$ for some $n \ge 1$.
3. The $(n+1)$-st odd number is $2(n+1) - 1 = 2n + 1$.
4. So the sum of the first $n+1$ odd numbers is $n^2 + (2n+1)$, by steps 2 and 3.
5. $n^2 + 2n + 1 = (n+1)^2$.
6. Steps 4 and 5 give the claim for $n+1$; by induction it holds for all $n \ge 1$.
