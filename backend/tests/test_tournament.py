from modelmate.persistence import Repository, init_db
from modelmate.schemas import AgentSpec, MatchConfig
from modelmate.tournament import TournamentConfig, run_tournament, schedule
from modelmate.tournament.openings import OPENINGS


def _cfg(**kw):
    return TournamentConfig(
        participants=[AgentSpec(kind="random", options={"think_ms": 0}),
                      AgentSpec(kind="heuristic", options={"think_ms": 0}),
                      AgentSpec(kind="random", label="Random2", options={"think_ms": 0})],
        base=MatchConfig(move_delay_ms=0, eval_enabled=False), seed=3, **kw)


def test_round_robin_schedule_covers_all_pairs():
    jobs = schedule(_cfg(games_per_pairing=4))
    pairs = {frozenset(j[:2]) for j in jobs}
    assert len(pairs) == 3 and all(j[3] == 4 for j in jobs)


def test_paired_openings_play_each_twice():
    jobs = schedule(_cfg(openings=["Ruy Lopez", "Slav Defence"]))
    assert len(jobs) == 6 and all(j[3] == 2 for j in jobs)
    assert {j[2] for j in jobs} == {OPENINGS["Ruy Lopez"], OPENINGS["Slav Defence"]}


async def test_tournament_runs_and_persists():
    repo = Repository(init_db("sqlite:///:memory:"))
    out = await run_tournament(_cfg(games_per_pairing=2), repo)
    assert sum(out["standings"].values()) <= 6 and len(out["matches"]) == 3
    assert len(repo.all_games()) == 6
