# -*- coding: utf-8 -*-
class TraceabilityError(Exception):
    """Base error for generated requirement functions."""


class AuthorizationError(TraceabilityError):
    pass


class NotFoundError(TraceabilityError):
    pass


class DuplicateIdError(TraceabilityError):
    pass


class ReferencedEntityError(TraceabilityError):
    pass


class InvalidEnumValueError(TraceabilityError):
    pass


class InvalidTimestampError(TraceabilityError):
    pass


class InvalidValueError(TraceabilityError):
    pass


class LinkRuleViolationError(TraceabilityError):
    pass


class InvalidTransitionError(TraceabilityError):
    pass


class ImmutableFieldError(TraceabilityError):
    pass
