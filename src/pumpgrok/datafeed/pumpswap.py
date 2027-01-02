"""PumpSwap pool reads for paper pricing after bonding-curve graduation.

Paper fills stay integer constant-product math. Graduated tokens are priced
from the canonical PumpSwap pool vaults (plus ``virtual_quote_reserves``),
never from a Jupiter quote. This module only reads accounts; it never signs
or sends.
"""

from __future__ import annotations

import base64
import hashlib
import struct
from typing import Any, Final

from pumpgrok.datafeed.logs import PUMP_PROGRAM_ID

PUMPSWAP_PROGRAM_ID: Final[str] = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
WSOL_MINT: Final[str] = "So11111111111111111111111111111111111111112"
CANONICAL_POOL_INDEX: Final[int] = 0

#: Anchor account discriminator for ``Pool``: sha256("account:Pool")[:8].
POOL_DISCRIMINATOR: Final[bytes] = hashlib.sha256(b"account:Pool").digest()[:8]

_POOL_MIN_LEN: Final[int] = 203
_BASE_MINT_OFF: Final[int] = 43
_QUOTE_MINT_OFF: Final[int] = 75
_BASE_VAULT_OFF: Final[int] = 139
_QUOTE_VAULT_OFF: Final[int] = 171
_VIRTUAL_QUOTE_OFF: Final[int] = 245
_VIRTUAL_QUOTE_LEN: Final[int] = 16
_BASE58: Final[str] = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BASE58_INDEX: Final[dict[str, int]] = {char: idx for idx, char in enumerate(_BASE58)}
_FIELD: Final[int] = 2**255 - 19
_D: Final[int] = (-121665 * pow(121666, _FIELD - 2, _FIELD)) % _FIELD
_PDA_MARKER: Final[bytes] = b"ProgramDerivedAddress"
_PUBKEY_BYTES: Final[int] = 32

#: Bonding-curve discriminator and the 49-byte prefix shared by later account sizes.
CURVE_DISCRIMINATOR: Final[bytes] = bytes.fromhex("17b7f83760d8ac60")
_CURVE_PREFIX: Final[struct.Struct] = struct.Struct("<8sQQQQQB")
CURVE_PREFIX_LEN: Final[int] = _CURVE_PREFIX.size


class PumpSwapDecodeError(ValueError):
    """Pool or vault bytes are not a usable PumpSwap reading."""


def pubkey_bytes(text: str) -> bytes:
    """Decode a base58 pubkey to 32 bytes."""
    number = 0
    for char in text:
        digit = _BASE58_INDEX.get(char)
        if digit is None:
            raise PumpSwapDecodeError("pubkey is not base58")
        number = number * 58 + digit
    leading = len(text) - len(text.lstrip("1"))
    body = number.to_bytes((number.bit_length() + 7) // 8, "big") if number else b""
    raw = b"\x00" * leading + body
    if len(raw) > _PUBKEY_BYTES:
        raise PumpSwapDecodeError("pubkey is longer than 32 bytes")
    return raw.rjust(_PUBKEY_BYTES, b"\x00")


def pubkey_text(raw: bytes) -> str:
    """Encode 32 pubkey bytes as base58."""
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


def find_program_address(seeds: list[bytes], program_id: bytes) -> bytes:
    """Return the PDA for ``seeds`` under ``program_id``."""
    for bump in range(255, -1, -1):
        hashed = hashlib.sha256(b"".join(seeds) + bytes([bump]) + program_id + _PDA_MARKER).digest()
        if not _is_on_curve(hashed):
            return hashed
    raise PumpSwapDecodeError("no off-curve program address for these seeds")


def bonding_curve_pda(mint: str) -> str:
    """Bonding-curve account for ``mint`` (seeds ``bonding-curve``, mint)."""
    pda = find_program_address(
        [b"bonding-curve", pubkey_bytes(mint)],
        pubkey_bytes(PUMP_PROGRAM_ID),
    )
    return pubkey_text(pda)


def pump_pool_authority_pda(mint: str) -> str:
    """Pump ``pool-authority`` PDA that creates the canonical migrated pool."""
    pda = find_program_address(
        [b"pool-authority", pubkey_bytes(mint)],
        pubkey_bytes(PUMP_PROGRAM_ID),
    )
    return pubkey_text(pda)


def canonical_pumpswap_pool_pda(mint: str, quote_mint: str = WSOL_MINT) -> str:
    """Canonical PumpSwap pool for a pump.fun mint (index 0, pool-authority creator)."""
    creator = pubkey_bytes(pump_pool_authority_pda(mint))
    pda = find_program_address(
        [
            b"pool",
            CANONICAL_POOL_INDEX.to_bytes(2, "little"),
            creator,
            pubkey_bytes(mint),
            pubkey_bytes(quote_mint),
        ],
        pubkey_bytes(PUMPSWAP_PROGRAM_ID),
    )
    return pubkey_text(pda)


def decode_account_bytes(value: object) -> bytes:
    """Raw account bytes from a base64 ``getAccountInfo`` value."""
    if not isinstance(value, dict):
        raise PumpSwapDecodeError("account value is not an object")
    data = value.get("data")
    if not isinstance(data, list) or len(data) != 2 or data[1] != "base64":
        raise PumpSwapDecodeError("account is not base64-encoded bytes")
    try:
        return base64.b64decode(data[0], validate=True)
    except (ValueError, TypeError) as exc:
        raise PumpSwapDecodeError("account base64 is malformed") from exc


def decode_curve_prefix(data: bytes) -> tuple[int, int, bool]:
    """Decode virtual SOL, virtual tokens and the completion flag from a curve account.

    Live accounts may be longer than 49 bytes after later field appends. The
    verified prefix is enough to decide graduation and, while the curve is
    open, to price a paper fill. The 166-byte assumed layout (token mint after
    the discriminator) is refused.
    """
    if len(data) < CURVE_PREFIX_LEN:
        raise PumpSwapDecodeError(f"curve account shorter than {CURVE_PREFIX_LEN} bytes")
    discriminator, vtok, vsol, _rtok, _rsol, supply, complete = _CURVE_PREFIX.unpack_from(data)
    if discriminator != CURVE_DISCRIMINATOR:
        raise PumpSwapDecodeError("invalid bonding curve discriminator")
    if complete not in (0, 1):
        raise PumpSwapDecodeError("curve completion flag is not boolean")
    if not complete and (vsol <= 0 or vtok <= 0 or supply <= 0):
        raise PumpSwapDecodeError("open curve reserves are not positive")
    return int(vsol), int(vtok), bool(complete)


def decode_pool_vaults(data: bytes, *, mint: str) -> tuple[str, str, int]:
    """Return ``(base_vault, quote_vault, virtual_quote_reserves)`` for ``mint``."""
    if len(data) < _POOL_MIN_LEN:
        raise PumpSwapDecodeError("pool account is shorter than the vault fields")
    if data[:8] != POOL_DISCRIMINATOR:
        raise PumpSwapDecodeError("invalid PumpSwap pool discriminator")
    base_mint = pubkey_text(data[_BASE_MINT_OFF : _BASE_MINT_OFF + 32])
    quote_mint = pubkey_text(data[_QUOTE_MINT_OFF : _QUOTE_MINT_OFF + 32])
    if base_mint != mint:
        raise PumpSwapDecodeError("pool base mint does not match the order mint")
    if quote_mint != WSOL_MINT:
        raise PumpSwapDecodeError("pool quote mint is not wrapped SOL")
    base_vault = pubkey_text(data[_BASE_VAULT_OFF : _BASE_VAULT_OFF + 32])
    quote_vault = pubkey_text(data[_QUOTE_VAULT_OFF : _QUOTE_VAULT_OFF + 32])
    virtual = 0
    if len(data) >= _VIRTUAL_QUOTE_OFF + _VIRTUAL_QUOTE_LEN:
        virtual = int.from_bytes(
            data[_VIRTUAL_QUOTE_OFF : _VIRTUAL_QUOTE_OFF + _VIRTUAL_QUOTE_LEN],
            "little",
            signed=True,
        )
    return base_vault, quote_vault, virtual


def token_account_amount(value: object) -> int:
    """Token base units from a jsonParsed token account."""
    if not isinstance(value, dict):
        raise PumpSwapDecodeError("token account value is not an object")
    data = value.get("data")
    parsed: Any
    if isinstance(data, dict):
        parsed = data.get("parsed")
    else:
        raise PumpSwapDecodeError("token account is not jsonParsed")
    if not isinstance(parsed, dict):
        raise PumpSwapDecodeError("token account parsed body is missing")
    info = parsed.get("info")
    if not isinstance(info, dict):
        raise PumpSwapDecodeError("token account info is missing")
    amount = info.get("tokenAmount")
    if not isinstance(amount, dict) or "amount" not in amount:
        raise PumpSwapDecodeError("token account amount is missing")
    try:
        units = int(str(amount["amount"]))
    except (TypeError, ValueError) as exc:
        raise PumpSwapDecodeError("token account amount is not an integer") from exc
    if units <= 0:
        raise PumpSwapDecodeError("token account amount is not positive")
    return units
