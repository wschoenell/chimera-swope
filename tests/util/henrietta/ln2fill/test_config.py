from pathlib import Path

from chimera_swope.util.henrietta.ln2fill.config import load_config


def _write(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "cfg.toml"
    p.write_text(body)
    return p


def test_load_minimal(tmp_path: Path) -> None:
    cfg_path = _write(
        tmp_path,
        """
[dli]
host = "10.0.0.1"
username = "admin"
password = "secret"
outlet = 6

[galil]
host = "10.0.0.2"
analog_input = 1

[fill]
""",
    )
    cfg = load_config(cfg_path)
    assert cfg.dli.host == "10.0.0.1"
    assert cfg.dli.outlet == 6
    assert cfg.galil.port == 23
    assert cfg.galil.overflow_threshold_volts == 2.5
    assert cfg.galil.poll_interval_seconds == 2.0
    assert cfg.fill.max_duration_seconds == 900
    assert cfg.fill.dry_run is False
    assert cfg.telegram.enabled is False


def test_load_full(tmp_path: Path) -> None:
    cfg_path = _write(
        tmp_path,
        """
[dli]
host = "host"
username = "u"
password = "p"
outlet = 3

[galil]
host = "g"
port = 2001
analog_input = 4
overflow_threshold_volts = 1.2
poll_interval_seconds = 0.5

[fill]
max_duration_seconds = 120
dry_run = true

[telegram]
bot_token = "tok"
chat_id = "42"
enabled = true

[log]
path = "/tmp/ln2.json"
""",
    )
    cfg = load_config(cfg_path)
    assert cfg.galil.port == 2001
    assert cfg.galil.overflow_threshold_volts == 1.2
    assert cfg.galil.poll_interval_seconds == 0.5
    assert cfg.fill.max_duration_seconds == 120
    assert cfg.fill.dry_run is True
    assert cfg.telegram.enabled is True
    assert cfg.telegram.bot_token == "tok"
    assert str(cfg.log.path) == "/tmp/ln2.json"
