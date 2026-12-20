from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"

    # One key per agent, so each agent has its own Groq quota.
    # Any key left empty falls back to groq_api_key.
    groq_api_key_analyzer: str = ""
    groq_api_key_ats: str = ""
    groq_api_key_writer: str = ""
    groq_api_key_reviewer: str = ""

    groq_model_analyzer: str = "openai/gpt-oss-20b"
    groq_model_ats: str = "openai/gpt-oss-20b"
    groq_model_writer: str = "openai/gpt-oss-120b"
    groq_model_reviewer: str = "qwen/qwen3.8-27b"

    review_score_threshold: int = 7
    resume_rate_limit_per_minute: int = 3

    # Behind a proxy the direct address is the proxy's, so every caller would
    # share one rate limit. Off by default: when nothing strips the header, a
    # caller could set it themselves and bypass the limit.
    trust_proxy_header: bool = False

    api_keys: str = ""
    log_level: str = "INFO"
    environment: str = "development"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def api_key_list(self) -> list[str]:
        return [k.strip() for k in self.api_keys.split(",") if k.strip()]

    def groq_key_for(self, agent: str) -> str:
        """Returns the agent's own Groq key, or the shared one when it is unset."""
        return getattr(self, f"groq_api_key_{agent}", "") or self.groq_api_key

    def groq_model_for(self, agent: str) -> str:
        return getattr(self, f"groq_model_{agent}", "") or self.groq_model


settings = Settings()
