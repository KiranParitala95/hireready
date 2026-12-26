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
    # Was qwen/qwen3.8-27b. Its output-tokens-per-minute cap is 1000, and a run
    # with a rewrite makes two Reviewer calls, so every such run failed with 429.
    groq_model_reviewer: str = "openai/gpt-oss-120b"

    # The retrieval answerer. Its key falls back to the shared one, then to the
    # analyzer's, so the project runs without a fifth account.
    groq_api_key_rag: str = ""
    groq_model_rag: str = "openai/gpt-oss-20b"

    chroma_dir: str = "chroma_db"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    chunk_size: int = 800
    chunk_overlap: int = 120
    retrieval_top_k: int = 6
    max_upload_mb: int = 5

    # Limits chosen from one measured run, where the full workflow took 10.4
    # seconds and no single call passed 3. They catch a stuck call, not a slow
    # one. Phase 8 will set them from the p95 reported by /api/v1/metrics.
    groq_timeout_seconds: int = 30
    workflow_timeout_seconds: int = 120

    review_score_threshold: int = 7
    resume_rate_limit_per_minute: int = 3

    # Behind a proxy the direct address is the proxy's, so every caller would
    # share one rate limit. Off by default: when nothing strips the header, a
    # caller could set it themselves and bypass the limit.
    trust_proxy_header: bool = False

    api_keys: str = ""
    # Metrics are operational data: latency, guardrail hits, token spend. They
    # need their own key, separate from the keys that generate resumes.
    admin_api_keys: str = ""
    log_level: str = "INFO"
    environment: str = "development"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def api_key_list(self) -> list[str]:
        return [k.strip() for k in self.api_keys.split(",") if k.strip()]

    @property
    def admin_key_list(self) -> list[str]:
        return [k.strip() for k in self.admin_api_keys.split(",") if k.strip()]

    def groq_key_for(self, agent: str) -> str:
        """The agent's own key, else the shared one, else the analyzer's."""
        own = getattr(self, f"groq_api_key_{agent}", "")
        return own or self.groq_api_key or self.groq_api_key_analyzer

    def groq_model_for(self, agent: str) -> str:
        return getattr(self, f"groq_model_{agent}", "") or self.groq_model


settings = Settings()
