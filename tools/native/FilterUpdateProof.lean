import Lean

namespace MIA.AudioFilter

-- Frequencies are modeled as nonnegative integers in Hz. Multiplication by
-- 100 expresses the same 1% deadband without lossy integer division.
def bypass (hz : Nat) : Bool := decide (19500 ≤ hz)

def distance (a b : Nat) : Nat := (a - b) + (b - a)

def tolerance (lite : Bool) (applied : Nat) : Nat :=
  max 3500 (if lite then applied else 0)

def needsUpdate (lite : Bool) (applied target : Nat) : Bool :=
  if bypass applied then !bypass target
  else if bypass target then true
  else decide (tolerance lite applied < 100 * distance applied target)

def step (lite : Bool) (applied target : Nat) : Nat :=
  if needsUpdate lite applied target then target else applied

theorem bypass_exact (lite : Bool) (applied target : Nat) :
    bypass (step lite applied target) = bypass target := by
  unfold step needsUpdate
  cases ha : bypass applied <;> cases ht : bypass target <;> simp [ha, ht]
  split <;> simp [ha, ht]

theorem active_error_bounded (lite : Bool) (applied target : Nat)
    (active : bypass target = false) :
    100 * distance (step lite applied target) target ≤ tolerance lite applied := by
  cases update : needsUpdate lite applied target with
  | true => simp [step, update, distance]
  | false =>
      have oldActive : bypass applied = false := by
        cases h : bypass applied
        · rfl
        · simp [needsUpdate, h, active] at update
      simp [needsUpdate, oldActive, active] at update
      simpa [step, show needsUpdate lite applied target = false from by
        simp [needsUpdate, oldActive, active, update]] using update

theorem same_applied_cutoff_skips (lite : Bool) (applied : Nat) :
    needsUpdate lite applied applied = false := by
  cases h : bypass applied <;> simp [needsUpdate, h, distance]

theorem both_bypassed_skip (lite : Bool) (applied target : Nat)
    (a : bypass applied = true) (b : bypass target = true) :
    needsUpdate lite applied target = false := by
  simp [needsUpdate, a, b]

theorem lite_update_implies_normal_update (applied target : Nat)
    (h : needsUpdate true applied target = true) :
    needsUpdate false applied target = true := by
  cases a : bypass applied <;> cases b : bypass target <;>
    simp [needsUpdate, a, b, tolerance] at h ⊢
  omega

-- A sequence always compares against the last applied value, so suppressed
-- changes cannot indefinitely accumulate error against the current target.
def run (lite : Bool) (applied : Nat) : List Nat → Nat
  | [] => applied
  | target :: rest => run lite (step lite applied target) rest

theorem run_append_single (lite : Bool) (initial : Nat)
    (targets : List Nat) (target : Nat) :
    run lite initial (targets ++ [target]) = step lite (run lite initial targets) target := by
  induction targets generalizing initial with
  | nil => rfl
  | cons first rest ih => simp [run, ih]

theorem final_bypass_exact (lite : Bool) (initial : Nat)
    (targets : List Nat) (target : Nat) :
    bypass (run lite initial (targets ++ [target])) = bypass target := by
  rw [run_append_single, bypass_exact]

theorem final_error_bounded (lite : Bool) (initial : Nat)
    (targets : List Nat) (target : Nat) (active : bypass target = false) :
    100 * distance (run lite initial (targets ++ [target])) target ≤
      tolerance lite (run lite initial targets) := by
  rw [run_append_single]
  exact active_error_bounded lite (run lite initial targets) target active

#print axioms bypass_exact
#print axioms active_error_bounded
#print axioms lite_update_implies_normal_update
#print axioms final_bypass_exact
#print axioms final_error_bounded

end MIA.AudioFilter
