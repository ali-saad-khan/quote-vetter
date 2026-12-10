"""quote-vetter: vet a quote or poem before you publish it."""
from .known import all_known, match_known
from .pd import pd_status
from .vet import Verdict, vet_quote

__version__ = "0.2.0"
__all__ = ["vet_quote", "Verdict", "pd_status", "match_known", "all_known", "__version__"]
