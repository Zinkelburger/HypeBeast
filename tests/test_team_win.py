"""HBTeamWin: the partner board's score for our team, as hb_coord prints it.

    python3 tests/test_team_win.py

Since v8 a winning chance is taken from our board's score plus B, the score
of the forecast's best partner-board line for our team, held within
HBTeamClamp. hb_coord prints B as "team_b". The seat here is Awhite on team
white, so our partner is Black on board B. Board A is the starting position.
Checked:

- uci lists HBTeamWin, on;
- B is above 0 when our partner is a queen and a rook up, with the other side
  to move there, and below 0 when our partner is that much down and to move;
- B is exactly the clamp when our partner has a forced mate;
- HBTeamClamp bounds it;
- with HBTeamWin off, hb_coord has no team_b.
"""

from __future__ import annotations

import json
import sys

from hbutil import Engine

A = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR[] w KQkq - 0 1"
WINNING = "r3k3/ppp2ppp/8/3q4/8/8/PPP2PPP/4K3[] w - - 0 1"
LOSING = "4k3/ppp2ppp/8/8/3Q4/8/PPP2PPP/R3K3[] b - - 0 1"
MATES = "r5k1/5ppp/8/8/8/8/5PPP/6K1[] b - - 0 1"

failures = 0


def check(ok: bool, what: str, detail: str = "") -> None:
    global failures
    failures += not ok
    print(f"[{'ok' if ok else 'FAIL'}] {what}" + (f": {detail}" if detail else ""))


def coords(fen_b: str, options: dict | None = None) -> list[dict]:
    """Every hb_coord of one go in a fresh process."""
    e = Engine(options={"Threads": 1, "Hash": 64, "Seat": "Awhite", "Team": "white", **(options or {})})
    try:
        e.send(f"position fen {A}|{fen_b}")
        lines = e.go("go nodes 500000", timeout=300)
    finally:
        e.close()
    return [json.loads(l[len("info string hb_coord "):]) for l in lines
            if l.startswith("info string hb_coord ")]


def team_b(fen_b: str, options: dict | None = None):
    c = coords(fen_b, options)
    return c[-1].get("team_b") if c else None


e = Engine()
listed = [l for l in e.uci_lines if l.startswith("option name HBTeamWin ")]
e.close()
check(len(listed) == 1 and listed[0].endswith("type check default true"), "uci lists HBTeamWin, on",
      listed[0] if listed else "not listed")

b = team_b(WINNING)
check(isinstance(b, int) and 0 < b <= 1500, "partner a queen and a rook up: B above 0", f"team_b={b}")
b = team_b(LOSING)
check(isinstance(b, int) and -1500 <= b < 0, "partner a queen and a rook down: B below 0", f"team_b={b}")
b = team_b(MATES)
check(b == 1500, "partner has a forced mate: B is the clamp", f"team_b={b}")
b = team_b(MATES, {"HBTeamClamp": 300})
check(b == 300, "HBTeamClamp=300 with a forced mate: B is 300", f"team_b={b}")
b = team_b(LOSING, {"HBTeamClamp": 300})
check(isinstance(b, int) and -300 <= b < 0, "HBTeamClamp=300 bounds a lost partner board", f"team_b={b}")
c = coords(WINNING, {"HBTeamWin": "false"})
check(bool(c) and all("team_b" not in x for x in c), "HBTeamWin off: no team_b in hb_coord",
      f"{len(c)} hb_coord line(s)")

print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)
