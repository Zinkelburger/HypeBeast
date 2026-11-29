"""hb_coord's decision_line: the move played, with a score and a line.

    python3 tests/test_decision_line.py

Pages show the move HypeBeast decided on first, with its score. When that
move is not the first move of the last printed main line (it came from the
extension, the comparison or a world), the ordinary info lines give it no
score. With coordination on, hb_coord carries "decision_line" whenever the
seat plays a move and a search of the board as it stands had exactly that
move as its best root move in that go. A world's search never supplies it:
it scores pieces that have not arrived. Checked here, on positions from openings/*.json and the README's
example:

- present only with a move, never with a pass or without coordination;
- its move is the move in bestmove (the last hb_coord, which the draw
  policy's own line replaces when it changes the move);
- its score is the source search's: the main search's matches main_score_cp
  and main_depth in hb_summary, the extension's extension_depth, the
  comparison's common_depth;
- its pv starts with the move and is legal on the seat's board (referee);
- at least one decision that differs from the main line's first move has it.
"""

from __future__ import annotations

import json
import sys

from hbutil import ROOT, Bughouse, Engine, STARTING_FEN, parse_bestmove, summary_fields

failures = 0


def check(ok: bool, what: str, detail: str = "") -> None:
    global failures
    failures += not ok
    print(f"[{'ok' if ok else 'FAIL'}] {what}" + (f": {detail}" if detail else ""))


def mate_cp(n: int) -> int:
    """The summary's cp for 'mate n' (UCI moves): +-(100000 - plies)."""
    return 100000 - (2 * n - 1) if n > 0 else -100000 + (-2 * n)


def pv_problem(prefix: list[str], board: int, pv: list[str]) -> str:
    g = Bughouse(STARTING_FEN, STARTING_FEN)
    for tok in prefix:
        g.push(int(tok[0]) - 1, tok[1:])
    for i, move in enumerate(pv):
        if not g.is_legal(board, move):
            return f"ply {i + 1} {move} illegal after {' '.join(pv[:i])}"
        g.push(board, move)
    return ""


def run(name: str, prefix: list[str], seat: str, team: str, go: str, clocks=None,
        advantage=None, coordination: bool = True, options: dict | None = None) -> dict:
    """One go in a fresh process, as the positions were chosen."""
    opts = {"Threads": 1, "Hash": 64, "Seat": seat, "Team": team,
            "Coordination": "true" if coordination else "false", **(options or {})}
    if clocks:
        opts["Clocks"] = ",".join(map(str, clocks))
    if advantage is not None:
        opts["TimeAdvantage"] = "true" if advantage else "false"
    e = Engine(options=opts)
    try:
        e.send("position startpos moves " + " ".join(prefix))
        lines = e.go(go, timeout=300)
    finally:
        e.close()
    board = 0 if seat[0] == "A" else 1
    ours = parse_bestmove(lines)[board]
    coords = [json.loads(l[len("info string hb_coord "):]) for l in lines
              if l.startswith("info string hb_coord ")]
    main = [l for l in lines if l.startswith("info depth") and " pv " in l]
    main_first = main[-1].split(" pv ")[1].split()[0] if main else None
    s = summary_fields(lines)
    dl = coords[-1].get("decision_line") if coords else None
    problems = []
    if not coordination:
        if coords:
            problems.append("hb_coord without coordination")
    elif ours == "pass":
        if any("decision_line" in c for c in coords):
            problems.append("decision_line with a pass")
    elif dl is not None:
        if dl["move"] != ours:
            problems.append(f"move {dl['move']} != bestmove {ours}")
        if not dl["pv"] or dl["pv"][0] != dl["move"]:
            problems.append(f"pv {dl['pv']} does not start with the move")
        if ("cp" in dl) == ("mate" in dl):
            problems.append("needs exactly one of cp and mate")
        why = pv_problem(prefix, board, dl["pv"])
        if why:
            problems.append("pv " + why)
        cp = dl["cp"] if "cp" in dl else mate_cp(dl["mate"])
        src = dl.get("source")
        if src not in ("main", "extension", "compare", "safety", "avoid_draw"):
            problems.append(f"source {src} is not a search of the board as it stands")
        if src == "main" and (str(cp) != s.get("main_score_cp") or str(dl["depth"]) != s.get("main_depth")):
            problems.append(f"main: cp {cp} depth {dl['depth']} vs summary "
                            f"{s.get('main_score_cp')} {s.get('main_depth')}")
        if src == "extension" and (s.get("extension_used") != "1" or str(dl["depth"]) != s.get("extension_depth")):
            problems.append(f"extension: depth {dl['depth']} vs summary {s.get('extension_depth')} "
                            f"used={s.get('extension_used')}")
        if src == "compare" and str(dl["depth"]) != s.get("common_depth"):
            problems.append(f"compare: depth {dl['depth']} vs common_depth {s.get('common_depth')}")
    detail = (f"reason={coords[-1]['reason'] if coords else '-'} bestmove={ours} main_first={main_first} "
              + (f"line={dl['move']} {('cp ' + str(dl['cp'])) if 'cp' in dl else ('mate ' + str(dl['mate']))} "
                 f"depth {dl['depth']} {dl['source']}" if dl else "no line"))
    check(not problems, f"{name} {go}" + ("" if coordination else " Coordination=false"),
          "; ".join(problems) if problems else detail)
    return {"ours": ours, "dl": dl, "main_first": main_first, "coords": coords}


# (set, index) from openings/*.json. With go nodes 300000 and 600000 in fresh
# processes (Threads 1, Hash 64) these gave: feed_set[5] a world switch that only
# a world's search scored (no decision_line); hold_race_set[18] the
# extension's move (mated in one either way); loss_set_hivemind_earlier[11] a
# world switch scored by the comparison at 300k; hold_set[5] kept_main at 300k and a switch at 600k;
# loss_set_hivemind[13] an exposure veto to a move no search had as its best
# (no decision_line); hold_set[0] a mate score from the main search (mated in
# two, hold declined); hold_set[1] a hold (a pass); loss_set_hivemind[2] a stall.
FIXTURES = [("feed_set", 5), ("hold_race_set", 18), ("loss_set_hivemind_earlier", 11),
            ("hold_set", 5), ("loss_set_hivemind", 13), ("hold_set", 0), ("hold_set", 1),
            ("loss_set_hivemind", 2)]

# tests/test_draw.py, game 4: the draw policy replaces g4h3 (it lets Black
# repeat the board) with the result of its own search, and prints a second
# hb_coord, whose decision_line is the move played.
DRAW_GAME4 = {"seat": "Awhite", "clocks": [92474, 89399, 92207, 89666], "advantage": True}


def main() -> int:
    # The README's example: no arrivals, so the extension may supply the move
    example = ["1e2e4", "1d7d5", "1e4d5", "1g8f6", "1b1c3"]
    r = run("example", example, "Ablack", "black", "go nodes 600000")
    check(r["dl"] is not None, "example has a decision_line")
    run("example", example, "Ablack", "black", "go nodes 100000")   # short search, v3 rule
    run("example", example, "Ablack", "black", "go nodes 300000", coordination=False)

    sets = {f.stem: json.loads(f.read_text()) for f in sorted((ROOT / "openings").glob("*.json"))}
    differs, sources = [], set()
    for stem, i in FIXTURES:
        item = sets[stem][i]
        for go in ("go nodes 300000", "go nodes 600000"):
            r = run(f"{stem}[{i}]", item["prefix"], item["seat"], item["team"], go,
                    item.get("clocks"), item.get("advantage"))
            if r["dl"]:
                sources.add(r["dl"]["source"])
            if r["ours"] != "pass" and r["main_first"] != r["ours"]:
                differs.append((stem, i, go.split()[-1], r["ours"], r["dl"]["source"] if r["dl"] else None))
    check(any(src for *_, src in differs),
          "a decision that is not the main line's first move has a decision_line", f"{differs}")
    check(sources - {"main"} != set(), "a decision_line from a search other than the main one",
          f"sources {sorted(sources)}")

    from test_draw import GAMES
    r = run("draw game 4", GAMES["game4"]["prefix"], DRAW_GAME4["seat"], "white", "go nodes 1000000",
            DRAW_GAME4["clocks"], DRAW_GAME4["advantage"], options={"HBAvoidDraw": "true"})
    reasons = [c["reason"] for c in r["coords"]]
    check(reasons[-1] == "avoid_draw" and r["dl"] is not None and r["dl"]["move"] == r["ours"],
          "the draw policy's hb_coord names the move it plays",
          f"reasons {reasons} line {r['dl'] and (r['dl']['move'], r['dl']['source'])} bestmove {r['ours']}")
    print(f"{failures} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
