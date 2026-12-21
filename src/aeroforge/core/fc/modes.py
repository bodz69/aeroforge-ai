#!/usr/bin/env python3
"""Flight core mode transitions."""

from aeroforge.core.fc.mode_table import TRANSITIONS


def can_transition(source: str, destination: str) -> bool:
    """Check if a transition from source to destination is allowed.
    
    Args:
        source: The current flight mode.
        destination: The target flight mode.
    
    Returns:
        True if the transition is permitted, False otherwise.
    """
    # Get allowed destinations for this source, defaulting to empty tuple for unknown sources
    transitions = TRANSITIONS.get(source, ())
    return destination in transitions

__all__ = [
    "TRANSITIONS",
    "can_transition",
]
