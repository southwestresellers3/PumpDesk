"""Bonding-curve PDA derivation matches the solders oracle; production code stays pure Python."""

from __future__ import annotations

from solders.pubkey import Pubkey

from pumpgrok.datafeed.logs import PUMP_PROGRAM_ID
from pumpgrok.tools.onchain.curve_pda import bonding_curve_pda

MINT = "So11111111111111111111111111111111111111112"


def test_bonding_curve_pda_matches_solders() -> None:
    expected, _bump = Pubkey.find_program_address(
        [b"bonding-curve", bytes(Pubkey.from_string(MINT))],
        Pubkey.from_string(PUMP_PROGRAM_ID),
    )
    assert bonding_curve_pda(MINT) == str(expected)
