/-!
Executable checker for collision-free straight motion. Integer arithmetic only, no imports.
Soundness is proved in `Motion.lean`; units are micrometres.
-/
namespace ToyMotion

structure V where
  x : Int
  y : Int
  z : Int

structure Tri where
  a : V
  b : V
  c : V

def V.add (p q : V) : V := ⟨p.x + q.x, p.y + q.y, p.z + q.z⟩
def dot (n p : V) : Int := n.x * p.x + n.y * p.y + n.z * p.z

/-- Certificate. `sep n c`: the plane n·p = c has all of A (during the whole motion) strictly below it and
all of B on or above it. The other constructors divide A, B or the time interval. -/
inductive S
  | sep (n : V) (c : Int)
  | splitA (k : Nat) (l r : S)
  | splitB (k : Nat) (l r : S)
  | splitT (m : V) (l r : S)

def below (n : V) (c : Int) (o : V) (t : Tri) : Bool :=
  decide (dot n (t.a.add o) < c) && decide (dot n (t.b.add o) < c) && decide (dot n (t.c.add o) < c)

def above (n : V) (c : Int) (t : Tri) : Bool :=
  decide (c ≤ dot n t.a) && decide (c ≤ dot n t.b) && decide (c ≤ dot n t.c)

/-- `A` moves from offset `o` to offset `e` in a straight line; `B` stands still. -/
def chk : S → List Tri → List Tri → V → V → Bool
  | .sep n c, A, B, o, e => A.all (fun t => below n c o t && below n c e t) && B.all (above n c)
  | .splitA k l r, A, B, o, e => chk l (A.take k) B o e && chk r (A.drop k) B o e
  | .splitB k l r, A, B, o, e => chk l A (B.take k) o e && chk r A (B.drop k) o e
  | .splitT m l r, A, B, o, e =>
    decide (2 * m.x = o.x + e.x) && decide (2 * m.y = o.y + e.y) && decide (2 * m.z = o.z + e.z) &&
    chk l A B o m && chk r A B m e

/-- A turn of `A` about the line parallel to y through (cx, ·, cz), by any angle from 0 to tn/td radians (at most 1).
Every point of `A` then stays in the parallelogram spanned by four corner images: cosine between cn/d and 1, sine between
0 and sn/d. Corner images are scaled by d, so they are whole numbers; `B` is compared after scaling by d too. -/
structure Turn where
  cx : Int
  cz : Int
  tn : Int
  td : Int
  cn : Int
  sn : Int
  d : Int

/-- `d` times the image of `v` with cosine a/d and sine b/d. -/
def corner (r : Turn) (a b : Int) (v : V) : V :=
  ⟨r.d * r.cx + a * (v.x - r.cx) + b * (v.z - r.cz), r.d * v.y, r.d * r.cz + a * (v.z - r.cz) - b * (v.x - r.cx)⟩

def belowT (r : Turn) (n : V) (c : Int) (v : V) : Bool :=
  decide (dot n (corner r r.cn 0 v) < c) && decide (dot n (corner r r.d 0 v) < c) &&
  decide (dot n (corner r r.cn r.sn v) < c) && decide (dot n (corner r r.d r.sn v) < c)

def aboveT (r : Turn) (n : V) (c : Int) (t : Tri) : Bool :=
  decide (c ≤ r.d * dot n t.a) && decide (c ≤ r.d * dot n t.b) && decide (c ≤ r.d * dot n t.c)

/-- The corners really bound the turn: cn/d ≤ 1 - θ²/2 ≤ cos, sin ≤ θ ≤ sn/d, for θ = tn/td ≤ 1. -/
def turnOk (r : Turn) : Bool :=
  decide (0 < r.td) && decide (0 ≤ r.tn) && decide (r.tn ≤ r.td) && decide (0 < r.d) && decide (r.cn ≤ r.d) &&
  decide (2 * r.td * r.td * r.cn ≤ r.d * (2 * r.td * r.td - r.tn * r.tn)) && decide (r.tn * r.d ≤ r.sn * r.td)

def chkT (r : Turn) : S → List Tri → List Tri → Bool
  | .sep n c, A, B => A.all (fun t => belowT r n c t.a && belowT r n c t.b && belowT r n c t.c) && B.all (aboveT r n c)
  | .splitA k l q, A, B => chkT r l (A.take k) B && chkT r q (A.drop k) B
  | .splitB k l q, A, B => chkT r l A (B.take k) && chkT r q A (B.drop k)
  | .splitT _ _ _, _, _ => false

def chkTurn (r : Turn) (s : S) (A B : List Tri) : Bool := turnOk r && chkT r s A B

end ToyMotion
