import MotionCheck
/-! Command-line front end: reads one motion problem and its certificate, prints ACCEPT or REJECT.
The parser is ordinary code; the decision is `ToyMotion.chk`, proved sound in `Motion.lean`. -/
open ToyMotion

def rdTok (ts : Array String) (i : Nat) : Except String String :=
  if h : i < ts.size then .ok ts[i] else .error "unexpected end of file"

def rdInt (ts : Array String) (i : Nat) : Except String Int := do
  match (← rdTok ts i).toInt? with
  | some n => .ok n
  | none => .error s!"not a number at token {i}"

def rdV (ts : Array String) (i : Nat) : Except String V := do
  return ⟨← rdInt ts i, ← rdInt ts (i + 1), ← rdInt ts (i + 2)⟩

def rdTris (ts : Array String) (i n : Nat) : Except String (List Tri) := do
  let mut out : Array Tri := #[]
  for k in [0:n] do
    let j := i + 9 * k
    out := out.push ⟨← rdV ts j, ← rdV ts (j + 3), ← rdV ts (j + 6)⟩
  return out.toList

partial def rdS (ts : Array String) (i : Nat) : Except String (S × Nat) := do
  match ← rdTok ts i with
  | "s" => return (.sep (← rdV ts (i + 1)) (← rdInt ts (i + 4)), i + 5)
  | "a" =>
    let k ← rdInt ts (i + 1)
    let (l, j) ← rdS ts (i + 2)
    let (r, m) ← rdS ts j
    return (.splitA k.toNat l r, m)
  | "b" =>
    let k ← rdInt ts (i + 1)
    let (l, j) ← rdS ts (i + 2)
    let (r, m) ← rdS ts j
    return (.splitB k.toNat l r, m)
  | "t" =>
    let v ← rdV ts (i + 1)
    let (l, j) ← rdS ts (i + 4)
    let (r, m) ← rdS ts j
    return (.splitT v l r, m)
  | x => .error s!"bad node {x}"

/-- A turn problem: `turn cx cz tn td cn sn d`, then A, B and the certificate (proved sound in `Motion.lean`). -/
def decideTurn (ts : Array String) : Except String Bool := do
  let r : Turn := ⟨← rdInt ts 1, ← rdInt ts 2, ← rdInt ts 3, ← rdInt ts 4, ← rdInt ts 5, ← rdInt ts 6, ← rdInt ts 7⟩
  let nA := (← rdInt ts 8).toNat
  let A ← rdTris ts 9 nA
  let i := 9 + 9 * nA
  let nB := (← rdInt ts i).toNat
  let B ← rdTris ts (i + 1) nB
  let (c, last) ← rdS ts (i + 1 + 9 * nB)
  if last ≠ ts.size then .error "trailing data"
  return chkTurn r c A B

def decideFile (text : String) : Except String Bool := do
  let ts := ((text.split Char.isWhitespace).toList.map (·.toString)).filter (· ≠ "") |>.toArray
  if (← rdTok ts 0) = "turn" then return ← decideTurn ts
  let nA := (← rdInt ts 0).toNat
  let A ← rdTris ts 1 nA
  let i := 1 + 9 * nA
  let nB := (← rdInt ts i).toNat
  let B ← rdTris ts (i + 1) nB
  let j := i + 1 + 9 * nB
  let o ← rdV ts j
  let e ← rdV ts (j + 3)
  let (c, last) ← rdS ts (j + 6)
  if last ≠ ts.size then .error "trailing data"
  return chk c A B o e

def main (args : List String) : IO UInt32 := do
  let mut bad := 0
  for f in args do
    match decideFile (← IO.FS.readFile f) with
    | .ok true => IO.println s!"ACCEPT {f}"
    | .ok false => IO.println s!"REJECT {f}"; bad := 1
    | .error m => IO.println s!"ERROR {f} {m}"; bad := 1
  return bad
