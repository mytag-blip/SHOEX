import os

# The suites call the REST API hundreds of times from one key/IP; rate limiting has its own test.
os.environ.setdefault("API_RATE_LIMIT_PER_MINUTE", "1000000")
"""Automated test suite for SHOEX."""
