"""Verhoeff Check Digit Algorithm.

PRD Section 6.5 (P0-ID-1):
- Algorithm: Verhoeff on the 7 digits of UHID.
- Catches 100% of single-digit substitution errors and 100% of adjacent transposition errors.
- Proved over 10,000 random UHIDs in automated tests.
"""

# The dihedral group D5 multiplication table
D_TABLE: tuple[tuple[int, ...], ...] = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)

# Permutation table
P_TABLE: tuple[tuple[int, ...], ...] = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)

# Multiplicative inverse table in D5
INV_TABLE: tuple[int, ...] = (0, 4, 3, 2, 1, 5, 6, 7, 8, 9)


def compute_verhoeff_check_digit(number_str: str) -> int:
    """Compute single Verhoeff check digit for numeric string.

    Args:
        number_str: Digits only string.

    Returns:
        Integer check digit (0-9).
    """
    if not number_str.isdigit():
        raise ValueError(f"Verhoeff input must consist of digits only: '{number_str}'")

    c = 0
    # Digits traversed right-to-left, position index starts at 1
    for i, char in enumerate(reversed(number_str), start=1):
        val = int(char)
        c = D_TABLE[c][P_TABLE[i % 8][val]]

    return INV_TABLE[c]


def validate_verhoeff(number_with_check_digit: str) -> bool:
    """Validate numeric string ending in its Verhoeff check digit.

    Args:
        number_with_check_digit: String of digits where the last character is the check digit.

    Returns:
        True if valid according to Verhoeff check, False otherwise.
    """
    if not number_with_check_digit or not number_with_check_digit.isdigit():
        return False

    c = 0
    # Digits traversed right-to-left, position index starts at 0 (the check digit itself)
    for i, char in enumerate(reversed(number_with_check_digit)):
        val = int(char)
        c = D_TABLE[c][P_TABLE[i % 8][val]]

    return c == 0
