from app.core.config import Settings


def test_settings_reads_environment_values(monkeypatch, tmp_path):
    database_path = tmp_path / "goal-api.db"
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_TIMEOUT_SECONDS", "15.5")
    monkeypatch.setenv("SQLITE_DATABASE_PATH", str(database_path))
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    settings = Settings(_env_file=None)

    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == "test-key"
    assert settings.openai_model == "test-model"
    assert settings.openai_timeout_seconds == 15.5
    assert settings.sqlite_database_path == database_path
    assert settings.log_level == "DEBUG"
