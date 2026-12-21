"""
Compute body-frame attitude error as a scaled vector from quaternion product.

Given two unit quaternions q_estimate and q_target, compute the relative rotation
expressed as a vector angle that q_estimate needs to be rotated by to align with q_target.
Uses conjugate multiplication: e = conj(estimate) * target, then scales vector part.
"""

from __future__ import annotations


def attitude_error(
    estimate: tuple[float, float, float, float],
    target: tuple[float, float, float, float],
) -> tuple[float, float, float]:
    """
    Compute attitude error vector using quaternion conjugation and Hamilton product.

    Args:
        estimate: Unit quaternion (w,x,y,z) for the current sensor estimate.
        target: Unit quaternion (w,x,y,z) for the command/target orientation.

    Returns:
        The relative rotation as a scaled vector (x, y, z).

    Algorithm:
        1. Conjugate estimate: negate x,y,z components.
        2. Multiply conj(estimate) * target using Hamilton product.
        3. If scalar part of result is negative, multiply vector by -2.
           Else, multiply vector by +2.
    """

    # Unpack quaternions: (w,x,y,z)
    we, xe, ye, ze = estimate
    wt, xt, yt, zt = target

    # Step 1: Conjugate the estimate quaternion (negate vector part)
    conjugated_estimate_w = we
    conjugated_estimate_x = -xe
    conjugated_estimate_y = -ye
    conjugated_estimate_z = -ze

    # Step 2: Hamilton product conj(estimate) * target
    # For quaternions a=(wa,ua) and b=(wb,vb):
    # scalar = wa*wb - dot(ua, vb)
    # vector = wa*vb + wb*ua + cross(ua, vb)

    # Scalar part of product
    product_scalar = conjugated_estimate_w * wt - (
        conjugated_estimate_x * xt + conjugated_estimate_y * yt + conjugated_estimate_z * zt
    )

    # Vector part of product
    product_vector_x = (conjugated_estimate_w * xt) + (wt * conjugated_estimate_x) + (
        conjugated_estimate_y * zt - conjugated_estimate_z * yt
    )
    product_vector_y = (conjugated_estimate_w * yt) + (wt * conjugated_estimate_y) + (
        conjugated_estimate_z * xt - conjugated_estimate_x * zt
    )
    product_vector_z = (conjugated_estimate_w * zt) + (wt * conjugated_estimate_z) + (
        conjugated_estimate_x * yt - conjugated_estimate_y * xt
    )

    # Step 3: Scale vector components based on sign of scalar part
    if product_scalar < 0:
        scale = -2.0
    else:
        scale = 2.0

    error_x = product_vector_x * scale
    error_y = product_vector_y * scale
    error_z = product_vector_z * scale

    return (error_x, error_y, error_z)
