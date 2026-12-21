import Lean

namespace MIA.Crypto

/- A model of the Python/CNG dispatch contract, separate from the AES primitive.
   `none` represents a rejected decryption; unavailable is an execution failure
   of the optional backend, and authentication failure is a different outcome. -/
inductive NativeResult (α : Type) where
  | authenticated (value : α)
  | unavailable
  | rejected

def dispatch {α : Type} (native : NativeResult α) (portable : Option α) : Option α :=
  match native with
  | .authenticated value => some value
  | .unavailable => portable
  | .rejected => none

def dispatchHeavy {α : Type} (size : Nat) (native : NativeResult α)
    (portable : Option α) : Option α :=
  if 1024 ≤ size then dispatch native portable else portable

theorem reject_never_returns_plaintext {α : Type} (portable : Option α) :
    dispatch .rejected portable = none := rfl

theorem unavailable_uses_portable {α : Type} (portable : Option α) :
    dispatch .unavailable portable = portable := rfl

theorem small_payload_uses_portable {α : Type} (size : Nat)
    (native : NativeResult α) (portable : Option α) (small : size < 1024) :
    dispatchHeavy size native portable = portable := by
  have notHeavy : ¬1024 ≤ size := by omega
  simp [dispatchHeavy, notHeavy]

theorem heavy_authentication_failure_rejected {α : Type} (size : Nat)
    (portable : Option α) (heavy : 1024 ≤ size) :
    dispatchHeavy size .rejected portable = none := by
  simp [dispatchHeavy, heavy, dispatch]

/- Equivalence is conditional on the native AES backend agreeing with the
   portable authenticated implementation. Known vectors and differential
   tests verify that backend contract; this theorem verifies the dispatch. -/
def Compatible {α : Type} (native : NativeResult α) (portable : Option α) : Prop :=
  match native with
  | .authenticated value => portable = some value
  | .unavailable => True
  | .rejected => portable = none

theorem compatible_dispatch {α : Type} (native : NativeResult α)
    (portable : Option α) (compatible : Compatible native portable) :
    dispatch native portable = portable := by
  cases native <;> simp [dispatch, Compatible] at compatible ⊢
  all_goals exact compatible.symm

theorem heavy_dispatch_equivalent {α : Type} (size : Nat)
    (native : NativeResult α) (portable : Option α)
    (compatible : Compatible native portable) :
    dispatchHeavy size native portable = portable := by
  unfold dispatchHeavy
  by_cases heavy : 1024 ≤ size
  · simp [heavy, compatible_dispatch native portable compatible]
  · simp [heavy]

#print axioms reject_never_returns_plaintext
#print axioms heavy_dispatch_equivalent

end MIA.Crypto
