import Lean

namespace MIA

/-
The C kernel has a sorted array of x coordinates. The predicate `p i` says
that point i is at or to the right of the requested position. Index n is a
sentinel for the case where the position is beyond the final point.
-/
def MonotonePredicate (p : Nat → Bool) : Prop :=
  ∀ i j, i ≤ j → p i = true → p j = true

def FirstTrue (p : Nat → Bool) (index : Nat) : Prop :=
  p index = true ∧ ∀ i, i < index → p i = false

-- A fuel-bounded model of the C while-loop. A width-sized fuel is sufficient.
def binaryIndex (p : Nat → Bool) (lo hi : Nat) : Nat → Nat
  | 0 => lo
  | fuel + 1 =>
      if lo < hi then
        let mid := lo + (hi - lo) / 2
        if p mid then binaryIndex p lo mid fuel
        else binaryIndex p (mid + 1) hi fuel
      else lo

-- Unbounded recurrence of the C while-loop. Lean checks termination using
-- the same interval-width decrease used by the implementation.
def binaryLoop (p : Nat → Bool) (lo hi : Nat) : Nat :=
  if h : lo < hi then
    let mid := lo + (hi - lo) / 2
    if p mid then binaryLoop p lo mid else binaryLoop p (mid + 1) hi
  else lo
termination_by hi - lo
decreasing_by all_goals simp_wf <;> omega

-- A model of the original sequential search.
def linearIndex (p : Nat → Bool) (i : Nat) : Nat → Nat
  | 0 => i
  | fuel + 1 => if p i then i else linearIndex p (i + 1) fuel

theorem mid_in_bounds (lo hi : Nat) (h : lo < hi) :
    lo ≤ lo + (hi - lo) / 2 ∧ lo + (hi - lo) / 2 < hi := by
  omega

-- Interleaved storage contains two doubles per point (x and y).
theorem midpoint_access_in_bounds (lo hi n : Nat) (h : lo < hi) (limit : hi ≤ n) :
    2 * (lo + (hi - lo) / 2) + 1 < 2 * n := by
  have bounds := mid_in_bounds lo hi h
  omega

theorem interpolation_access_in_bounds (n index : Nat)
    (positive : 0 < index) (limit : index < n) :
    2 * (index - 1) + 1 < 2 * n ∧ 2 * index + 1 < 2 * n := by
  omega

theorem binary_loop_matches_fuel (p : Nat → Bool) (fuel lo hi : Nat)
    (order : lo ≤ hi) (width : hi - lo ≤ fuel) :
    binaryLoop p lo hi = binaryIndex p lo hi fuel := by
  induction fuel generalizing lo hi with
  | zero =>
      have eq : lo = hi := by omega
      subst hi
      rw [binaryLoop, binaryIndex]
      simp
  | succ fuel ih =>
      rw [binaryLoop, binaryIndex]
      by_cases h : lo < hi
      · let mid := lo + (hi - lo) / 2
        have bounds := mid_in_bounds lo hi h
        by_cases yes : p mid = true
        · have result := ih lo mid bounds.1 (by omega)
          simpa [h, mid, yes] using result
        · have no : p mid = false := by cases eq : p mid <;> simp_all
          have result := ih (mid + 1) hi (by omega) (by omega)
          simpa [h, mid, no] using result
      · simp [h]

theorem binary_first (p : Nat → Bool) (mono : MonotonePredicate p)
    (fuel lo hi : Nat) (order : lo ≤ hi) (width : hi - lo ≤ fuel)
    (left : ∀ i, i < lo → p i = false) (right : p hi = true) :
    FirstTrue p (binaryIndex p lo hi fuel) := by
  induction fuel generalizing lo hi with
  | zero =>
      have eq : lo = hi := by omega
      subst hi
      exact ⟨right, left⟩
  | succ fuel ih =>
      by_cases h : lo < hi
      · let mid := lo + (hi - lo) / 2
        have bounds : lo ≤ mid ∧ mid < hi := mid_in_bounds lo hi h
        by_cases yes : p mid = true
        · have smaller : mid - lo ≤ fuel := by omega
          have result := ih lo mid bounds.1 smaller left yes
          simpa [binaryIndex, h, mid, yes] using result
        · have no : p mid = false := by cases eq : p mid <;> simp_all
          have newLeft : ∀ i, i < mid + 1 → p i = false := by
            intro i bound
            by_cases earlier : p i = true
            · have impossible := mono i mid (by omega) earlier
              rw [no] at impossible
              contradiction
            · cases eq : p i <;> simp_all
          have smaller : hi - (mid + 1) ≤ fuel := by omega
          have result := ih (mid + 1) hi (by omega) smaller newLeft right
          simpa [binaryIndex, h, mid, no] using result
      · have eq : lo = hi := by omega
        subst hi
        simpa [binaryIndex] using (show FirstTrue p lo from ⟨right, left⟩)

theorem linear_first (p : Nat → Bool) (fuel lo hi : Nat)
    (order : lo ≤ hi) (width : hi - lo ≤ fuel)
    (left : ∀ i, i < lo → p i = false) (right : p hi = true) :
    FirstTrue p (linearIndex p lo fuel) := by
  induction fuel generalizing lo hi with
  | zero =>
      have eq : lo = hi := by omega
      subst hi
      exact ⟨right, left⟩
  | succ fuel ih =>
      by_cases yes : p lo = true
      · simpa [linearIndex, yes] using (show FirstTrue p lo from ⟨yes, left⟩)
      · have no : p lo = false := by cases eq : p lo <;> simp_all
        have strict : lo < hi := by
          by_cases h : lo < hi
          · exact h
          · have eq : lo = hi := by omega
            rw [eq] at no
            rw [right] at no
            contradiction
        have newLeft : ∀ i, i < lo + 1 → p i = false := by
          intro i bound
          by_cases earlier : i < lo
          · exact left i earlier
          · have eq : i = lo := by omega
            simpa [eq] using no
        have result := ih (lo + 1) hi (by omega) (by omega) newLeft right
        simpa [linearIndex, no] using result

theorem first_true_unique (p : Nat → Bool) (i j : Nat)
    (a : FirstTrue p i) (b : FirstTrue p j) : i = j := by
  by_cases eq : i = j
  · exact eq
  · by_cases h : i < j
    · have bad := b.2 i h
      rw [a.1] at bad
      contradiction
    · have reverse : j < i := by omega
      have bad := a.2 j reverse
      rw [b.1] at bad
      contradiction

-- The native C implementation checks point zero and begins at index one.
def cIndex (p : Nat → Bool) (n : Nat) : Nat :=
  if p 0 then 0 else binaryIndex p 1 n n

def cWhileIndex (p : Nat → Bool) (n : Nat) : Nat :=
  if p 0 then 0 else binaryLoop p 1 n

theorem c_search_equivalent (p : Nat → Bool) (n : Nat)
    (nonempty : 1 ≤ n) (mono : MonotonePredicate p) (sentinel : p n = true) :
    cIndex p n = linearIndex p 0 n := by
  have scan := linear_first p n 0 n (by omega) (by omega)
    (by intro i h; omega) sentinel
  by_cases first : p 0 = true
  · have zeroFirst : FirstTrue p 0 := ⟨first, by intro i h; omega⟩
    have result := first_true_unique p 0 (linearIndex p 0 n) zeroFirst scan
    simpa [cIndex, first] using result
  · have no : p 0 = false := by cases eq : p 0 <;> simp_all
    have left : ∀ i, i < 1 → p i = false := by
      intro i bound
      have eq : i = 0 := by omega
      simpa [eq] using no
    have binary := binary_first p mono n 1 n nonempty (by omega) left sentinel
    have result := first_true_unique p (binaryIndex p 1 n n) (linearIndex p 0 n) binary scan
    simpa [cIndex, no] using result

-- CPython's bisect_left fallback searches the full interval [0, n].
theorem c_bisect_equivalent (p : Nat → Bool) (n : Nat)
    (nonempty : 1 ≤ n) (mono : MonotonePredicate p) (sentinel : p n = true) :
    cIndex p n = binaryIndex p 0 n n := by
  have scan := linear_first p n 0 n (by omega) (by omega)
    (by intro i h; omega) sentinel
  have bisect := binary_first p mono n 0 n (by omega) (by omega)
    (by intro i h; omega) sentinel
  rw [c_search_equivalent p n nonempty mono sentinel]
  exact first_true_unique p (linearIndex p 0 n) (binaryIndex p 0 n n) scan bisect

theorem c_while_equivalent (p : Nat → Bool) (n : Nat)
    (nonempty : 1 ≤ n) (mono : MonotonePredicate p) (sentinel : p n = true) :
    cWhileIndex p n = linearIndex p 0 n := by
  have loop := binary_loop_matches_fuel p n 1 n nonempty (by omega)
  unfold cWhileIndex
  rw [loop]
  exact c_search_equivalent p n nonempty mono sentinel

-- Both implementations interpolate using the selected adjacent points.
def interpolation (points : Nat → Float × Float) (n index : Nat) (x : Float) : Float :=
  if index = 0 then (points 0).2
  else if n ≤ index then (points (n - 1)).2
  else
    let a := points (index - 1)
    let b := points index
    let t := (x - a.1) / (b.1 - a.1)
    a.2 + (b.2 - a.2) * t

theorem interpolation_equivalent (p : Nat → Bool) (points : Nat → Float × Float)
    (n : Nat) (x : Float) (nonempty : 1 ≤ n)
    (mono : MonotonePredicate p) (sentinel : p n = true) :
    interpolation points n (cIndex p n) x =
      interpolation points n (linearIndex p 0 n) x := by
  rw [c_search_equivalent p n nonempty mono sentinel]

inductive Property where
  | gain | pan | cutoff | distance

structure CurveInput where
  property : Property
  points : Nat → Float × Float
  predicate : Nat → Bool
  count : Nat
  position : Float

structure ControlState where
  gain : Float
  pan : Float
  cutoff : Float
  distance : Float

def ValidCurve (c : CurveInput) : Prop :=
  1 ≤ c.count ∧ MonotonePredicate c.predicate ∧ c.predicate c.count = true

def nativeCurve (c : CurveInput) : Float :=
  interpolation c.points c.count (cWhileIndex c.predicate c.count) c.position

def pythonCurve (c : CurveInput) : Float :=
  interpolation c.points c.count (linearIndex c.predicate 0 c.count) c.position

theorem native_curve_equivalent (c : CurveInput) (valid : ValidCurve c) :
    nativeCurve c = pythonCurve c := by
  unfold nativeCurve pythonCurve
  rw [c_while_equivalent c.predicate c.count valid.1 valid.2.1 valid.2.2]

def applyControl (state : ControlState) (property : Property) (value : Float) : ControlState :=
  match property with
  | .gain => { state with gain := state.gain * value }
  | .pan => { state with pan := value }
  | .cutoff => { state with cutoff := value }
  | .distance => { state with distance := value }

def nativeFold : List CurveInput → ControlState → ControlState
  | [], state => state
  | c :: tail, state => nativeFold tail (applyControl state c.property (nativeCurve c))

def pythonFold : List CurveInput → ControlState → ControlState
  | [], state => state
  | c :: tail, state => pythonFold tail (applyControl state c.property (pythonCurve c))

theorem native_fold_equivalent (curves : List CurveInput) (state : ControlState)
    (valid : ∀ c ∈ curves, ValidCurve c) : nativeFold curves state = pythonFold curves state := by
  induction curves generalizing state with
  | nil => rfl
  | cons c tail ih =>
      have first := valid c (by simp)
      have rest : ∀ d ∈ tail, ValidCurve d := by
        intro d member
        exact valid d (by simp [member])
      simp only [nativeFold, pythonFold, native_curve_equivalent c first]
      exact ih _ rest

def clampFloat (value low high : Float) : Float :=
  if value < low then low else if high < value then high else value

def finishControls (state : ControlState) (attack release duration age : Float) : Float × Float × Float :=
  let gain := if attack == 0 then state.gain else state.gain * clampFloat (age / attack) 0 1
  let gain := if release == 0 then gain else gain * clampFloat ((duration - age) / release) 0 1
  let gain := gain / (1 + 0.22 * state.distance)
  (clampFloat gain 0 1, state.pan, clampFloat state.cutoff 80 20000)

theorem native_controls_equivalent (curves : List CurveInput) (state : ControlState)
    (attack release duration age : Float) (valid : ∀ c ∈ curves, ValidCurve c) :
    finishControls (nativeFold curves state) attack release duration age =
      finishControls (pythonFold curves state) attack release duration age := by
  rw [native_fold_equivalent curves state valid]

-- Model of the number of iterations, rather than a machine-specific duration.
def binarySteps (p : Nat → Bool) (lo hi : Nat) : Nat → Nat
  | 0 => 0
  | fuel + 1 =>
      if lo < hi then
        let mid := lo + (hi - lo) / 2
        1 + (if p mid then binarySteps p lo mid fuel
             else binarySteps p (mid + 1) hi fuel)
      else 0

theorem interval_halves (lo hi : Nat) (h : lo < hi) :
    (lo + (hi - lo) / 2) - lo ≤ (hi - lo) / 2 ∧
    hi - (lo + (hi - lo) / 2 + 1) ≤ (hi - lo) / 2 := by
  omega

-- An initial width smaller than 2^k always takes at most k iterations.
theorem binary_steps_bound (p : Nat → Bool) (k fuel lo hi : Nat)
    (width : hi - lo < 2 ^ k) : binarySteps p lo hi fuel ≤ k := by
  induction k generalizing fuel lo hi with
  | zero =>
      have h : ¬lo < hi := by simp at width; omega
      cases fuel <;> simp [binarySteps, h]
  | succ k ih =>
      cases fuel with
      | zero => simp [binarySteps]
      | succ fuel =>
          by_cases h : lo < hi
          · let mid := lo + (hi - lo) / 2
            have left : mid - lo < 2 ^ k := by omega
            have right : hi - (mid + 1) < 2 ^ k := by omega
            by_cases yes : p mid = true
            · have result := ih fuel lo mid left
              simp [mid] at result
              simp [binarySteps, h, mid, yes]
              omega
            · have no : p mid = false := by cases eq : p mid <;> simp_all
              have result := ih fuel (mid + 1) hi right
              simp [mid] at result
              simp [binarySteps, h, mid, no]
              omega
          · simp [binarySteps, h]

theorem bound_512 (p : Nat → Bool) : binarySteps p 1 512 512 ≤ 9 := by
  exact binary_steps_bound p 9 512 1 512 (by decide)

theorem bound_4096 (p : Nat → Bool) : binarySteps p 1 4096 4096 ≤ 12 := by
  exact binary_steps_bound p 12 4096 1 4096 (by decide)

def cChecks (p : Nat → Bool) (n : Nat) : Nat :=
  1 + (if p 0 then 0 else binarySteps p 1 n n)

theorem c_checks_512 (p : Nat → Bool) : cChecks p 512 ≤ 10 := by
  by_cases h : p 0 = true
  · simp [cChecks, h]
  · have no : p 0 = false := by cases eq : p 0 <;> simp_all
    have bound := bound_512 p
    simp [cChecks, no]
    omega

theorem c_checks_4096 (p : Nat → Bool) : cChecks p 4096 ≤ 13 := by
  by_cases h : p 0 = true
  · simp [cChecks, h]
  · have no : p 0 = false := by cases eq : p 0 <;> simp_all
    have bound := bound_4096 p
    simp [cChecks, no]
    omega

-- Sequential scanning visits every point when the target lies beyond the array.
def linearChecks (p : Nat → Bool) (start : Nat) : Nat → Nat
  | 0 => 0
  | fuel + 1 => 1 + (if p start then 0 else linearChecks p (start + 1) fuel)

theorem linear_worst_case (p : Nat → Bool) (start fuel : Nat)
    (miss : ∀ i, start ≤ i → i < start + fuel → p i = false) :
    linearChecks p start fuel = fuel := by
  induction fuel generalizing start with
  | zero => simp [linearChecks]
  | succ fuel ih =>
      have first := miss start (by omega) (by omega)
      have rest : ∀ i, start + 1 ≤ i → i < start + 1 + fuel → p i = false := by
        intro i lower upper
        exact miss i (by omega) (by omega)
      have remaining := ih (start + 1) rest
      simp [linearChecks, first, remaining, Nat.add_comm]

theorem worst_512 (p : Nat → Bool) (miss : ∀ i, i < 512 → p i = false) :
    linearChecks p 0 512 = 512 := by
  exact linear_worst_case p 0 512 (by intro i _ upper; exact miss i (by omega))

theorem worst_4096 (p : Nat → Bool) (miss : ∀ i, i < 4096 → p i = false) :
    linearChecks p 0 4096 = 4096 := by
  exact linear_worst_case p 0 4096 (by intro i _ upper; exact miss i (by omega))

#print axioms c_search_equivalent
#print axioms c_bisect_equivalent
#print axioms c_while_equivalent
#print axioms interpolation_equivalent
#print axioms native_controls_equivalent
#print axioms binary_steps_bound
#print axioms linear_worst_case

end MIA
