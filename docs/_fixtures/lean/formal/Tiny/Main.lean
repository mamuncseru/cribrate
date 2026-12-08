import Tiny.Basic

namespace Tiny

/-- The first `n` odd numbers sum to `n ^ 2`. -/
theorem sumOdd_eq (n : Nat) (_h : 1 ≤ n) : sumOdd n = n ^ 2 := by
  induction n with
  | zero => rfl
  | succ k ih =>
    cases k with
    | zero => rfl
    | succ j =>
      rw [sumOdd, ih (Nat.succ_le_succ (Nat.zero_le j)), oddNum]
      simp only [Nat.pow_two, Nat.add_mul, Nat.mul_add]
      omega

/-- The hypotheses can hold: `n = 3` satisfies them, and the theorem applies there. -/
theorem hypotheses_hold : ∃ n, 1 ≤ n ∧ sumOdd n = n ^ 2 :=
  ⟨3, by decide, sumOdd_eq 3 (by decide)⟩

end Tiny
