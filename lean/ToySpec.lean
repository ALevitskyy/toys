import Mathlib.Tactic
import Mathlib.Analysis.SpecialFunctions.Trigonometric.Basic

/-! Common-sense specifications: balance, gear ratio, order of the letters, spools, filament budget.
Each has a SPEC a person should read, a small checker, and a proof that the checker is right. -/
namespace ToySpec

/-! ## Balance.  Lengths in micrometres, masses in any unit.

A body is a part: its centroid, and bounds on its mass, because infill is not known exactly.
An edge of the footprint, with a tilt allowance, is a half-space `a x + b y + k z < c`:
if the centre of mass satisfies it, tilting the toy over that edge by up to the allowed angle does not tip it. -/

structure Body where
  lo : Int
  hi : Int
  x : Int
  y : Int
  z : Int

structure Edge where
  a : Int
  b : Int
  k : Int
  c : Int

def margin (e : Edge) (p : Body) : Int := e.c - (e.a * p.x + e.b * p.y + e.k * p.z)

/-- SPEC: with whatever masses the parts turn out to have, the total moment about the edge rights the toy. -/
def Rights (e : Edge) (bodies : List Body) : Prop :=
  ∀ masses : List ℝ, List.Forall₂ (fun m (p : Body) => (p.lo : ℝ) ≤ m ∧ m ≤ p.hi) masses bodies →
    0 < (List.zipWith (fun m (p : Body) => m * (margin e p : ℝ)) masses bodies).sum

/-- SPEC: that holds for every edge of the footprint. -/
def Balanced (edges : List Edge) (bodies : List Body) : Prop := ∀ e ∈ edges, Rights e bodies

def worst (e : Edge) (p : Body) : Int := min (p.lo * margin e p) (p.hi * margin e p)
def balanced (edges : List Edge) (bodies : List Body) : Bool :=
  edges.all fun e => decide (0 < (bodies.map (worst e)).sum)

lemma worst_le (e : Edge) (p : Body) {m : ℝ} (h0 : (p.lo : ℝ) ≤ m) (h1 : m ≤ p.hi) :
    ((worst e p : Int) : ℝ) ≤ m * (margin e p : ℝ) := by
  unfold worst; push_cast
  rcases le_total (0 : ℝ) (margin e p) with h | h
  · exact min_le_of_left_le (mul_le_mul_of_nonneg_right h0 h)
  · exact min_le_of_right_le (mul_le_mul_of_nonpos_right h1 h)

lemma sum_worst_le (e : Edge) : ∀ (ms : List ℝ) (bs : List Body),
    List.Forall₂ (fun m (p : Body) => (p.lo : ℝ) ≤ m ∧ m ≤ p.hi) ms bs →
    (((bs.map (worst e)).sum : Int) : ℝ) ≤ (List.zipWith (fun m (p : Body) => m * (margin e p : ℝ)) ms bs).sum
  | _, _, .nil => by simp
  | _, _, .cons h t => by
    have ih := sum_worst_le e _ _ t
    have hw := worst_le e _ h.1 h.2
    simp only [List.map_cons, List.sum_cons, List.zipWith_cons_cons]
    push_cast at ih ⊢
    linarith

theorem balanced_sound {edges : List Edge} {bodies : List Body} (h : balanced edges bodies = true) :
    Balanced edges bodies := by
  intro e he ms hm
  have := List.all_eq_true.mp h e he
  have hpos : 0 < (bodies.map (worst e)).sum := by simpa using this
  have hr : (0 : ℝ) < (((bodies.map (worst e)).sum : Int) : ℝ) := by exact_mod_cast hpos
  exact lt_of_lt_of_le hr (sum_worst_le e ms bodies hm)

/-! ## Order of the letters.

`places` prisms, `faces` pictures each. In turn `n` (counting from 0) the prism at place `n % places` moves on by one face. -/

/-- How often the prism at place `k` has moved after `n` turns of the crank. -/
def moved (places : Nat) : Nat → Nat → Nat
  | 0, _ => 0
  | n + 1, k => moved places n k + (if n % places = k then 1 else 0)

/-- The face that place `k` shows after `n` turns. -/
def shown (places faces n k : Nat) : Nat := moved places n k % faces

/-- SPEC: each turn changes exactly one picture, left to right, for ever. -/
theorem one_at_a_time (places n k : Nat) :
    moved places (n + 1) k = moved places n k + (if n % places = k then 1 else 0) := rfl

lemma moved_closed (places : Nat) (hp : 0 < places) (k : Nat) (hk : k < places) :
    ∀ n, moved places n k = (n + (places - 1 - k)) / places
  | 0 => by
    have : places - 1 - k < places := by omega
    simp [moved, Nat.div_eq_of_lt this]
  | n + 1 => by
    rw [moved, moved_closed places hp k hk n]
    have e : n + 1 + (places - 1 - k) = (n + (places - 1 - k)) + 1 := by ring
    rw [e, Nat.succ_div]
    congr 1
    have key : (places ∣ n + (places - 1 - k) + 1) ↔ n % places = k := by
      have e2 : n + (places - 1 - k) + 1 = n + (places - k) := by omega
      rw [e2]
      have hn := Nat.div_add_mod n places
      have hr := Nat.mod_lt n hp
      constructor
      · rintro ⟨c, hc⟩
        have h1 : (n + (places - k)) % places = 0 := by rw [hc]; exact Nat.mul_mod_right _ _
        rw [Nat.add_mod] at h1
        rcases Nat.eq_zero_or_pos k with h0 | h0
        · subst h0; simp at h1; exact h1
        · have h2 : (places - k) % places = places - k := Nat.mod_eq_of_lt (by omega)
          rw [h2] at h1
          by_contra hne
          have : n % places + (places - k) < 2 * places := by omega
          have h3 := Nat.div_add_mod (n % places + (places - k)) places
          rw [h1] at h3
          have h4 : (n % places + (places - k)) / places < 2 := Nat.div_lt_of_lt_mul (by omega)
          interval_cases h5 : (n % places + (places - k)) / places <;> omega
      · intro h
        refine ⟨n / places + 1, ?_⟩
        rw [Nat.mul_add, Nat.mul_one]
        omega
    by_cases h : n % places = k
    · simp [h, key.mpr h]
    · have : ¬ places ∣ n + (places - 1 - k) + 1 := fun hd => h (key.mp hd)
      simp [h, this]

/-- SPEC: after `s` complete rounds every place shows the same face, number `s`. -/
theorem scene_complete (places faces : Nat) (hp : 0 < places) (s k : Nat) (hk : k < places) :
    shown places faces (places * s) k = s % faces := by
  unfold shown
  rw [moved_closed places hp k hk]
  have : places - 1 - k < places := by omega
  rw [Nat.mul_add_div hp, Nat.div_eq_of_lt this, Nat.add_zero]

/-- SPEC: after `j` turns of the first round exactly the first `j` places show the name. -/
theorem spells_in_order (places : Nat) (hp : 0 < places) (j k : Nat) (hj : j ≤ places) (hk : k < places) :
    moved places j k = if k < j then 1 else 0 := by
  rw [moved_closed places hp k hk]
  split_ifs with h
  · have : j + (places - 1 - k) = places * 1 + (j - 1 - k) := by omega
    rw [this, Nat.mul_add_div hp, Nat.div_eq_of_lt (by omega)]
  · exact Nat.div_eq_of_lt (by omega)

/-! ## Gear train: one turn of the crank moves the big gears on by exactly one place. -/

/-- SPEC: driver tooth counts times places equals driven tooth counts. -/
def OneTurnOnePlace (drivers driven : List Nat) (places : Nat) : Prop := drivers.prod * places = driven.prod
instance (a b : List Nat) (p : Nat) : Decidable (OneTurnOnePlace a b p) := inferInstanceAs (Decidable (_ = _))

/-! ## Nothing that spins can reach the floor.  Micrometres; the axis is horizontal. -/

structure Spin where
  axis : Int      -- height of the axis
  radius : Int    -- every point of the part is within this distance of the axis
  clear : Int     -- required distance from the floor (more where a hand must fit)

/-- SPEC: whatever the angle, every point of the part stays at least `clear` above the floor. -/
def ClearsFloor (floor : Int) (p : Spin) : Prop :=
  ∀ x z θ : ℝ, x ^ 2 + z ^ 2 ≤ (p.radius : ℝ) ^ 2 →
    (floor : ℝ) + p.clear ≤ p.axis + (x * Real.sin θ + z * Real.cos θ)

def clears (floor : Int) (p : Spin) : Bool := decide (0 ≤ p.radius ∧ floor + p.clear ≤ p.axis - p.radius)

theorem clears_sound {floor : Int} {ps : List Spin} (h : ps.all (clears floor) = true) :
    ∀ p ∈ ps, ClearsFloor floor p := by
  intro p hp x z θ hr
  have hb := List.all_eq_true.mp h p hp
  simp only [clears, decide_eq_true_eq] at hb
  have h0 : (0 : ℝ) ≤ p.radius := by exact_mod_cast hb.1
  have h1 : (floor : ℝ) + p.clear ≤ p.axis - p.radius := by exact_mod_cast hb.2
  have hs : (x * Real.sin θ + z * Real.cos θ) ^ 2 ≤ (p.radius : ℝ) ^ 2 := by
    nlinarith [sq_nonneg (x * Real.cos θ - z * Real.sin θ), Real.sin_sq_add_cos_sq θ, sq_nonneg x, sq_nonneg z]
  have := (abs_le_of_sq_le_sq' hs h0).1
  linarith

/-! ## Spools and filament.  Colours are numbers; a job is one print: its colours and milligrams of each. -/

structure Job where
  use : List (Nat × Nat)

/-- SPEC: each print needs at most `slots` colours, all of them owned. -/
def Loadable (slots : Nat) (owned : List Nat) (jobs : List Job) : Prop :=
  ∀ j ∈ jobs, (j.use.map Prod.fst).dedup.length ≤ slots ∧ ∀ c ∈ j.use.map Prod.fst, c ∈ owned
instance (s : Nat) (o : List Nat) (js : List Job) : Decidable (Loadable s o js) := by
  unfold Loadable; infer_instance

def used (c : Nat) (jobs : List Job) : Nat :=
  (jobs.map fun j => ((j.use.filter fun u => u.1 == c).map Prod.snd).sum).sum

/-- SPEC: of every colour, the prints together use no more than there is. -/
def WithinBudget (budget : List (Nat × Nat)) (jobs : List Job) : Prop := ∀ b ∈ budget, used b.1 jobs ≤ b.2
instance (b : List (Nat × Nat)) (js : List Job) : Decidable (WithinBudget b js) := by
  unfold WithinBudget; infer_instance

end ToySpec
