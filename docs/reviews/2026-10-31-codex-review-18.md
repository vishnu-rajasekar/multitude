Found three defects in `7306d16`, ranked by severity. Coordinates below are metres.

1. **P1: Bend joins can grant excessive FAR and height.** [zoning.py:242](/Users/apple/Desktop/DEV/Multitude/backend/multitude/zoning.py:242)  
   Ran an L-shaped lot with vertices `(0,0),(100,0),(100,50),(50,50),(50,100),(0,100)` and wide street edges along the inward corner. The 30.48 m band included **199.37 m² beyond true distance**, adding **111.65 m² to the R7 floor-area cap**. Point `(25,25)` is 35.36 m from those street edges, yet receives a 25 m envelope instead of the narrow portion’s 22.86 m maximum. The same join also removes excessive buildable land when used for yards. A mixed wide/narrow street case inflated the corner coverage portion too.

2. **P2: `reach_side` removes land beyond the stated distance at skewed ends.** [zoning.py:227](/Users/apple/Desktop/DEV/Multitude/backend/multitude/zoning.py:227)  
   Ran lot `(0,0),(40,0),(60,40),(0,40)`, with a 10 m band from its bottom edge. The added triangle removes **1.82 m² farther than 10 m from that edge**. Its tip `(45,10)` is 11.18 m away. Extending the straight offset to the side line does not preserve distance from the finite lot-line segment.

3. **P3: `_tidy` can grow a plan across an inward notch.** [geometry.py:124](/Users/apple/Desktop/DEV/Multitude/backend/multitude/geometry.py:124)  
   Ran polygon `(0,0),(20,0),(20,20),(10,19.995),(0,20)`. Both `trim_corners` and `_tidy` filled the notch, adding approximately **0.05 m² outside the input**. The excursion is only 5 mm, within the existing envelope-check tolerance, but the promised inward-only containment is false.

I also reproduced a **pre-existing** dropped-edge defect: a 0.2 m rear edge between `(30.1,32)` and `(29.9,32)` leaves about 10.93 m² of required yard buildable. Point `(30,31.9)`, only 0.1 m from the rear line, remains inside the ground envelope. It reproduces in `HEAD^`, so it is not a regression from this commit.

Executed:

- `git show HEAD`, relevant source reads, and comparisons with parent code loaded in memory.
- Hand-worked reflex, L-shaped, curved, skewed, mixed-street and tiny-edge cases, compared with distance buffers.
- Fill on 30 study lots: 20 to 65 ms each; no invalid polygons or material containment/nesting failures. One reported setback failure also reproduced with parent Fill code.
- **27 tests passed**, with the file-writing integration test excluded.
- In-memory stale-option regeneration for Fill, Bars and Court preserved edits and locks and returned current geometry. A `fill.base0.step1` edit replayed at floor heights of 3.0 and 3.1 m.

I did not execute browser interactions, the full suite, builds or external zoning verification. Persistence was disabled for service checks. I changed no files.