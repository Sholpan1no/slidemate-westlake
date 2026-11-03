"""Domain errors without HTTP status codes. The app maps them to ClassroomError."""


class CoreError(Exception):
    """Base class; `message` is safe to show to a student or instructor."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class InputError(CoreError):
    """A student, instructor or experiment input is invalid (too short, wrong page, bad JSON)."""


class PolicyError(CoreError):
    """A practice gate refused the action (hint before an attempt, explanation before unlock)."""


class UnusableSourceError(CoreError):
    """The slide carries nothing assessable (Curator returned usable=false)."""


class ModelOutputError(CoreError):
    """The model returned JSON that fails the contract or is ungrounded; the caller may retry."""


class PromptIntegrityError(CoreError):
    """A versioned prompt file does not match the committed SHA-256 manifest."""
