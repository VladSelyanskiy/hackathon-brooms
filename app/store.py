"""История партий и рейтинг. Части 5.3–5.5.

Один JSON-файл на процесс, атомарная замена через os.replace.
Без SQLite: один писатель, четыре часа, схема не нужна.

Формат файла:
    {"version": 1, "games": [{"entry": HistoryEntry, "frames": [GameState, ...]}]}

В историю попадают ТОЛЬКО сетевые партии двух людей. Локальные, против
компьютера и демо не должны менять рейтинг живых игроков.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.serialize import state_from, state_to
from contracts.contracts import (
    Color,
    GameResult,
    GameState,
    HistoryEntry,
    Player,
    RankingRow,
    Room,
    Score,
)

VERSION = 1


class StoreError(RuntimeError):
    """Хранилище недоступно или файл повреждён."""


def _score_from(data: dict[str, Any]) -> Score:
    return Score(B=int(data.get("B", 0)), R=int(data.get("R", 0)))


def _result_from(data: dict[str, Any] | None) -> GameResult | None:
    if data is None:
        return None
    return GameResult(
        reason=data["reason"],
        winner=data["winner"],
        score2=_score_from(data["score2"]),
    )


def _player_from(data: dict[str, Any]) -> Player:
    return Player(id=data["id"], name=data["name"])


def _players_from(data: dict[str, Any]) -> dict[Color, Player]:
    return {"B": _player_from(data["B"]), "R": _player_from(data["R"])}


class Store:
    """Хранилище истории и рейтинга.

    Все методы синхронные: файл маленький, а вызовы редкие (раз в партию).
    Асинхронность здесь дала бы сложность без выгоды.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._games: list[dict[str, Any]] = []
        self._load()

    # ─────────────────────────── загрузка ────────────────────────────

    def _load(self) -> None:
        if not self.path.exists():
            self._games = []
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            # Битый файл НЕ перезаписываем: лучше упасть явно, чем потерять
            # историю молча. Решение принимает оператор.
            raise StoreError(f"не удалось прочитать {self.path}: {exc}") from exc

        if not isinstance(raw, dict) or raw.get("version") != VERSION:
            raise StoreError(f"неизвестная версия файла истории: {self.path}")
        games = raw.get("games")
        if not isinstance(games, list):
            raise StoreError(f"поле games не список: {self.path}")
        self._games = games

    # ─────────────────────────── запись ──────────────────────────────

    def _flush(self) -> None:
        """Атомарная замена файла: tempfile в том же каталоге -> os.replace."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            {"version": VERSION, "games": self._games},
            ensure_ascii=False, separators=(",", ":"),
        )
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            # Временный файл не должен остаться мусором
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    # ──────────────────────── публичный API ──────────────────────────

    def save_finished(self, room: Room) -> bool:
        """Сохранить завершённую партию. True — запись добавлена.

        Upsert по game_id: повторное сохранение не дублирует.
        Только mode == "network" — остальные режимы в историю не идут.
        """
        if room.mode != "network" or room.state is None:
            return False
        if room.state.result is None:
            return False
        players = {
            color: player for color, player in room.colors.items()
            if player is not None
        }
        if len(players) != 2:
            return False

        game_id = room.id
        if any(g["entry"]["gameId"] == game_id for g in self._games):
            return False

        assert room.state.result is not None
        entry = HistoryEntry(
            game_id=game_id,
            players={"B": players["B"], "R": players["R"]},
            started_at_ms=0,
            ended_at_ms=0,
            result=room.state.result,
            mode=room.mode,
        )
        self._games.append({
            "entry": self._entry_to_dict(entry),
            "frames": [state_to(room.state)],
        })
        self._flush()
        return True

    def add_replay(
        self,
        room: Room,
        frames: list[GameState],
        started_at_ms: int = 0,
        ended_at_ms: int = 0,
    ) -> bool:
        """Сохранить партию вместе с кадрами для повтора (часть 5.5).

        started_at_ms / ended_at_ms нужны для части 5.3: «когда, кто с кем
        и с каким результатом». Без них история бесполезна.
        """
        if room.mode != "network" or room.state is None:
            return False
        if room.state.result is None:
            return False
        players = {
            color: player for color, player in room.colors.items()
            if player is not None
        }
        if len(players) != 2:
            return False
        if any(g["entry"]["gameId"] == room.id for g in self._games):
            # Партия уже в списке, но файл мог не записаться в прошлый раз
            # (OSError при _flush). Тогда сервис повторит сохранение, и молча
            # вернуть False значит потерять партию навсегда. Перезаписываем.
            self._flush()
            return False

        assert room.state.result is not None
        entry = HistoryEntry(
            game_id=room.id,
            players={"B": players["B"], "R": players["R"]},
            started_at_ms=started_at_ms,
            ended_at_ms=ended_at_ms,
            result=room.state.result,
            mode=room.mode,
        )
        self._games.append({
            "entry": self._entry_to_dict(entry),
            "frames": [state_to(f) for f in (frames or [room.state])],
        })
        self._flush()
        return True

    @staticmethod
    def _entry_to_dict(entry: HistoryEntry) -> dict[str, Any]:
        return {
            "gameId": entry.game_id,
            "mode": entry.mode,
            "players": {
                "B": {"id": entry.players["B"].id, "name": entry.players["B"].name},
                "R": {"id": entry.players["R"].id, "name": entry.players["R"].name},
            },
            "startedAtMs": entry.started_at_ms,
            "endedAtMs": entry.ended_at_ms,
            "result": {
                "reason": entry.result.reason,
                "winner": entry.result.winner,
                "score2": {"B": entry.result.score2.B, "R": entry.result.score2.R},
            },
        }

    def list(self) -> list[HistoryEntry]:
        """Завершённые партии, новые первыми (часть 5.3)."""
        out: list[HistoryEntry] = []
        for game in reversed(self._games):
            raw = game["entry"]
            out.append(HistoryEntry(
                game_id=raw["gameId"],
                players=_players_from(raw["players"]),
                started_at_ms=raw["startedAtMs"],
                ended_at_ms=raw["endedAtMs"],
                result=_result_from(raw["result"]),  # type: ignore[arg-type]
                # Файлы, записанные до появления поля, считаем сетевыми:
                # другие режимы в историю и не попадали.
                mode=raw.get("mode", "network"),
            ))
        return out

    def ranking(self) -> list[RankingRow]:
        """Таблица лучших (часть 5.4).

        Победа 3, ничья 1, поражение 0.
        Сортировка: очки -> победы -> id по возрастанию.
        Имя берётся из самой поздней партии игрока.
        """
        stats: dict[str, dict[str, Any]] = {}
        for game in self._games:  # от старых к новым, имя перезапишется свежим
            raw = game["entry"]
            result = raw["result"]
            winner = result["winner"]
            for color in ("B", "R"):
                player = raw["players"][color]
                row = stats.setdefault(player["id"], {
                    "player": player, "wins": 0, "draws": 0, "losses": 0,
                })
                row["player"] = player  # имя из более поздней партии
                if winner == "draw":
                    row["draws"] += 1
                elif winner == color:
                    row["wins"] += 1
                else:
                    row["losses"] += 1

        rows = [
            RankingRow(
                player=Player(id=v["player"]["id"], name=v["player"]["name"]),
                wins=v["wins"], draws=v["draws"], losses=v["losses"],
                points=v["wins"] * 3 + v["draws"],
            )
            for v in stats.values()
        ]
        rows.sort(key=lambda r: (-r.points, -r.wins, r.player.id))
        return rows

    def replay(self, game_id: str) -> list[GameState] | None:
        """Кадры партии для визуализации (часть 5.5). None — не найдено."""
        for game in self._games:
            if game["entry"]["gameId"] == game_id:
                frames = game.get("frames") or []
                return [state_from(f) for f in frames]
        return None
