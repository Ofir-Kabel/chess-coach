from chess_coach.lifecycle import GRACE_SECONDS, NEVER_OPENED_SECONDS, STALE_SECONDS, Lifecycle


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def make(busy: bool = False) -> tuple[Lifecycle, Clock]:
    clock = Clock()
    return Lifecycle(busy=lambda: busy, clock=clock), clock


def test_stays_up_while_heartbeats_arrive() -> None:
    lc, clock = make()
    lc.beat()
    clock.now += STALE_SECONDS - 1
    assert not lc.should_exit()


def test_exits_after_the_page_says_closing_and_stays_quiet() -> None:
    lc, clock = make()
    lc.beat()
    lc.closing()
    clock.now += GRACE_SECONDS - 1
    assert not lc.should_exit()
    clock.now += 2
    assert lc.should_exit()


def test_a_reload_cancels_closing() -> None:
    lc, clock = make()
    lc.beat()
    lc.closing()
    clock.now += GRACE_SECONDS - 5
    lc.beat()  # the reloaded page
    clock.now += GRACE_SECONDS * 2 - 5
    assert not lc.should_exit()


def test_exits_when_heartbeats_stop_without_a_closing_signal() -> None:
    lc, clock = make()
    lc.beat()
    clock.now += STALE_SECONDS
    assert lc.should_exit()


def test_exits_if_no_browser_ever_connected() -> None:
    lc, clock = make()
    clock.now += NEVER_OPENED_SECONDS - 1
    assert not lc.should_exit()
    clock.now += 1
    assert lc.should_exit()


def test_never_exits_while_an_analysis_is_running() -> None:
    lc, clock = make(busy=True)
    lc.beat()
    lc.closing()
    clock.now += STALE_SECONDS * 10
    assert not lc.should_exit()
