"""Tests of the advisory-lock key derivation. No database is needed."""

import pytest

from hawki_backend.persistence.locks import lock_key

# Every name the backend locks: each owner prefixes its names, and one name
# must keep producing one key for as long as any process holds that lock.
LOCK_NAMES = (
    "url-request:6f1a",
    "url-task:6f1a",
    "url-source:6f1a",
    "url-event:6f1a",
    "managed-receipt:6f1a",
    "managed-key:6f1a",
    "managed-document:6f1a",
    "managed-cleanup:6f1a",
    "managed-event:6f1a",
    "tenant-a|source-1",
)

# The key that a text source fence used before the derivation was shared,
# recorded from SHA-256 of the raw name. Claim and deletion of one text source
# serialize on it: an older process still holding that fence must stay
# excluded by a newer one, so the value may not drift.
TEXT_SOURCE_FENCE_KEY = 9160087652851493322


@pytest.mark.parametrize("name", LOCK_NAMES)
def test_the_key_is_a_stable_signed_bigint(name: str) -> None:
    key = lock_key(name)

    assert key == lock_key(name)
    # PostgreSQL accepts advisory keys only as a signed 64-bit bigint.
    assert -(2**63) <= key < 2**63


def test_distinct_lock_names_keep_distinct_keys() -> None:
    keys = {lock_key(name) for name in LOCK_NAMES}

    assert len(keys) == len(LOCK_NAMES)


def test_the_text_source_fence_keeps_its_previous_key() -> None:
    assert lock_key("tenant-a|source-1") == TEXT_SOURCE_FENCE_KEY
