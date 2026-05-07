"""Application configuration via environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """PrimerForge configuration loaded from environment variables."""

    model_config = {"env_prefix": "PRIMERFORGE_"}

    # NCBI
    ncbi_api_key: str = ""
    ncbi_email: str = "primerforge@yambacode.se"
    ncbi_rate_limit: float = 3.0  # requests/sec (10 with API key)

    # BLAST+
    blast_db_path: str = "./data/blast_dbs"
    blast_bin_path: str = ""  # empty = use system PATH
    blast_num_threads: int = 4
    blast_evalue: float = 1000.0  # permissive for short primers
    blast_word_size: int = 7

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

    @property
    def effective_rate_limit(self) -> float:
        return 10.0 if self.ncbi_api_key else self.ncbi_rate_limit


settings = Settings()
