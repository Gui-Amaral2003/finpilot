from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class _DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file_encoding="utf-8", hide_input_in_errors=True)
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_password: SecretStr = Field(min_length=1)


class AdminSettings(_DatabaseSettings):
    model_config = SettingsConfigDict(env_prefix="FINPILOT_", env_file=".env")


class AppSettings(_DatabaseSettings):
    model_config = SettingsConfigDict(env_prefix="FINPILOT_APP_", env_file=".env.app")


class MigratorSettings(_DatabaseSettings):
    model_config = SettingsConfigDict(env_prefix="FINPILOT_MIGRATOR_", env_file=".env.migrator")


# Compatibilidade com o diagnóstico da M1.4.
Settings = AdminSettings
