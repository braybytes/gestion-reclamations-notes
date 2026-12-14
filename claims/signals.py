"""Claim events. Sent inside the transition's transaction: receivers write in it too."""

from django.dispatch import Signal

# kwargs: claim, actor
claim_submitted = Signal()
# kwargs: claim, from_status, to_status, actor
claim_status_changed = Signal()
