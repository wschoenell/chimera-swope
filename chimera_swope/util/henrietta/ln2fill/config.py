import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DLIConfig:
    host: str
    username: str
    password: str
    outlet: int


@dataclass(frozen=True)
class GalilConfig:
    host: str
    port: int
    analog_input: int
    overflow_threshold_volts: float
    poll_interval_seconds: float


@dataclass(frozen=True)
class FillParams:
    max_duration_seconds: int
    dry_run: bool


@dataclass(frozen=True)
class TelegramConfig:
    bot_token: str
    chat_id: str
    enabled: bool


@dataclass(frozen=True)
class LogConfig:
    path: Path


@dataclass(frozen=True)
class FillConfig:
    dli: DLIConfig
    galil: GalilConfig
    fill: FillParams
    telegram: TelegramConfig
    log: LogConfig


def _resolve(path: str) -> Path:
    return Path(os.path.expandvars(path)).expanduser()


def load_config(path: str | os.PathLike) -> FillConfig:
    with open(path, "rb") as f:
        raw = tomllib.load(f)

    dli = raw["dli"]
    galil = raw["galil"]
    fill = raw["fill"]
    tg = raw.get("telegram", {})
    log = raw.get("log", {})

    return FillConfig(
        dli=DLIConfig(
            host=dli["host"],
            username=dli["username"],
            password=dli["password"],
            outlet=int(dli["outlet"]),
        ),
        galil=GalilConfig(
            host=galil["host"],
            port=int(galil.get("port", 23)),
            analog_input=int(galil["analog_input"]),
            overflow_threshold_volts=float(galil.get("overflow_threshold_volts", 2.5)),
            poll_interval_seconds=float(galil.get("poll_interval_seconds", 2.0)),
        ),
        fill=FillParams(
            max_duration_seconds=int(fill.get("max_duration_seconds", 900)),
            dry_run=bool(fill.get("dry_run", False)),
        ),
        telegram=TelegramConfig(
            bot_token=tg.get("bot_token", ""),
            chat_id=tg.get("chat_id", ""),
            enabled=bool(tg.get("enabled", False)),
        ),
        log=LogConfig(
            path=_resolve(log.get("path", "~/.ln2fill/history.json")),
        ),
    )


def default_config_path() -> Path:
    env = os.environ.get("LN2FILL_CONFIG")
    if env:
        return Path(env).expanduser()
    home = Path("~/.ln2fill/config.toml").expanduser()
    if home.exists():
        return home
    return Path("./ln2fill.toml").resolve()
