# WO1c1 — Small matrix inverse

Create `src/aeroforge/core/fc/linalg.py`. Python 3.12, standard library only, type hints. Do not edit other files.

Write exactly one function:

```python
def invert(matrix: list[list[float]]) -> list[list[float]]: ...
```

- Input: a square matrix (list of rows), size 1 to 6.
- Output: its inverse, computed with Gauss–Jordan elimination with partial pivoting (pick the row with the largest
  absolute value in the current column, swap, normalise, eliminate the column from every other row).
- Do not modify the input list.
- Let `scale` be the largest absolute value of any entry of the input matrix. If `scale` is 0, or a pivot has
  absolute value < 1e-12 * scale, raise `ValueError("singular matrix")`. (The threshold is relative because real
  inputs can be very small numbers, e.g. 1e-13.)

Previous candidate divided by zero on [[0.0]]. Reject all-zero matrices before normalization.
Example [[0,0],[0,0]] has scale 0 so must raise ValueError("singular matrix"). A pivot exactly
equal to the positive threshold is allowed. Use built-in list annotations and no unused imports.

## Acceptance
- For random well-conditioned 4×4 matrices, matrix × invert(matrix) is the identity within 1e-9.
- A singular matrix raises ValueError.
- A well-conditioned matrix whose entries are all tiny (e.g. 1e-13 × a normal matrix) is inverted correctly.
- `python tests/selfbuild/test_wo1c_invert.py` exits with status 0.
