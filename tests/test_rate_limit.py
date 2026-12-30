"""A burst of POSTs from one address is refused with a 429, not a 500."""

import pytest

from app import main, ratelimit

from tests.test_cases import post_case


@pytest.fixture
def three_posts_a_minute():
    """A small limit for one test, put back afterwards."""
    original = main.POST_LIMIT
    main.POST_LIMIT = ratelimit.RateLimit(limit=3)
    yield main.POST_LIMIT
    main.POST_LIMIT = original


def test_a_burst_of_posts_is_refused(client, three_posts_a_minute):
    for _ in range(3):
        assert post_case(client).status_code == 303
    refused = post_case(client)
    assert refused.status_code == 429
    assert "Too many" in refused.text


def test_reading_the_board_is_never_limited(client, three_posts_a_minute):
    for _ in range(12):
        assert client.get("/").status_code == 200


def test_the_window_moves_and_addresses_are_counted_separately():
    limiter = ratelimit.RateLimit(limit=2, window_seconds=60)
    assert limiter.allow("1.2.3.4", now=0.0)
    assert limiter.allow("1.2.3.4", now=1.0)
    assert not limiter.allow("1.2.3.4", now=2.0)
    # A different address is not spending this one's allowance.
    assert limiter.allow("5.6.7.8", now=2.0)
    # And once the window has passed, the first address is allowed again.
    assert limiter.allow("1.2.3.4", now=62.0)


def test_a_limit_of_zero_turns_it_off():
    limiter = ratelimit.RateLimit(limit=0)
    assert all(limiter.allow("1.2.3.4", now=float(n)) for n in range(100))
