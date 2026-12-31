"""``pumpgrok rug watch``: post-entry read-only safety checks."""

from __future__ import annotations

import argparse
import json
import sys

from pumpgrok.cli.codes import EXIT_OK
from pumpgrok.cli.errors import _say, _tool_error
from pumpgrok.cli.wiring import _run_wired
from pumpgrok.config.settings import Settings
from pumpgrok.core.errors import PumpgrokError
from pumpgrok.core.tool import Tool
from pumpgrok.ledger.paths import PAPER_LEDGER_PATH
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import WallClock
from pumpgrok.tools import WATCH_TOOLS, run_rug_watch


async def _watch_use(tools: list[Tool], settings: Settings) -> int:
    by_name = {tool.spec.name: tool for tool in tools}
    store = LedgerStore(PAPER_LEDGER_PATH)
    try:
        envelope = await run_rug_watch(
            tools=by_name,
            store=store,
            clock=WallClock(),
            thresholds=settings.safety.thresholds,
        )
    except PumpgrokError as exc:
        return _tool_error("rug watch", exc.code, exc.message)
    finally:
        store.close()
    _say(sys.stdout, json.dumps(envelope))
    return EXIT_OK


def rug_watch_verb(args: argparse.Namespace, settings: Settings) -> int:
    """Resolve RUG grants, then run the read-only watch."""
    del args

    async def use(tools: list[Tool]) -> int:
        return await _watch_use(tools, settings)

    return _run_wired("rug watch", "rug", settings, WATCH_TOOLS, use)
