"""Local strategy registry; one validated, atomically written JSON per UUID."""
from pathlib import Path
from uuid import uuid4, UUID
import os
from tempfile import NamedTemporaryFile
from strategy_builder import strategy_to_json, strategy_from_json

ROOT = Path(__file__).resolve().parents[1] / "data" / "strategies" / "library"


def _path(key):
    return ROOT / (str(UUID(key)) + ".json")


def save(config, key=None):
    key = str(uuid4()) if key is None else str(UUID(key))
    raw = strategy_to_json(config)
    ROOT.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=ROOT,
                                delete=False) as f:
            tmp = Path(f.name)
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, _path(key))
    finally:
        if tmp and tmp.exists():
            tmp.unlink()
    return key


def load(key):
    return strategy_from_json(_path(key).read_text(encoding="utf-8"))


def list_strategies():
    records = {}
    errors = []
    for path in sorted(ROOT.glob("*.json")):
        try:
            records[path.stem] = load(path.stem)
        except (ValueError, OSError) as exc:
            errors.append(f"{path.name}: {exc}")
    return records, errors


def delete(key):
    _path(key).unlink()
