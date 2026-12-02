import MotionCheck
import Mathlib.Basic.Real.Basic
import Mathlib.Tactic
import Mathlib.Analysis.SpecialFunctions.Trigonometric.Bounds

namespace ToyMotion

/-! ## SPEC: the part a human must read -/

/-- A point in space. -/
structure P where
  x : ℝ
  y : ℝ
  z : ℝ

/-- `p` lies on the triangle `t` (corners, edges and interior). -/
def InTri (t : Tri) (p : P) : Prop :=
  ∃ u v w : ℝ, 0 ≤ u ∧ 0 ≤ v ∧ 0 ≤ w ∧ u + v + w = 1 ∧
    p.x = u * t.a.x + v * t.b.x + w * t.c.x ∧
    p.y = u * t.a.y + v * t.b.y + w * t.c.y ∧
    p.z = u * t.a.z + v * t.b.z + w * t.c.z

/-- While `A` slides from offset `o` to offset `e`, no point of `A` ever touches a point of `B`. -/
def Clear (A B : List Tri) (o e : V) : Prop :=
  ∀ s : ℝ, 0 ≤ s → s ≤ 1 → ∀ t ∈ A, ∀ t' ∈ B, ∀ p q : P, InTri t p → InTri t' q →
    ¬ (p.x + ((1 - s) * o.x + s * e.x) = q.x ∧
       p.y + ((1 - s) * o.y + s * e.y) = q.y ∧
       p.z + ((1 - s) * o.z + s * e.z) = q.z)

/-! ## PROOF -/

lemma mix_lt {s a b c : ℝ} (h0 : 0 ≤ s) (h1 : s ≤ 1) (ha : a < c) (hb : b < c) :
    (1 - s) * a + s * b < c := by
  rcases eq_or_lt_of_le h0 with h | h
  · subst h; simpa using ha
  · nlinarith [mul_lt_mul_of_pos_left hb h, mul_le_mul_of_nonneg_left ha.le (sub_nonneg.2 h1)]

lemma comb_lt {u v w a b d c : ℝ} (hu : 0 ≤ u) (hv : 0 ≤ v) (hw : 0 ≤ w) (h : u + v + w = 1)
    (ha : a < c) (hb : b < c) (hd : d < c) : u * a + v * b + w * d < c := by
  have h1 : 0 ≤ u * (c - a) := mul_nonneg hu (by linarith)
  have h2 : 0 ≤ v * (c - b) := mul_nonneg hv (by linarith)
  have h3 : 0 ≤ w * (c - d) := mul_nonneg hw (by linarith)
  have hs : u * (c - a) + v * (c - b) + w * (c - d) = c - (u * a + v * b + w * d) := by
    linear_combination c * h
  rcases lt_or_eq_of_le hu with hu' | hu'
  · have : 0 < u * (c - a) := mul_pos hu' (by linarith)
    linarith
  · rcases lt_or_eq_of_le hv with hv' | hv'
    · have : 0 < v * (c - b) := mul_pos hv' (by linarith)
      linarith
    · have hw' : 0 < w := by linarith
      have : 0 < w * (c - d) := mul_pos hw' (by linarith)
      linarith

lemma comb_ge {u v w a b d c : ℝ} (hu : 0 ≤ u) (hv : 0 ≤ v) (hw : 0 ≤ w) (h : u + v + w = 1)
    (ha : c ≤ a) (hb : c ≤ b) (hd : c ≤ d) : c ≤ u * a + v * b + w * d := by
  have h1 : 0 ≤ u * (a - c) := mul_nonneg hu (by linarith)
  have h2 : 0 ≤ v * (b - c) := mul_nonneg hv (by linarith)
  have h3 : 0 ≤ w * (d - c) := mul_nonneg hw (by linarith)
  have hs : u * (a - c) + v * (b - c) + w * (d - c) = (u * a + v * b + w * d) - c := by
    linear_combination (-c) * h
  linarith

def rdot (n p : V) : ℝ := n.x * p.x + n.y * p.y + n.z * p.z

lemma cast_dot (n p : V) : ((dot n p : Int) : ℝ) = rdot n p := by
  unfold dot rdot; push_cast; ring

lemma rdot_add (n p o : V) : rdot n (p.add o) = rdot n p + rdot n o := by
  unfold rdot V.add; push_cast; ring

theorem chk_sound (c : S) : ∀ (A B : List Tri) (o e : V), chk c A B o e = true → Clear A B o e := by
  induction c with
  | sep n k =>
    intro A B o e h s h0 h1 t ht t' ht' p q hp hq heq
    simp only [chk, Bool.and_eq_true, List.all_eq_true] at h
    have hA := h.1 t ht
    have hB := h.2 t' ht'
    simp only [below, above, Bool.and_eq_true, decide_eq_true_eq] at hA hB
    obtain ⟨⟨⟨oa, ob⟩, oc⟩, ⟨⟨ea, eb⟩, ec⟩⟩ := hA
    obtain ⟨⟨ba, bb⟩, bc⟩ := hB
    have up : ∀ {v w : V}, dot n (v.add w) < k → rdot n v + rdot n w < (k : ℝ) := by
      intro v w hh
      rw [← rdot_add, ← cast_dot]; exact_mod_cast hh
    have lo : ∀ {v : V}, k ≤ dot n v → (k : ℝ) ≤ rdot n v := by
      intro v hh
      rw [← cast_dot]; exact_mod_cast hh
    obtain ⟨u, v, w, hu, hv, hw, hsum, px, py, pz⟩ := hp
    obtain ⟨u', v', w', hu', hv', hw', hsum', qx, qy, qz⟩ := hq
    obtain ⟨ex, ey, ez⟩ := heq
    have L := comb_lt hu hv hw hsum (mix_lt h0 h1 (up oa) (up ea)) (mix_lt h0 h1 (up ob) (up eb))
      (mix_lt h0 h1 (up oc) (up ec))
    have U := comb_ge hu' hv' hw' hsum' (lo ba) (lo bb) (lo bc)
    have key : u * ((1 - s) * (rdot n t.a + rdot n o) + s * (rdot n t.a + rdot n e)) +
        v * ((1 - s) * (rdot n t.b + rdot n o) + s * (rdot n t.b + rdot n e)) +
        w * ((1 - s) * (rdot n t.c + rdot n o) + s * (rdot n t.c + rdot n e)) =
        u' * rdot n t'.a + v' * rdot n t'.b + w' * rdot n t'.c := by
      rw [px, qx] at ex
      rw [py, qy] at ey
      rw [pz, qz] at ez
      unfold rdot
      linear_combination (n.x : ℝ) * ex + n.y * ey + n.z * ez +
        ((1 - s) * ((n.x : ℝ) * o.x + n.y * o.y + n.z * o.z) +
          s * ((n.x : ℝ) * e.x + n.y * e.y + n.z * e.z)) * hsum
    linarith
  | splitA k l r ihl ihr =>
    intro A B o e h s h0 h1 t ht t' ht'
    simp only [chk, Bool.and_eq_true] at h
    rw [← List.take_append_drop k A, List.mem_append] at ht
    rcases ht with ht | ht
    · exact ihl _ _ _ _ h.1 s h0 h1 t ht t' ht'
    · exact ihr _ _ _ _ h.2 s h0 h1 t ht t' ht'
  | splitB k l r ihl ihr =>
    intro A B o e h s h0 h1 t ht t' ht'
    simp only [chk, Bool.and_eq_true] at h
    rw [← List.take_append_drop k B, List.mem_append] at ht'
    rcases ht' with ht' | ht'
    · exact ihl _ _ _ _ h.1 s h0 h1 t ht t' ht'
    · exact ihr _ _ _ _ h.2 s h0 h1 t ht t' ht'
  | splitT m l r ihl ihr =>
    intro A B o e h s h0 h1 t ht t' ht' p q hp hq heq
    simp only [chk, Bool.and_eq_true, decide_eq_true_eq] at h
    obtain ⟨⟨⟨⟨mx, my⟩, mz⟩, hl⟩, hr⟩ := h
    have mx' : 2 * (m.x : ℝ) = o.x + e.x := by exact_mod_cast mx
    have my' : 2 * (m.y : ℝ) = o.y + e.y := by exact_mod_cast my
    have mz' : 2 * (m.z : ℝ) = o.z + e.z := by exact_mod_cast mz
    obtain ⟨ex, ey, ez⟩ := heq
    rcases le_total (2 * s) 1 with hs | hs
    · refine ihl _ _ _ _ hl (2 * s) (by linarith) hs t ht t' ht' p q hp hq ⟨?_, ?_, ?_⟩
      · linear_combination ex + s * mx'
      · linear_combination ey + s * my'
      · linear_combination ez + s * mz'
    · refine ihr _ _ _ _ hr (2 * s - 1) (by linarith) (by linarith) t ht t' ht' p q hp hq ⟨?_, ?_, ?_⟩
      · linear_combination ex + (1 - s) * mx'
      · linear_combination ey + (1 - s) * my'
      · linear_combination ez + (1 - s) * mz'

end ToyMotion

#print axioms ToyMotion.chk_sound


/-! ## Turns -/

namespace ToyMotion

/-- SPEC: `p` turned by the angle φ (radians) about the line parallel to y through (cx, ·, cz). -/
noncomputable def turnP (cx cz φ : ℝ) (p : P) : P :=
  ⟨cx + Real.cos φ * (p.x - cx) + Real.sin φ * (p.z - cz), p.y, cz - Real.sin φ * (p.x - cx) + Real.cos φ * (p.z - cz)⟩

/-- SPEC: while `A` turns about that line by any angle from 0 to tn/td radians, no point of `A` touches a point of `B`. -/
def ClearTurn (A B : List Tri) (cx cz tn td : Int) : Prop :=
  ∀ φ : ℝ, 0 ≤ φ → φ ≤ (tn : ℝ) / td → ∀ t ∈ A, ∀ t' ∈ B, ∀ p q : P, InTri t p → InTri t' q →
    ¬ ((turnP cx cz φ p).x = q.x ∧ (turnP cx cz φ p).y = q.y ∧ (turnP cx cz φ p).z = q.z)

/-- n · (d · turnP v), written with a = d cos and b = d sin. -/
def gT (n : V) (r : Turn) (v : V) (a b : ℝ) : ℝ :=
  n.x * (r.d * r.cx + a * (v.x - r.cx) + b * (v.z - r.cz)) + n.y * (r.d * v.y) +
    n.z * (r.d * r.cz + a * (v.z - r.cz) - b * (v.x - r.cx))

lemma cast_corner (n : V) (r : Turn) (a b : Int) (v : V) : ((dot n (corner r a b v) : Int) : ℝ) = gT n r v a b := by
  unfold dot corner gT; push_cast; ring

lemma box_of_ok {r : Turn} (h : turnOk r = true) {φ : ℝ} (h0 : 0 ≤ φ) (h1 : φ ≤ (r.tn : ℝ) / r.td) :
    (r.cn : ℝ) ≤ r.d * Real.cos φ ∧ Real.cos φ ≤ 1 ∧ 0 ≤ Real.sin φ ∧ r.d * Real.sin φ ≤ r.sn ∧ (0 : ℝ) < r.d := by
  simp only [turnOk, Bool.and_eq_true, decide_eq_true_eq] at h
  obtain ⟨⟨⟨⟨⟨⟨htd, htn⟩, hle⟩, hd⟩, _⟩, hc⟩, hs⟩ := h
  have td : (0 : ℝ) < r.td := by exact_mod_cast htd
  have tn : (0 : ℝ) ≤ r.tn := by exact_mod_cast htn
  have le1 : (r.tn : ℝ) ≤ r.td := by exact_mod_cast hle
  have d : (0 : ℝ) < r.d := by exact_mod_cast hd
  have hc' : 2 * (r.td : ℝ) * r.td * r.cn ≤ r.d * (2 * r.td * r.td - r.tn * r.tn) := by exact_mod_cast hc
  have hs' : (r.tn : ℝ) * r.d ≤ r.sn * r.td := by exact_mod_cast hs
  have hφ : φ * r.td ≤ r.tn := by rwa [le_div_iff₀ td] at h1
  have φ1 : φ ≤ 1 := by nlinarith
  refine ⟨?_, Real.cos_le_one φ, Real.sin_nonneg_of_nonneg_of_le_pi h0 (by linarith [Real.two_le_pi]), ?_, d⟩
  · have cb := Real.one_sub_sq_div_two_le_cos (x := φ)
    have sq : φ ^ 2 * (r.td : ℝ) ^ 2 ≤ (r.tn : ℝ) ^ 2 := by
      have h2 : 0 ≤ φ * r.td := mul_nonneg h0 td.le
      nlinarith
    have t2 : (0 : ℝ) < 2 * r.td * r.td := by positivity
    have key : (r.cn : ℝ) ≤ r.d * (1 - φ ^ 2 / 2) := by
      have : 2 * (r.td : ℝ) * r.td * r.cn ≤ 2 * r.td * r.td * (r.d * (1 - φ ^ 2 / 2)) := by nlinarith
      exact le_of_mul_le_mul_left this t2
    nlinarith
  · have sb := Real.sin_le h0
    have e1 : r.d * Real.sin φ ≤ r.d * φ := mul_le_mul_of_nonneg_left sb d.le
    have e2 : (r.d : ℝ) * φ * r.td ≤ r.sn * r.td := by nlinarith
    have e3 : (r.d : ℝ) * φ ≤ r.sn := le_of_mul_le_mul_right e2 td
    linarith

/-- An affine function of (a, b) below c at the four corners of a box is below c inside it. -/
lemma box_lt {K X Y c lo hi top a b : ℝ} (ha0 : lo ≤ a) (ha1 : a ≤ hi) (hb0 : 0 ≤ b) (hb1 : b ≤ top)
    (h1 : K + lo * X < c) (h2 : K + hi * X < c) (h3 : K + lo * X + top * Y < c) (h4 : K + hi * X + top * Y < c) :
    K + a * X + b * Y < c := by
  rcases le_total 0 X with hx | hx <;> rcases le_total 0 Y with hy | hy
  · nlinarith [mul_le_mul_of_nonneg_right ha1 hx, mul_le_mul_of_nonneg_right hb1 hy]
  · nlinarith [mul_le_mul_of_nonneg_right ha1 hx, mul_nonneg hb0 (neg_nonneg.mpr hy)]
  · nlinarith [mul_le_mul_of_nonpos_right ha0 hx, mul_le_mul_of_nonneg_right hb1 hy]
  · nlinarith [mul_le_mul_of_nonpos_right ha0 hx, mul_nonneg hb0 (neg_nonneg.mpr hy)]

lemma vertex_lt {r : Turn} {n : V} {c : Int} {v : V} (hv : belowT r n c v = true) {a b : ℝ}
    (ha0 : (r.cn : ℝ) ≤ a) (ha1 : a ≤ r.d) (hb0 : 0 ≤ b) (hb1 : b ≤ r.sn) : gT n r v a b < c := by
  simp only [belowT, Bool.and_eq_true, decide_eq_true_eq] at hv
  obtain ⟨⟨⟨h1, h2⟩, h3⟩, h4⟩ := hv
  have c1 : gT n r v r.cn 0 < c := by
    have e := cast_corner n r r.cn 0 v; simp only [Int.cast_zero] at e; rw [← e]; exact_mod_cast h1
  have c2 : gT n r v r.d 0 < c := by
    have e := cast_corner n r r.d 0 v; simp only [Int.cast_zero] at e; rw [← e]; exact_mod_cast h2
  have c3 : gT n r v r.cn r.sn < c := by rw [← cast_corner]; exact_mod_cast h3
  have c4 : gT n r v r.d r.sn < c := by rw [← cast_corner]; exact_mod_cast h4
  unfold gT at c1 c2 c3 c4 ⊢
  have := box_lt (K := n.x * (r.d * r.cx) + n.y * (r.d * v.y) + n.z * (r.d * r.cz))
    (X := n.x * (v.x - r.cx) + n.z * (v.z - r.cz)) (Y := n.x * (v.z - r.cz) - n.z * (v.x - r.cx))
    (c := c) ha0 ha1 hb0 hb1 (by linarith) (by linarith) (by linarith) (by linarith)
  linarith

theorem chkT_sound (r : Turn) (hr : turnOk r = true) (s : S) :
    ∀ (A B : List Tri), chkT r s A B = true → ClearTurn A B r.cx r.cz r.tn r.td := by
  induction s with
  | sep n k =>
    intro A B h φ h0 h1 t ht t' ht' p q hp hq heq
    simp only [chkT, Bool.and_eq_true, List.all_eq_true] at h
    obtain ⟨hcos, hc1, hsin0, hsin, hd⟩ := box_of_ok hr h0 h1
    have hA := h.1 t ht
    have hB := h.2 t' ht'
    simp only [aboveT, Bool.and_eq_true, decide_eq_true_eq] at hB
    obtain ⟨⟨ba, bb⟩, bc⟩ := hB
    have hcd : (r.d : ℝ) * Real.cos φ ≤ r.d := by nlinarith
    have hsd : 0 ≤ (r.d : ℝ) * Real.sin φ := mul_nonneg hd.le hsin0
    have va := vertex_lt hA.1.1 hcos hcd hsd hsin
    have vb := vertex_lt hA.1.2 hcos hcd hsd hsin
    have vc := vertex_lt hA.2 hcos hcd hsd hsin
    obtain ⟨u, v, w, hu, hv, hw, hsum, px, py, pz⟩ := hp
    obtain ⟨u', v', w', hu', hv', hw', hsum', qx, qy, qz⟩ := hq
    have L := comb_lt hu hv hw hsum va vb vc
    have lo : ∀ {x : V}, k ≤ r.d * dot n x → (k : ℝ) ≤ r.d * rdot n x := by
      intro x hh; rw [← cast_dot]; exact_mod_cast hh
    have U := comb_ge hu' hv' hw' hsum' (lo ba) (lo bb) (lo bc)
    obtain ⟨ex, ey, ez⟩ := heq
    simp only [turnP] at ex ey ez
    rw [px, pz, qx] at ex
    rw [py, qy] at ey
    rw [px, pz, qz] at ez
    unfold gT at L
    unfold rdot at U
    have key : u * (n.x * (r.d * r.cx + r.d * Real.cos φ * (t.a.x - r.cx) + r.d * Real.sin φ * (t.a.z - r.cz)) + n.y * (r.d * t.a.y) +
          n.z * (r.d * r.cz + r.d * Real.cos φ * (t.a.z - r.cz) - r.d * Real.sin φ * (t.a.x - r.cx))) +
        v * (n.x * (r.d * r.cx + r.d * Real.cos φ * (t.b.x - r.cx) + r.d * Real.sin φ * (t.b.z - r.cz)) + n.y * (r.d * t.b.y) +
          n.z * (r.d * r.cz + r.d * Real.cos φ * (t.b.z - r.cz) - r.d * Real.sin φ * (t.b.x - r.cx))) +
        w * (n.x * (r.d * r.cx + r.d * Real.cos φ * (t.c.x - r.cx) + r.d * Real.sin φ * (t.c.z - r.cz)) + n.y * (r.d * t.c.y) +
          n.z * (r.d * r.cz + r.d * Real.cos φ * (t.c.z - r.cz) - r.d * Real.sin φ * (t.c.x - r.cx))) =
        u' * (r.d * (n.x * t'.a.x + n.y * t'.a.y + n.z * t'.a.z)) + v' * (r.d * (n.x * t'.b.x + n.y * t'.b.y + n.z * t'.b.z)) +
        w' * (r.d * (n.x * t'.c.x + n.y * t'.c.y + n.z * t'.c.z)) := by
      linear_combination (r.d * n.x : ℝ) * ex + (r.d * n.y : ℝ) * ey + (r.d * n.z : ℝ) * ez +
        (r.d * (n.x * r.cx + n.z * r.cz) * (1 - Real.cos φ) + r.d * Real.sin φ * (n.z * r.cx - n.x * r.cz) : ℝ) * hsum
    linarith
  | splitA k l q ihl ihr =>
    intro A B h φ h0 h1 t ht t' ht'
    simp only [chkT, Bool.and_eq_true] at h
    rw [← List.take_append_drop k A, List.mem_append] at ht
    rcases ht with ht | ht
    · exact ihl _ _ h.1 φ h0 h1 t ht t' ht'
    · exact ihr _ _ h.2 φ h0 h1 t ht t' ht'
  | splitB k l q ihl ihr =>
    intro A B h φ h0 h1 t ht t' ht'
    simp only [chkT, Bool.and_eq_true] at h
    rw [← List.take_append_drop k B, List.mem_append] at ht'
    rcases ht' with ht' | ht'
    · exact ihl _ _ h.1 φ h0 h1 t ht t' ht'
    · exact ihr _ _ h.2 φ h0 h1 t ht t' ht'
  | splitT m l q _ _ =>
    intro A B h
    simp [chkT] at h

theorem chkTurn_sound (r : Turn) (s : S) (A B : List Tri) (h : chkTurn r s A B = true) :
    ClearTurn A B r.cx r.cz r.tn r.td := by
  simp only [chkTurn, Bool.and_eq_true] at h
  exact chkT_sound r h.1 s A B h.2

end ToyMotion

#print axioms ToyMotion.chkTurn_sound
