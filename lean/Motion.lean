import MotionCheck
import Mathlib.Basic.Real.Basic
import Mathlib.Tactic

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
