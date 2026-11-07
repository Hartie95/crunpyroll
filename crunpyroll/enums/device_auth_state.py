from enum import Enum

class DeviceAuthState(Enum):
    """Device code login state enumeration."""

    CODE_READY = "code_ready"
    "The code was issued. Show it to the user now."

    PENDING = "pending"
    "Still waiting for the user to activate the code. Called on every poll."

    SUCCESS = "success"
    "The code was activated and the session is authorized."

    EXPIRED = "expired"
    "The code expired before it was activated."

    DENIED = "denied"
    "The user denied the activation."

    ERROR = "error"
    "An unrecoverable error happened."
