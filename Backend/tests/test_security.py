import time

from app.api.security import LoginLimiter, Tickets
from app.store.db import check_password, hash_password


def test_five_failures_block_then_success_clears():
    lim = LoginLimiter(max_fails=5, window=60)
    for _ in range(4):
        lim.failed("email:a@b.co", "ip:1.2.3.4")
    assert lim.blocked("email:a@b.co", "ip:1.2.3.4") == 0
    lim.failed("email:a@b.co", "ip:1.2.3.4")
    assert lim.blocked("email:a@b.co") > 0
    assert lim.blocked("email:other@b.co", "ip:9.9.9.9") == 0   # others unaffected
    lim.succeeded("email:a@b.co")
    assert lim.blocked("email:a@b.co") == 0


def test_failures_expire():
    lim = LoginLimiter(max_fails=1, window=0.05)
    lim.failed("k")
    assert lim.blocked("k") > 0
    time.sleep(0.06)
    assert lim.blocked("k") == 0


def test_ticket_works_once_and_expires():
    t = Tickets(ttl=0.05)
    a = t.issue("acct_1")
    assert t.redeem(a) == "acct_1"
    assert t.redeem(a) is None          # second use refused
    b = t.issue("acct_1")
    time.sleep(0.06)
    assert t.redeem(b) is None          # too late
    assert t.redeem("made-up") is None


def test_password_hashes_check_and_differ():
    h = hash_password("correct horse")
    assert check_password("correct horse", h) and not check_password("wrong", h)
    assert h != hash_password("correct horse")   # random salt
