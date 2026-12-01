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

end ToyMotion
