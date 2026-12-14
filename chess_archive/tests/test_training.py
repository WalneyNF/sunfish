from chess_archive.archive import ChessArchive
from chess_archive.training import build_query, create_experiment, run_safe_sql


def make_pgn(count=10):
    chunks = []
    for i in range(count):
        result = "1-0" if i % 2 == 0 else "0-1"
        chunks.append(
            f'[Event "Event {i}"]\n'
            f'[White "Player {i}"]\n'
            f'[Black "Opponent {i}"]\n'
            f'[Result "{result}"]\n'
            f'[WhiteElo "{2500 + i}"]\n'
            f'[BlackElo "{2450 + i}"]\n'
            f'[ECO "C20"]\n\n1. e4 e5 2. Nf3 Nc6 {result}\n'
        )
    return "\n".join(chunks)


def test_visual_query_builder_uses_bound_parameters(tmp_path):
    pgn = tmp_path / "games.pgn"
    pgn.write_text(make_pgn(), encoding="utf-8")
    with ChessArchive(tmp_path / "library.sqlite3") as archive:
        archive.import_path(pgn)
        query, params = build_query({
            "logic": "AND",
            "conditions": [
                {"field": "white_elo", "op": "gte", "value": 2505},
                {"field": "event", "op": "contains", "value": "Event"},
            ],
        })
        rows = archive.db.execute(query, params).fetchall()
        assert len(rows) == 5
        assert "?" in query
        assert params == [2505, "%Event%"]


def test_read_only_sql_requires_id_and_blocks_writes(tmp_path):
    pgn = tmp_path / "games.pgn"
    pgn.write_text(make_pgn(2), encoding="utf-8")
    with ChessArchive(tmp_path / "library.sqlite3") as archive:
        archive.import_path(pgn)
        result = run_safe_sql(archive.db, "SELECT id, white FROM games", limit=10)
        assert result["total"] == 2
        assert len(result["games"]) == 2
        try:
            run_safe_sql(archive.db, "DELETE FROM games")
        except ValueError:
            pass
        else:
            raise AssertionError("DELETE must be rejected")
        try:
            run_safe_sql(archive.db, "SELECT white FROM games")
        except ValueError as exc:
            assert "coluna id" in str(exc)
        else:
            raise AssertionError("Queries without id must be rejected")


def test_create_experiment_exports_reproducible_splits(tmp_path, monkeypatch):
    pgn = tmp_path / "games.pgn"
    pgn.write_text(make_pgn(10), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    with ChessArchive(tmp_path / "library.sqlite3") as archive:
        archive.import_path(pgn)
        result = create_experiment(archive.db, "teste_dataset", {"logic": "AND", "conditions": []}, seed=7)
        assert result["count"] == 10
        assert result["splits"] == {"train": 8, "validation": 1, "test": 1}
        for filename in ("train.pgn", "validation.pgn", "test.pgn", "manifest.json", "selection.sql"):
            assert (tmp_path / "training_runs" / "teste_dataset" / filename).exists()
        assert archive.stats()["games"] == 10
