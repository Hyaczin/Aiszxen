"""Intent-level error types for the offensive subsystem.

An :class:`IntentError` signals that an already-approved intent cannot be turned into a
safe command: it is unsupported by any adapter, malformed, or would step outside the
bounded behaviour the adapter implements. It is distinct from
:class:`aiszx.offensive.validator.IntentRejected`, which rejects a *candidate* before it
is ever stored.
"""

from __future__ import annotations

from aiszx.core.errors import AiszxError


class IntentError(AiszxError):
    """An intent cannot be executed by an adapter (unsupported, malformed, or unsafe)."""
