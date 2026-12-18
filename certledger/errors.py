class CertLedgerError(Exception):
    """Base class for all expected, user-presentable errors."""


class StagingError(CertLedgerError):
    """The staging file cannot be read or has no data."""


class MasterError(CertLedgerError):
    """The master file cannot be read or has an unexpected layout."""


class PlanError(CertLedgerError):
    """The certificate grouping is inconsistent."""


class AppendError(CertLedgerError):
    """Writing (or undoing) failed or was refused for safety reasons."""
