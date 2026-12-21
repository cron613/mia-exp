import Lean

namespace MIA.Mixer

-- Gain is represented by a nonnegative fixed-point integer. `unit` denotes
-- 1.0. The minimum of applicable ducks is equivalent to a bounded fold.
abbrev Duck := Nat × List Nat

def duckAmounts (bus : Nat) (ducks : List Duck) : List Nat :=
  (ducks.filter (fun duck => duck.2.contains bus)).map Prod.fst

def referenceMin (unit : Nat) : List Nat → Nat
  | [] => unit
  | first :: rest => rest.foldl min first

def duckFold (bus accumulator : Nat) (ducks : List Duck) : Nat :=
  ducks.foldl (fun gain duck =>
    if duck.2.contains bus then min gain duck.1 else gain) accumulator

theorem duck_fold_matches_filtered (bus accumulator : Nat) (ducks : List Duck) :
    duckFold bus accumulator ducks = (duckAmounts bus ducks).foldl min accumulator := by
  induction ducks generalizing accumulator with
  | nil => rfl
  | cons first rest ih =>
      simp only [duckFold, duckAmounts] at ih
      cases h : first.2.contains bus <;>
        simp [duckFold, duckAmounts, List.foldl, h, ih]

theorem bounded_min_fold (unit : Nat) (amounts : List Nat)
    (bounded : ∀ amount ∈ amounts, amount ≤ unit) :
    amounts.foldl min unit = referenceMin unit amounts := by
  cases amounts with
  | nil => rfl
  | cons first rest =>
      have h := bounded first (List.mem_cons_self _ _)
      simp [referenceMin, List.foldl, Nat.min_eq_right h]

theorem duck_gain_equivalent (unit bus : Nat) (ducks : List Duck)
    (bounded : ∀ amount ∈ duckAmounts bus ducks, amount ≤ unit) :
    duckFold bus unit ducks = referenceMin unit (duckAmounts bus ducks) := by
  rw [duck_fold_matches_filtered]
  exact bounded_min_fold unit (duckAmounts bus ducks) bounded

def scopedDuck (unit bus : Nat) (duck : Duck) : Nat :=
  if duck.2.contains bus then duck.1 else unit

theorem unrelated_duck_factor_unchanged (unit bus : Nat) (old new : Duck)
    (oldAbsent : old.2.contains bus = false)
    (newAbsent : new.2.contains bus = false) :
    scopedDuck unit bus old = scopedDuck unit bus new := by
  simp [scopedDuck, oldAbsent, newAbsent]

-- The union of the old and new target buses covers every changed factor.
theorem changed_factor_is_affected (unit bus : Nat) (old new : Duck)
    (changed : scopedDuck unit bus old ≠ scopedDuck unit bus new) :
    old.2.contains bus = true ∨ new.2.contains bus = true := by
  cases a : old.2.contains bus <;> cases b : new.2.contains bus <;> simp [a, b]
  exact False.elim (changed (unrelated_duck_factor_unchanged unit bus old new a b))

-- Model the snapshot's bounded fade step using signed fixed-point values.
def advance (delta value target : Int) : Int :=
  value + max (-delta) (min delta (target - value))

theorem settled_snapshot_unchanged (delta target : Int) (nonnegative : 0 ≤ delta) :
    advance delta target target = target := by
  have neg : -delta ≤ 0 := by omega
  simp [advance, Int.min_eq_right nonnegative, Int.max_eq_right neg]

theorem settled_snapshots_unchanged (delta : Int) (targets : List Int)
    (nonnegative : 0 ≤ delta) :
    targets.map (fun target => advance delta target target) = targets := by
  induction targets with
  | nil => rfl
  | cons target rest ih => simp [settled_snapshot_unchanged delta target nonnegative, ih]

-- A repeated target can be suppressed only when the old transition completes
-- no later than the new request. A different target or faster ramp is sent.
def skipRamp (current requested : Int) (oldDeadline newDeadline : Nat) : Bool :=
  decide (current = requested ∧ oldDeadline ≤ newDeadline)

theorem suppressed_ramp_meets_request (current requested : Int)
    (oldDeadline newDeadline : Nat) (skip : skipRamp current requested oldDeadline newDeadline = true) :
    current = requested ∧ oldDeadline ≤ newDeadline := by
  simpa [skipRamp] using skip

theorem faster_ramp_sent (target : Int) (oldDeadline newDeadline : Nat)
    (faster : newDeadline < oldDeadline) :
    skipRamp target target oldDeadline newDeadline = false := by
  have notLater : ¬ oldDeadline ≤ newDeadline := by omega
  simp [skipRamp, notLater]

#print axioms bounded_min_fold
#print axioms duck_fold_matches_filtered
#print axioms duck_gain_equivalent
#print axioms changed_factor_is_affected
#print axioms settled_snapshots_unchanged
#print axioms suppressed_ramp_meets_request
#print axioms faster_ramp_sent

end MIA.Mixer
