"""Bonding-curve program-derived address for a mint (read-only).

Pump.fun curve accounts sit at PDA seeds ``["bonding-curve", mint]`` under
the pump program. Derivation is pure Python: SHA-256 plus an Ed25519
off-curve test. No RPC, no signing, and no endpoint values.
"""

from __future__ import annotations

import hashlib

from pumpgrok.datafeed.logs import PUMP_PROGRAM_ID

_BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_INDEX = {char: idx for idx, char in enumerate(_BASE58)}
_FIELD = 2**255 - 19
_D = (-121665 * pow(121666, _FIELD - 2, _FIELD)) % _FIELD
_PDA_MARKER = b"ProgramDerivedAddress"
_CURVE_SEED = b"bonding-curve"
_PUBKEY_BYTES = 32


def _base58_decode(text: str) -> bytes:
    number = 0
    for char in text:
        digit = _INDEX.get(char)
        if digit is None:
            raise ValueError("character outside the base58 alphabet")
        number = number * 58 + digit
    leading = len(text) - len(text.lstrip("1"))
    body = number.to_bytes((number.bit_length() + 7) // 8, "big") if number else b""
    raw = b"\x00" * leading + body
    if len(raw) > _PUBKEY_BYTES:
        raise ValueError("base58 value is longer than 32 bytes")
    return raw.rjust(_PUBKEY_BYTES, b"\x00")


def _base58_encode(raw: bytes) -> str:
    number = int.from_bytes(raw, "big")
    digits: list[str] = []
    while number:
        number, remainder = divmod(number, 58)
        digits.append(_BASE58[remainder])
    leading = len(raw) - len(raw.lstrip(b"\x00"))
    return "1" * leading + "".join(reversed(digits))


def _is_on_curve(raw: bytes) -> bool:
    """True when ``raw`` decompresses as an Ed25519 point (Solana PDA rule)."""
    if len(raw) != _PUBKEY_BYTES:
        return False
    y = int.from_bytes(raw, "little") & ((1 << 255) - 1)
    if y >= _FIELD:
        return False
    y2 = (y * y - 1) * pow((_D * y * y + 1) % _FIELD, _FIELD - 2, _FIELD) % _FIELD
    return y2 == 0 or pow(y2, (_FIELD - 1) // 2, _FIELD) == 1


def find_program_address(seeds: list[bytes], program_id: bytes) -> tuple[bytes, int]:
    """Return the PDA and bump for ``seeds`` under ``program_id``."""
    for bump in range(255, -1, -1):
        hashed = hashlib.sha256(b"".join(seeds) + bytes([bump]) + program_id + _PDA_MARKER).digest()
        if not _is_on_curve(hashed):
            return hashed, bump
    raise ValueError("no off-curve program address for these seeds")


def bonding_curve_pda(mint: str) -> str:
    """Bonding-curve account address for ``mint``. Raises ValueError if undecodable."""
    mint_bytes = _base58_decode(mint)
    program = _base58_decode(PUMP_PROGRAM_ID)
    pda, _bump = find_program_address([_CURVE_SEED, mint_bytes], program)
    return _base58_encode(pda)
