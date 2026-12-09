"""Typed settings loaded from environment variables."""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration; secrets must be provided by the environment."""

    # Load values from .env and ignore environment variables that are not settings.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Application environment and database configuration.
    app_env: str = "local"
    database_url: str = ""
    database_url_direct: str = ""

    # Authentication and encryption settings.
    jwt_secret: str = ""
    access_ttl_min: int = 15                # Access token time-to-live in minutes.
    refresh_ttl_days: int = 14              # Refresh token time-to-live in days.
    field_encryption_key: str = ""          # Field-level encryption key for sensitive data in the database.

    # Ollama language-model connection and response settings.
    ollama_host: str = "http://127.0.0.1:8001"
    ollama_api_key: str = ""
    llm_model: str = "gemma4:latest"
    llm_timeout_s: float = 180

    # Browser access and request-limiting configuration.
    cors_origins: str = "http://localhost:5173"
    rate_limit_per_min: int = 30

    # Help-search is a feature that allows users to search for help and support resources. it uses an external service to fetch results, which are cached for performance.
    
    # Data retention and help-search settings. it features a cache for help-search results to improve performance and reduce load on external services.
    log_retention_days: int = 90                # Log retention period in days this is used to delete old logs from the database.
    help_search_ttl_days: int = 30              # Help-search cache time-to-live in days.
    help_search_max_results: int = 5            # Maximum number of help-search results to return.
    help_search_prefer_domains: str = "gov,gov.in,nhs.uk,who.int,findahelpline.com"

    # Embedding model and search-index configuration.
    embed_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    index_version: str = "current"              # Version of the search index.
    index_dir: str = "models_store/index"       # Directory where the search index is stored.
    allow_peer_reviewed_non_clinical: bool = False      # Allow non-clinical peer-reviewed papers in search results due to their potential relevance in certain contexts and absence of clinical papers on the same topic. this is a temporary measure until more clinical papers are available.

    # Retrieval resource limits and result pagination.
    ram_budget_mb: int = 256
    page_size: int = 256
    top_k: int = 8                              # Number of top results to return. 

    # Similarity thresholds used to classify and rank matches.
    min_similarity: float = 0.12                # this is the lowest threshold for considering a match relevant.
    level_high_threshold: float = 0.58          # this is the threshold above which matches are considered highly relevant.
    level_critical_threshold: float = 0.76      # this is the threshold above which matches are considered critical and require immediate attention.
    level_confidence_threshold: float = 0.55    # this is used to determine if a match is confidently classified as high or critical, or if it should be treated as uncertain and require further review.

    # Smoothing and hysteresis settings for gradual state changes.
    level_decay: float = 0.8                    # this is the decay factor applied to the confidence level over time, allowing for gradual changes in classification.
    hysteresis_turns: int = 3                   # this is the number of consecutive turns a match must remain above or below a threshold before its classification changes, preventing rapid oscillations in state.
    prefetch_neighbours: int = 2                # this is the number of neighbouring matches to prefetch and consider when evaluating a match's classification, providing context for more accurate decisions.
    mood_smoothing: float = 0.55                # this is the smoothing factor applied to the mood score, allowing for gradual changes in mood classification over time.

    @property
    def preferred_help_domains(self) -> list[str]:
        """
            Convert the comma-separated domain list into normalized domain names. 
            for example, "Gov" becomes "gov".
        """
        return [x.strip().lower() for x in self.help_search_prefer_domains.split(",") if x.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        """
            Convert the comma-separated CORS origins into a cleaned list. 
            for example, "http://localhost:5173, http://example.com" becomes ["http://localhost:5173", "http://example.com"].
        """
        return [v.strip() for v in self.cors_origins.split(",") if v.strip()]

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
        Return one cached Settings instance for reuse across the application.
        so that we don't have to re-read the environment variables every time we need a setting.
    """
    return Settings()
