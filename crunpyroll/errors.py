class CrunpyrollException(Exception):
    pass

class ClientNotAuthorized(CrunpyrollException):
    pass

class RefreshTokenExpired(CrunpyrollException):
    """The refresh token was rejected; a new login is required."""

class DeviceAuthError(CrunpyrollException):
    """The device code login failed."""

class DeviceCodeExpired(DeviceAuthError):
    """The device code expired before it was activated."""

class DeviceAuthDenied(DeviceAuthError):
    """The user denied the device activation."""
