import Lean

namespace MIA.Slh

-- The hash oracle uses a fixed address prefix and the current step index.
def reference {α : Type} (hash : Nat → α → α) :
    Nat → Nat → α × Nat → α × Nat
  | 0, _, state => state
  | count + 1, start, state =>
      reference hash count (start + 1) (hash start state.1, start)

def values {α : Type} (hash : Nat → α → α) : Nat → Nat → α → α
  | 0, _, x => x
  | count + 1, start, x => values hash count (start + 1) (hash start x)

def batched {α : Type} (hash : Nat → α → α)
    (count start : Nat) (state : α × Nat) : α × Nat :=
  (values hash count start state.1,
   if count = 0 then state.2 else start + count - 1)

theorem same_value_and_address {α : Type} (hash : Nat → α → α)
    (count start : Nat) (state : α × Nat) :
    reference hash count start state = batched hash count start state := by
  induction count generalizing start state with
  | zero => cases state <;> rfl
  | succ count ih =>
      rw [reference, ih]
      cases count with
      | zero => simp [batched, values]
      | succ n =>
          simp [batched, values]
          omega

#print axioms same_value_and_address

end MIA.Slh
