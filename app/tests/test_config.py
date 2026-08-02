from app.core.config import Settings


def test_settings_reads_environment_values(monkeypatch, tmp_path):
    database_url = f"sqlite:///{tmp_path / 'goal-api.db'}"
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_TIMEOUT_SECONDS", "15.5")
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    settings = Settings(_env_file=None)

    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == "test-key"
    assert settings.openai_model == "test-model"
    assert settings.openai_timeout_seconds == 15.5
    assert settings.database_url.get_secret_value() == database_url
    assert settings.log_level == "DEBUG"
