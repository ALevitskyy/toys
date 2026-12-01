import Mathlib.LinearAlgebra.UnitaryGroup
import Mathlib.Basic.Real.Basic
import Mathlib.Tactic
namespace ToyCert

/-! ## SPEC: the part a human must read. Units: micrometres. -/

/-- 16 CFR 1501.4 cylinder: diameter 31.75 mm, slanted depth from 25.4 mm up to 57.15 mm. -/
def SmallPartsCylinder : Set (Fin 3 → ℝ) :=
  {p | p 0 ^ 2 + p 1 ^ 2 ≤ 15875 ^ 2 ∧ 0 ≤ p 2 ∧ p 2 ≤ 25400 + (p 0 + 15875)}

structure V where
  x : Int
  y : Int
  z : Int
deriving DecidableEq

def V.toR (v : V) : Fin 3 → ℝ := ![(v.x : ℝ), (v.y : ℝ), (v.z : ℝ)]

/-- No rotation (or reflection) and translation puts every vertex inside the cylinder. -/
def CannotFit (verts : List V) : Prop :=
  ∀ R ∈ Matrix.orthogonalGroup (Fin 3) ℝ, ∀ t : Fin 3 → ℝ,
    ¬ ∀ v ∈ verts, R.mulVec v.toR + t ∈ SmallPartsCylinder

/-! ## CHECKER: executable, integer arithmetic only. -/

inductive T
  | long (i j : Nat)
  | wide (i j : Nat)
  | split (a b c d : T)

def V.sub (a b : V) : V := ⟨a.x - b.x, a.y - b.y, a.z - b.z⟩
def V.cyc (a : V) : V := ⟨a.y, a.z, a.x⟩
def N : Int := 4096

def loD (w : V) (A0 A1 B0 B1 : Int) : Int :=
  w.x * N + min (w.y * A0) (w.y * A1) + min (w.z * B0) (w.z * B1)
def hiD (w : V) (A0 A1 B0 B1 : Int) : Int :=
  w.x * N + max (w.y * A0) (w.y * A1) + max (w.z * B0) (w.z * B1)
def maxSq (a b : Int) : Int := max (a * a) (b * b)
def minSq (a b : Int) : Int := if 0 ≤ a ∨ b ≤ 0 then min (a * a) (b * b) else 0

def chk (vs : List V) : T → Int → Int → Int → Int → Bool
  | .long i j, A0, A1, B0, B1 =>
    match vs[i]?, vs[j]? with
    | some p, some q =>
      decide (3266122500 * (N * N + maxSq A0 A1 + maxSq B0 B1) <
        minSq (loD (p.sub q) A0 A1 B0 B1) (hiD (p.sub q) A0 A1 B0 B1))
    | _, _ => false
  | .wide i j, A0, A1, B0, B1 =>
    match vs[i]?, vs[j]? with
    | some p, some q =>
      decide (0 ≤ (p.sub q).x * (p.sub q).x + (p.sub q).y * (p.sub q).y
          + (p.sub q).z * (p.sub q).z - 1008062500) &&
      decide (maxSq (loD (p.sub q) A0 A1 B0 B1) (hiD (p.sub q) A0 A1 B0 B1) <
        ((p.sub q).x * (p.sub q).x + (p.sub q).y * (p.sub q).y
          + (p.sub q).z * (p.sub q).z - 1008062500) * (N * N + minSq A0 A1 + minSq B0 B1))
    | _, _ => false
  | .split a b c d, A0, A1, B0, B1 =>
    chk vs a A0 ((A0 + A1) / 2) B0 ((B0 + B1) / 2) &&
    chk vs b A0 ((A0 + A1) / 2) ((B0 + B1) / 2) B1 &&
    chk vs c ((A0 + A1) / 2) A1 B0 ((B0 + B1) / 2) &&
    chk vs d ((A0 + A1) / 2) A1 ((B0 + B1) / 2) B1

def check (vs : List V) (c0 c1 c2 : T) : Bool :=
  chk vs c0 (-N) N (-N) N &&
  chk (vs.map V.cyc) c1 (-N) N (-N) N &&
  chk ((vs.map V.cyc).map V.cyc) c2 (-N) N (-N) N

/-! ## PROOF -/

def dot (w : V) (a b c : ℝ) : ℝ := w.x * a + w.y * b + w.z * c
def nsq (w : V) : ℝ := (w.x : ℝ) ^ 2 + (w.y : ℝ) ^ 2 + (w.z : ℝ) ^ 2

/-- Necessary condition on an axis direction (a,b,c). -/
def Q (vs : List V) (a b c : ℝ) : Prop := ∀ p ∈ vs, ∀ q ∈ vs,
  (dot (p.sub q) a b c) ^ 2 ≤ 3266122500 * (a ^ 2 + b ^ 2 + c ^ 2) ∧
  (nsq (p.sub q) - 1008062500) * (a ^ 2 + b ^ 2 + c ^ 2) ≤ (dot (p.sub q) a b c) ^ 2

lemma sq_le_maxSq {x : ℝ} {a b : Int} (h0 : (a : ℝ) ≤ x) (h1 : x ≤ b) :
    x ^ 2 ≤ ((maxSq a b : Int) : ℝ) := by
  unfold maxSq; push_cast
  rcases le_total 0 x with h | h
  · exact le_max_of_le_right (by nlinarith)
  · exact le_max_of_le_left (by nlinarith)

lemma minSq_le_sq {x : ℝ} {a b : Int} (h0 : (a : ℝ) ≤ x) (h1 : x ≤ b) :
    ((minSq a b : Int) : ℝ) ≤ x ^ 2 := by
  unfold minSq; split_ifs with h
  · push_cast
    rcases h with h | h
    · have : (0 : ℝ) ≤ a := by exact_mod_cast h
      exact min_le_of_left_le (by nlinarith)
    · have : (b : ℝ) ≤ 0 := by exact_mod_cast h
      exact min_le_of_right_le (by nlinarith)
  · push_cast; positivity

lemma mul_between {w : Int} {x : ℝ} {a b : Int} (h0 : (a : ℝ) ≤ x) (h1 : x ≤ b) :
    ((min (w * a) (w * b) : Int) : ℝ) ≤ w * x ∧
    (w : ℝ) * x ≤ ((max (w * a) (w * b) : Int) : ℝ) := by
  push_cast
  rcases le_total (0 : ℝ) w with h | h
  · exact ⟨min_le_of_left_le (mul_le_mul_of_nonneg_left h0 h),
      le_max_of_le_right (mul_le_mul_of_nonneg_left h1 h)⟩
  · exact ⟨min_le_of_right_le (mul_le_mul_of_nonpos_left h1 h),
      le_max_of_le_left (mul_le_mul_of_nonpos_left h0 h)⟩

lemma dot_between {w : V} {A B : ℝ} {A0 A1 B0 B1 : Int} (a0 : (A0 : ℝ) ≤ A) (a1 : A ≤ A1)
    (b0 : (B0 : ℝ) ≤ B) (b1 : B ≤ B1) :
    ((loD w A0 A1 B0 B1 : Int) : ℝ) ≤ dot w N A B ∧
    dot w N A B ≤ ((hiD w A0 A1 B0 B1 : Int) : ℝ) := by
  have h1 := mul_between (w := w.y) a0 a1
  have h2 := mul_between (w := w.z) b0 b1
  constructor
  · have e : ((loD w A0 A1 B0 B1 : Int) : ℝ) = w.x * N + ((min (w.y * A0) (w.y * A1) : Int) : ℝ)
        + ((min (w.z * B0) (w.z * B1) : Int) : ℝ) := by unfold loD; push_cast; ring
    rw [e]; unfold dot; linarith [h1.1, h2.1]
  · have e : ((hiD w A0 A1 B0 B1 : Int) : ℝ) = w.x * N + ((max (w.y * A0) (w.y * A1) : Int) : ℝ)
        + ((max (w.z * B0) (w.z * B1) : Int) : ℝ) := by unfold hiD; push_cast; ring
    rw [e]; unfold dot; linarith [h1.2, h2.2]

lemma chk_sound (vs : List V) (t : T) : ∀ (A0 A1 B0 B1 : Int) (A B : ℝ),
    chk vs t A0 A1 B0 B1 = true →
    (A0 : ℝ) ≤ A → A ≤ A1 → (B0 : ℝ) ≤ B → B ≤ B1 → ¬ Q vs N A B := by
  induction t with
  | long i j =>
    intro A0 A1 B0 B1 A B h a0 a1 b0 b1 hQ
    unfold chk at h
    split at h
    · rename_i p q hp hq
      have hh := of_decide_eq_true h
      have hR : 3266122500 * ((N : ℝ) * N + ((maxSq A0 A1 : Int) : ℝ) + ((maxSq B0 B1 : Int) : ℝ)) <
          ((minSq (loD (p.sub q) A0 A1 B0 B1) (hiD (p.sub q) A0 A1 B0 B1) : Int) : ℝ) := by
        exact_mod_cast hh
      have hd := dot_between (w := p.sub q) a0 a1 b0 b1
      have h1 := minSq_le_sq hd.1 hd.2
      have hA := sq_le_maxSq a0 a1
      have hB := sq_le_maxSq b0 b1
      have hq1 := (hQ p (List.mem_of_getElem? hp) q (List.mem_of_getElem? hq)).1
      nlinarith
    · simp at h
  | wide i j =>
    intro A0 A1 B0 B1 A B h a0 a1 b0 b1 hQ
    unfold chk at h
    split at h
    · rename_i p q hp hq
      simp only [Bool.and_eq_true, decide_eq_true_eq] at h
      obtain ⟨hk, hh⟩ := h
      have hd := dot_between (w := p.sub q) a0 a1 b0 b1
      have h1 := sq_le_maxSq hd.1 hd.2
      have hA := minSq_le_sq a0 a1
      have hB := minSq_le_sq b0 b1
      have hq1 := (hQ p (List.mem_of_getElem? hp) q (List.mem_of_getElem? hq)).2
      generalize hK : (p.sub q).x * (p.sub q).x + (p.sub q).y * (p.sub q).y
        + (p.sub q).z * (p.sub q).z - 1008062500 = K at hk hh
      have hkR : (0 : ℝ) ≤ (K : ℝ) := by exact_mod_cast hk
      have hKe : nsq (p.sub q) - 1008062500 = (K : ℝ) := by
        rw [← hK]; unfold nsq; push_cast; ring
      have hR : ((maxSq (loD (p.sub q) A0 A1 B0 B1) (hiD (p.sub q) A0 A1 B0 B1) : Int) : ℝ) <
          (K : ℝ) * ((N : ℝ) * N + ((minSq A0 A1 : Int) : ℝ) + ((minSq B0 B1 : Int) : ℝ)) := by
        exact_mod_cast hh
      rw [hKe] at hq1
      have : (K : ℝ) * ((N : ℝ) * N + ((minSq A0 A1 : Int) : ℝ) + ((minSq B0 B1 : Int) : ℝ))
          ≤ K * ((N : ℝ) ^ 2 + A ^ 2 + B ^ 2) :=
        mul_le_mul_of_nonneg_left (by nlinarith) hkR
      linarith
    · simp at h
  | split a b c d iha ihb ihc ihd =>
    intro A0 A1 B0 B1 A B h a0 a1 b0 b1
    unfold chk at h
    simp only [Bool.and_eq_true] at h
    obtain ⟨⟨⟨h1, h2⟩, h3⟩, h4⟩ := h
    rcases le_total A (((A0 + A1) / 2 : Int) : ℝ) with hA | hA <;>
    rcases le_total B (((B0 + B1) / 2 : Int) : ℝ) with hB | hB
    · exact iha _ _ _ _ _ _ h1 a0 hA b0 hB
    · exact ihb _ _ _ _ _ _ h2 a0 hA hB b1
    · exact ihc _ _ _ _ _ _ h3 hA a1 b0 hB
    · exact ihd _ _ _ _ _ _ h4 hA a1 hB b1

lemma Q_scale {vs : List V} {a b c : ℝ} (s : ℝ) (h : Q vs a b c) :
    Q vs (s * a) (s * b) (s * c) := by
  intro p hp q hq
  obtain ⟨h1, h2⟩ := h p hp q hq
  have e : dot (p.sub q) (s * a) (s * b) (s * c) = s * dot (p.sub q) a b c := by
    unfold dot; ring
  have hs : 0 ≤ s ^ 2 := sq_nonneg s
  rw [e]
  constructor
  · nlinarith [mul_le_mul_of_nonneg_left h1 hs]
  · nlinarith [mul_le_mul_of_nonneg_left h2 hs]

lemma Q_cyc {vs : List V} {a b c : ℝ} (h : Q vs a b c) : Q (vs.map V.cyc) b c a := by
  intro p hp q hq
  obtain ⟨p', hp', rfl⟩ := List.mem_map.1 hp
  obtain ⟨q', hq', rfl⟩ := List.mem_map.1 hq
  obtain ⟨h1, h2⟩ := h p' hp' q' hq'
  have e : dot (p'.cyc.sub q'.cyc) b c a = dot (p'.sub q') a b c := by
    simp only [dot, V.cyc, V.sub]; ring
  have e2 : nsq (p'.cyc.sub q'.cyc) = nsq (p'.sub q') := by
    simp only [nsq, V.cyc, V.sub]; ring
  have e3 : b ^ 2 + c ^ 2 + a ^ 2 = a ^ 2 + b ^ 2 + c ^ 2 := by ring
  rw [e, e2, e3]
  exact ⟨h1, h2⟩

lemma chart {vs : List V} {t : T} {a b c : ℝ} (h : chk vs t (-N) N (-N) N = true)
    (ha : a ≠ 0) (hb : |b| ≤ |a|) (hc : |c| ≤ |a|) : ¬ Q vs a b c := by
  intro hQ
  have hs := Q_scale ((N : ℝ) / a) hQ
  have e : (N : ℝ) / a * a = N := div_mul_cancel₀ _ ha
  rw [e] at hs
  have hN : (0 : ℝ) ≤ (N : ℝ) := by norm_num [N]
  have bd : ∀ x : ℝ, |x| ≤ |a| → |(N : ℝ) / a * x| ≤ N := by
    intro x hx
    rw [abs_mul, abs_div, abs_of_nonneg hN, div_mul_eq_mul_div, div_le_iff₀ (abs_pos.2 ha)]
    exact mul_le_mul_of_nonneg_left hx hN
  have h1 := abs_le.1 (bd b hb)
  have h2 := abs_le.1 (bd c hc)
  exact chk_sound vs t _ _ _ _ _ _ h (by push_cast; exact h1.1) h1.2
    (by push_cast; exact h2.1) h2.2 hs

lemma depth_le {px py pz : ℝ} (h1 : px ^ 2 + py ^ 2 ≤ 15875 ^ 2) (h3 : pz ≤ 25400 + (px + 15875)) :
    pz ≤ 57150 := by
  have : px ≤ 15875 := abs_le_of_sq_le_sq' (by nlinarith [sq_nonneg py]) (by norm_num) |>.2
  linarith

lemma sq_diff_z {a b : ℝ} (a0 : 0 ≤ a) (b0 : 0 ≤ b) (a1 : a ≤ 57150) (b1 : b ≤ 57150) :
    (a - b) ^ 2 ≤ 3266122500 * 1 := by
  have : |a - b| ≤ 57150 := abs_le.2 ⟨by linarith, by linarith⟩
  have h := sq_le_sq' (by linarith [(abs_le.1 this).1]) (abs_le.1 this).2
  linarith

lemma sq_diff_xy {px py qx qy z : ℝ} (h1 : px ^ 2 + py ^ 2 ≤ 15875 ^ 2)
    (h2 : qx ^ 2 + qy ^ 2 ≤ 15875 ^ 2) :
    ((px - qx) ^ 2 + (py - qy) ^ 2 + z ^ 2 - 1008062500) * 1 ≤ z ^ 2 := by
  have a := sq_nonneg (px + qx)
  have b := sq_nonneg (py + qy)
  linarith [a, b, h1, h2, (by ring : (px - qx) ^ 2 = 2 * px ^ 2 + 2 * qx ^ 2 - (px + qx) ^ 2),
    (by ring : (py - qy) ^ 2 = 2 * py ^ 2 + 2 * qy ^ 2 - (py + qy) ^ 2)]

lemma iso {a b c d e f g h i x y z : ℝ}
    (c00 : a * a + d * d + g * g = 1) (c11 : b * b + e * e + h * h = 1)
    (c22 : c * c + f * f + i * i = 1) (c01 : a * b + d * e + g * h = 0)
    (c02 : a * c + d * f + g * i = 0) (c12 : b * c + e * f + h * i = 0) :
    x ^ 2 + y ^ 2 + z ^ 2 =
      (a * x + b * y + c * z) ^ 2 + (d * x + e * y + f * z) ^ 2 + (g * x + h * y + i * z) ^ 2 := by
  linear_combination (-(x ^ 2)) * c00 - y ^ 2 * c11 - z ^ 2 * c22 - 2 * x * y * c01
    - 2 * x * z * c02 - 2 * y * z * c12

/-- Main theorem: an accepted certificate means the part fits in no position or orientation. -/
theorem check_sound {vs : List V} {c0 c1 c2 : T} (h : check vs c0 c1 c2 = true) :
    CannotFit vs := by
  intro R hR t hall
  unfold check at h
  simp only [Bool.and_eq_true] at h
  obtain ⟨⟨k0, k1⟩, k2⟩ := h
  have hO := (Matrix.mem_orthogonalGroup_iff (Fin 3) ℝ).1 hR
  have hO' := (Matrix.mem_orthogonalGroup_iff' (Fin 3) ℝ).1 hR
  have row := congrFun (congrFun hO 2) 2
  have col := fun i j => congrFun (congrFun hO' i) j
  have c00 := col 0 0
  have c11 := col 1 1
  have c22 := col 2 2
  have c01 := col 0 1
  have c02 := col 0 2
  have c12 := col 1 2
  simp [Matrix.mul_apply, Fin.sum_univ_three] at row c00 c11 c22 c01 c02 c12
  have hu : (R 2 0) ^ 2 + (R 2 1) ^ 2 + (R 2 2) ^ 2 = 1 := by nlinarith [row]
  have mem : ∀ v : V, R.mulVec v.toR + t ∈ SmallPartsCylinder →
      (R 0 0 * (v.x : ℝ) + R 0 1 * v.y + R 0 2 * v.z + t 0) ^ 2 +
      (R 1 0 * (v.x : ℝ) + R 1 1 * v.y + R 1 2 * v.z + t 1) ^ 2 ≤ 15875 ^ 2 ∧
      0 ≤ R 2 0 * (v.x : ℝ) + R 2 1 * v.y + R 2 2 * v.z + t 2 ∧
      R 2 0 * (v.x : ℝ) + R 2 1 * v.y + R 2 2 * v.z + t 2 ≤
        25400 + (R 0 0 * (v.x : ℝ) + R 0 1 * v.y + R 0 2 * v.z + t 0 + 15875) := by
    intro v hv
    simpa only [SmallPartsCylinder, Set.mem_ofPred_eq, Pi.add_apply, Matrix.mulVec, dotProduct,
      Fin.sum_univ_three, V.toR, Matrix.cons_val_zero, Matrix.cons_val_one, Matrix.cons_val] using hv
  have hQ : Q vs (R 2 0) (R 2 1) (R 2 2) := by
    intro p hp q hq
    obtain ⟨P1, P2, P3⟩ := mem p (hall p hp)
    obtain ⟨S1, S2, S3⟩ := mem q (hall q hq)
    have A := sq_diff_z P2 S2 (depth_le P1 P3) (depth_le S1 S3)
    have B := sq_diff_xy (z := (R 2 0 * (p.x : ℝ) + R 2 1 * p.y + R 2 2 * p.z + t 2) -
      (R 2 0 * (q.x : ℝ) + R 2 1 * q.y + R 2 2 * q.z + t 2)) P1 S1
    have ez : dot (p.sub q) (R 2 0) (R 2 1) (R 2 2) =
        (R 2 0 * (p.x : ℝ) + R 2 1 * p.y + R 2 2 * p.z + t 2) -
        (R 2 0 * (q.x : ℝ) + R 2 1 * q.y + R 2 2 * q.z + t 2) := by
      simp only [dot, V.sub]; push_cast; ring
    have I := iso (x := (p.x : ℝ) - q.x) (y := (p.y : ℝ) - q.y) (z := (p.z : ℝ) - q.z)
      c00 c11 c22 c01 c02 c12
    have hlen : nsq (p.sub q) =
        ((R 0 0 * (p.x : ℝ) + R 0 1 * p.y + R 0 2 * p.z + t 0) -
          (R 0 0 * (q.x : ℝ) + R 0 1 * q.y + R 0 2 * q.z + t 0)) ^ 2 +
        ((R 1 0 * (p.x : ℝ) + R 1 1 * p.y + R 1 2 * p.z + t 1) -
          (R 1 0 * (q.x : ℝ) + R 1 1 * q.y + R 1 2 * q.z + t 1)) ^ 2 +
        ((R 2 0 * (p.x : ℝ) + R 2 1 * p.y + R 2 2 * p.z + t 2) -
          (R 2 0 * (q.x : ℝ) + R 2 1 * q.y + R 2 2 * q.z + t 2)) ^ 2 := by
      have : nsq (p.sub q) = ((p.x : ℝ) - q.x) ^ 2 + ((p.y : ℝ) - q.y) ^ 2 + ((p.z : ℝ) - q.z) ^ 2 := by
        simp only [nsq, V.sub]; push_cast; ring
      rw [this, I]; ring
    rw [ez, hlen, hu]
    exact ⟨A, B⟩
  have nz : ∀ x y z : ℝ, x ^ 2 + y ^ 2 + z ^ 2 = 1 → |y| ≤ |x| → |z| ≤ |x| → x ≠ 0 := by
    intro x y z hx hy hz h0
    subst h0
    simp only [abs_zero, abs_nonpos_iff] at hy hz
    subst hy; subst hz; norm_num at hx
  have hQ1 := Q_cyc hQ
  have hQ2 := Q_cyc hQ1
  rcases le_total |R 2 0| |R 2 1| with hab | hab
  · rcases le_total |R 2 1| |R 2 2| with hbc | hbc
    · exact chart k2 (nz _ _ _ (by linarith) (hab.trans hbc) hbc) (hab.trans hbc) hbc hQ2
    · exact chart k1 (nz _ _ _ (by linarith) hbc hab) hbc hab hQ1
  · rcases le_total |R 2 0| |R 2 2| with hac | hac
    · exact chart k2 (nz _ _ _ (by linarith) hac (hab.trans hac)) hac (hab.trans hac) hQ2
    · exact chart k0 (nz _ _ _ hu hab hac) hab hac hQ

end ToyCert
