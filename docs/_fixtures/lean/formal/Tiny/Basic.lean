/-! The sum of the first `n` odd numbers. -/

namespace Tiny

/-- The `i`-th odd number, counting from 1. -/
def oddNum (i : Nat) : Nat := 2 * i - 1

/-- `sumOdd n = oddNum 1 + ... + oddNum n`. -/
def sumOdd : Nat → Nat
  | 0 => 0
  | n + 1 => sumOdd n + oddNum (n + 1)

end Tiny
