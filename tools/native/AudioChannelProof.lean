import Lean

namespace MIA.AudioChannel

abbrev Voice := Nat × Nat  -- bus, channel

def busy (channel : Nat) (voices : List Voice) : Bool :=
  voices.any (fun voice => voice.2 == channel)

def busVoices (bus : Nat) (voices : List Voice) : List Voice :=
  voices.filter (fun voice => voice.1 == bus)

theorem busy_same_bus (bus channel : Nat) (voices : List Voice)
    (disjoint : ∀ voice ∈ voices, voice.2 = channel → voice.1 = bus) :
    busy channel (busVoices bus voices) = busy channel voices := by
  induction voices with
  | nil => rfl
  | cons voice rest ih =>
      have tail : ∀ v ∈ rest, v.2 = channel → v.1 = bus := by
        intro v mem eq
        exact disjoint v (List.mem_cons_of_mem _ mem) eq
      have same := ih tail
      simp only [busy, busVoices] at same
      by_cases hb : voice.1 = bus
      · simp [busVoices, busy, hb, same]
      · have hc : voice.2 ≠ channel := by
          intro eq
          exact hb (disjoint voice (List.mem_cons_self _ _) eq)
        have hc' := (beq_eq_false_iff_ne voice.2 channel).2 hc
        simp [busVoices, busy, hb, hc', same]

def firstFree (pool : List Nat) (voices : List Voice) (retiring : List Nat) : Option Nat :=
  pool.find? (fun channel => !(busy channel voices || retiring.contains channel))

theorem allocation_equivalent (bus : Nat) (pool : List Nat) (voices : List Voice)
    (retiring : List Nat)
    (disjoint : ∀ channel ∈ pool, ∀ voice ∈ voices, voice.2 = channel → voice.1 = bus) :
    firstFree pool (busVoices bus voices) retiring = firstFree pool voices retiring := by
  induction pool with
  | nil => rfl
  | cons channel rest ih =>
      have current := busy_same_bus bus channel voices (disjoint channel (List.mem_cons_self _ _))
      have tail := ih (by
        intro ch mem
        exact disjoint ch (List.mem_cons_of_mem _ mem))
      unfold firstFree at tail
      simp at tail
      simp [firstFree, List.find?, current, tail]

-- Times use milliseconds. Only confirmed, unpaused loops can defer polling.
def shouldPoll (paused looping seen : Bool) (now deadline : Nat) : Bool :=
  !paused && !(looping && seen && decide (now < deadline))

theorem finite_polls (seen : Bool) (now deadline : Nat) :
    shouldPoll false false seen now deadline = true := by
  simp [shouldPoll]

theorem unconfirmed_polls (looping : Bool) (now deadline : Nat) :
    shouldPoll false looping false now deadline = true := by
  simp [shouldPoll]

theorem paused_skips (looping seen : Bool) (now deadline : Nat) :
    shouldPoll true looping seen now deadline = false := by
  simp [shouldPoll]

theorem confirmed_loop_polls_by_deadline (last now : Nat) (due : last + 250 ≤ now) :
    shouldPoll false true true now (last + 250) = true := by
  have notEarly : ¬ now < last + 250 := by omega
  simp [shouldPoll, notEarly]

theorem confirmed_loop_skips_before_deadline (last now : Nat) (early : now < last + 250) :
    shouldPoll false true true now (last + 250) = false := by
  simp [shouldPoll, early]

-- A decoded variant is compatible when its sequence of samples equals that
-- of the source decoder. File hashes establish identity in the runtime;
-- generation checks sample equality independently.
def chooseSamples {α : Type} (verified : Bool) (source pcm : List α) : List α :=
  if verified then pcm else source

theorem decoded_samples_equivalent {α : Type} (verified : Bool) (source pcm : List α)
    (compatible : verified = true → pcm = source) :
    chooseSamples verified source pcm = source := by
  cases h : verified <;> simp [chooseSamples, h, compatible]

def repeatSamples {α : Type} (samples : List α) : Nat → List α
  | 0 => []
  | n + 1 => samples ++ repeatSamples samples n

theorem repeated_playback_equivalent {α : Type} (verified : Bool) (source pcm : List α)
    (compatible : verified = true → pcm = source) (count : Nat) :
    repeatSamples (chooseSamples verified source pcm) count = repeatSamples source count := by
  rw [decoded_samples_equivalent verified source pcm compatible]

#print axioms allocation_equivalent
#print axioms finite_polls
#print axioms confirmed_loop_polls_by_deadline
#print axioms repeated_playback_equivalent

end MIA.AudioChannel
