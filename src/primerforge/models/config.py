"""Application configuration via environment variables."""

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """PrimerForge configuration loaded from environment variables."""

    model_config = {
        "env_prefix": "PRIMERFORGE_",
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

    # NCBI
    # These two accept the conventional unprefixed names (NCBI_EMAIL / NCBI_API_KEY),
    # as used in the docs and cloudrun.yaml, as well as the PRIMERFORGE_-prefixed form.
    # NCBI uses the email only to warn you before IP-blocking excessive usage, so it must
    # be a real, monitored mailbox — override the default in every real deployment.
    ncbi_api_key: str = Field(
        "",
        validation_alias=AliasChoices("PRIMERFORGE_NCBI_API_KEY", "NCBI_API_KEY"),
    )
    ncbi_email: str = Field(
        "primerforge@yambacode.com",
        validation_alias=AliasChoices("PRIMERFORGE_NCBI_EMAIL", "NCBI_EMAIL"),
    )
    ncbi_rate_limit: float = 3.0  # requests/sec (10 with API key)
    # Transient-failure resilience for E-utilities (429/5xx/timeouts).
    ncbi_max_retries: int = 4  # attempts beyond the first before giving up
    ncbi_backoff_base: float = 0.5  # seconds; exponential base for backoff+jitter
    ncbi_rate_headroom: float = 0.9  # stay this fraction below NCBI's hard cap

    # Gene-resolution cache (RefSeq/gene records are effectively static).
    gene_cache_ttl: float = 86400.0  # seconds (24h); <= 0 disables caching
    gene_cache_max_size: int = 512

    # BLAST+
    # blast_db_path / blast_bin_path accept the unprefixed names used by
    # cloudrun.yaml and the README, plus the PRIMERFORGE_-prefixed form.
    blast_db_path: str = Field(
        "./data/blast_dbs",
        validation_alias=AliasChoices("PRIMERFORGE_BLAST_DB_PATH", "BLAST_DB_PATH"),
    )
    blast_bin_path: str = Field(
        "",  # empty = use system PATH
        validation_alias=AliasChoices("PRIMERFORGE_BLAST_BIN_PATH", "BLAST_BIN_PATH"),
    )
    blast_num_threads: int = 2  # match Cloud Run CPU allocation
    # Genome-scale tuning: word_size 7 + evalue 1000 is intractable against 3.2 Gbp
    # (millions of seed hits). word_size 11 still catches 3'-anchored off-target
    # binding while making a single query complete in seconds on the baked-in DB.
    blast_evalue: float = 30.0
    blast_word_size: int = 11

    # Primer design defaults
    default_organism: str = "Homo sapiens"
    default_product_size_min: int = 100
    default_product_size_max: int = 300
    default_tm_opt: float = 60.0
    default_tm_min: float = 57.0
    default_tm_max: float = 63.0
    default_gc_min: float = 40.0
    default_gc_max: float = 60.0
    default_primer_size_min: int = 18
    default_primer_size_max: int = 25
    default_primer_size_opt: int = 20
    default_max_poly_x: int = 4
    default_max_ns: int = 0

    # SNP masking
    snp_maf_threshold: float = 0.01  # mask SNPs with MAF >= 1%

    # Server
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # CORS — comma-separated exact origins plus a regex for preview/prod UIs.
    # Defaults cover local dev; set CORS_ORIGINS to your Vercel/custom domain in prod.
    cors_origins: str = Field(
        "http://localhost:5173,http://localhost:5174",
        validation_alias=AliasChoices("PRIMERFORGE_CORS_ORIGINS", "CORS_ORIGINS"),
    )
    cors_origin_regex: str = Field(
        r"https://.*\.vercel\.app",
        validation_alias=AliasChoices("PRIMERFORGE_CORS_ORIGIN_REGEX", "CORS_ORIGIN_REGEX"),
    )

    @property
    def effective_rate_limit(self) -> float:
        return 10.0 if self.ncbi_api_key else self.ncbi_rate_limit

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse the comma-separated CORS origins into a list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
