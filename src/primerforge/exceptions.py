"""PrimerForge domain exceptions."""


class PrimerForgeError(Exception):
    """Base exception for all PrimerForge errors."""


class GeneNotFoundError(PrimerForgeError):
    """Raised when a gene cannot be resolved."""

    def __init__(self, query: str, organism: str = ""):
        msg = f"Gene not found: '{query}'"
        if organism:
            msg += f" in {organism}"
        super().__init__(msg)
        self.query = query
        self.organism = organism


class SequenceError(PrimerForgeError):
    """Raised for sequence-related issues (too short, invalid chars, etc.)."""


class DesignError(PrimerForgeError):
    """Raised when Primer3 fails to design primers."""


class BlastError(PrimerForgeError):
    """Raised when BLAST+ encounters an error."""


class NCBIError(PrimerForgeError):
    """Raised for NCBI API errors (rate limit, server error, etc.)."""


class ValidationError(PrimerForgeError):
    """Raised for validation failures."""
