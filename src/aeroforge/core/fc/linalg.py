#!/usr/bin/env python3
"""Linear Algebra Functions.

This module provides basic linear algebra operations, specifically matrix inversion
using Gauss-Jordan elimination with partial pivoting.
"""


def invert(matrix: list[list[float]]) -> list[list[float]]:
    """Invert a square matrix using Gauss-Jordan elimination with partial pivoting.
    
    Args:
        matrix: A square matrix (list of rows) of size 1 to 6.
        
    Returns:
        The inverse of the input matrix.
        
    Raises:
        ValueError: If the matrix is singular or all zeros, or if pivot values
        are too small relative to the scale of the input matrix (threshold 1e-12 * scale).
    """
    n = len(matrix)
    if n == 0:
        raise ValueError("singular matrix")
    
    # Check for all-zero matrix or empty rows
    min_len = min(len(mat_row) for mat_row in matrix)
    if min_len != n:
        raise ValueError("non-square matrix")
    
    # Calculate scale (max absolute value)
    scale = 0.0
    for mat_row in matrix:
        for val in mat_row:
            abs_val = abs(val)
            if abs_val > scale:
                scale = abs_val
    
    # Handle all-zero matrix case
    if scale == 0.0:
        raise ValueError("singular matrix")
    
    # Create augmented matrix [A | I]
    aug: list[list[float]] = []
    for i, mat_row in enumerate(matrix):
        new_row = mat_row.copy()  # Don't modify original
        # Add identity part (avoid modifying input list)
        id_part = [1.0 if i == j else 0.0 for j in range(n)]
        augmented_row = new_row + id_part
        aug.append(augmented_row)
    
    # Gauss-Jordan elimination with partial pivoting
    for col in range(n):
        # Partial pivoting: find row with largest absolute value in current column
        pivot_row = col
        max_val = abs(aug[col][col])
        for row in range(col + 1, n):
            val = aug[row][col]
            if abs(val) > max_val:
                max_val = abs(val)
                pivot_row = row
        
        # Check relative threshold (1e-12 * scale)
        if max_val < 1e-12 * scale:
            raise ValueError("singular matrix")
        
        # Swap rows if necessary
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        
        # Normalize pivot row (make pivot element 1)
        divisor = aug[col][col]
        for j in range(2 * n):
            aug[col][j] /= divisor
        
        # Eliminate column from other rows
        for i in range(n):
            if i != col:
                factor = aug[i][col]
                for j in range(2 * n):
                    aug[i][j] -= factor * aug[col][j]
    
    # Extract inverse matrix from the right side of augmented matrix
    inverse: list[list[float]] = []
    for row in range(n):
        inv_row = [aug[row][n + col] for col in range(n)]
        inverse.append(inv_row)
        
    return inverse