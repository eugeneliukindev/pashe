from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, Self, final

from pashe._internal.cache.answer import Answer, StaleResult, StaleWindow
from pashe._internal.cache.entry import Place
from pashe._internal.cache.loads import WhenFull
from pashe._internal.checks import duration_seconds, parse_seconds, parse_ttl, validate_type
from pashe.errors import InvalidOptionsError, NotFoundError, OverloadedError
from pashe.hooks import CacheStatus
from pashe.options import Load, Negative, Stale, Stampede, Store, XFetch

if TYPE_CHECKING:
    from collections.abc import Callable

    from pashe._internal.cache.entry import Entry
    from pashe.options import TTL, Duration

_TTL_MEANING: Final = "how long a result is fresh"


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class Policy:
    # How one cached function behaves, from its options checked once, here: its function cache asks
    # it and trusts it. Only decisions: it encodes nothing and tells no hook.
    ttl: Callable[[Any], Duration]
    stale: Stale
    stampede: Stampede
    load: Load
    store: Store
    negative: Negative

    @classmethod
    def of(
        cls,
        *,
        ttl: TTL,
        stale: Stale,
        stampede: Stampede,
        load: Load,
        store: Store,
        negative: Negative,
    ) -> Self:
        """The options a user gave a cached function, with the names of its arguments."""
        ttl = parse_ttl("ttl", ttl, _TTL_MEANING)
        validate_type("stale", stale, Stale)
        validate_type("stampede", stampede, Stampede)
        validate_type("load", load, Load)
        validate_type("store", store, Store)
        validate_type("negative", negative, Negative)

        policy = cls(
            ttl=ttl if callable(ttl) else lambda _result: ttl,
            stale=stale,
            stampede=stampede,
            load=load,
            store=store,
            negative=negative,
        )
        if not callable(ttl):
            policy._validate_ttl(ttl)
        return policy

    @classmethod
    def of_batch(
        cls,
        *,
        ttl: TTL,
        stale: Stale,
        stampede: Stampede,
        load: Load,
        store: Store,
    ) -> Self:
        """The options of a batch function.

        It stores no "not found", shares no loads and refreshes nothing in the background.
        """
        policy = cls.of(
            ttl=ttl,
            stale=stale,
            stampede=stampede,
            load=load,
            store=store,
            negative=Negative(),
        )
        refused = [
            name
            for name, given in (
                ("Stampede.lock_for", policy.stampede.lock_for),
                ("Stampede.refresh_early", policy.stampede.refresh_early),
                ("Stale.while_revalidate", policy.stale.while_revalidate),
                ("Stale.if_slow", policy.stale.if_slow),
            )
            if given
        ]
        if refused:
            names = ", ".join(refused)
            msg = f"a batch shares no loads, waits for its load and refreshes nothing in the background: it takes no {names}"
            raise InvalidOptionsError(msg)
        return policy

    @property
    def stale_seconds(self) -> float:
        """How long past fresh a result may still answer: the longest window of Stale."""
        windows = (self.stale.if_error, self.stale.if_slow)
        longest = max((window.stale_for for window in windows if window is not None), default=0)
        return max(self.stale.while_revalidate, longest)

    def parse_call_ttl(self, ttl: Duration | None) -> float | None:
        """The seconds given with a call in place of the ttl of the policy, and checked as it was; None for none."""
        if ttl is None:
            return None
        seconds = parse_seconds("ttl", ttl, _TTL_MEANING)
        self._validate_ttl(seconds)
        return seconds

    def jittered(self, seconds: float) -> float:
        jitter = self.stampede.jitter
        if jitter == 0 or seconds <= 0:
            return seconds
        return seconds * (1 + random.uniform(-jitter, jitter))  # noqa: S311 - jitter, not a secret

    def is_not_found(self, error: Exception) -> bool:
        return isinstance(error, self.negative.on)

    def should_store_loaded(self, result: object, load_seconds: float) -> bool:
        """A loaded result: only if its load took Store.slower_than at least."""
        return load_seconds >= self.store.slower_than and self.should_store(result)

    def should_store(self, result: object) -> bool:
        """A result set by hand: how long a load takes does not count."""
        return self.store.when is None or self.store.when(result)

    def fresh_seconds(self, result: object, *, ttl: float | None = None) -> float | None:
        """None when no window would ever answer with the result; a negative ttl of the user raises.

        ``ttl``: seconds given with the call, in place of the ttl of the policy.
        """
        fresh = duration_seconds(self.ttl(result)) if ttl is None else ttl
        if fresh < 0:
            msg = f"ttl returned {fresh}; leave a result out with Store(when=...)"
            raise InvalidOptionsError(msg)
        if fresh + self.stale_seconds <= 0:
            return None
        return self.jittered(fresh)

    def not_found_fresh_seconds(self) -> float | None:
        """None when Negative stores no "not found"."""
        return self.jittered(self.negative.ttl) if self.negative.on else None

    def lifetime_seconds(self, fresh_seconds: float) -> float:
        """How long the backend keeps a result: fresh, then its stale windows."""
        return fresh_seconds + self.stale_seconds

    def fits(self, payload: bytes) -> bool:
        return self.store.max_bytes is None or len(payload) <= self.store.max_bytes

    def answer_for[R](
        self,
        result: R,
        entry: Entry,
        now: float,
        *,
        place: Place,
    ) -> Answer[R] | None:
        """``result``: what entry stores; None when it is past every window that answers on its own."""
        if now < entry.stale_at:
            status = CacheStatus.FALLBACK if place is Place.FALLBACK else CacheStatus.HIT
        elif now < entry.stale_at + self.stale.while_revalidate:
            status = CacheStatus.STALE_WHILE_REVALIDATE
        else:
            return None
        return Answer(
            result=result,
            status=status,
            answered_at=now,
            stale_at=entry.stale_at,
            stored_load_seconds=entry.load_seconds,
        )

    def should_refresh(self, answer: Answer[Any]) -> bool:
        """Whether the answer is refreshed in the background.

        Stale while revalidate, or fresh and due by Stampede.refresh_early: in its last
        seconds, or by XFetch, ``now - load_seconds * beta * ln(random()) >= stale_at``.
        """
        if answer.status is CacheStatus.STALE_WHILE_REVALIDATE:
            return True
        ahead = self.stampede.refresh_early
        if isinstance(ahead, XFetch):
            ahead = -answer.stored_load_seconds * ahead.beta * math.log(1 - random.random())  # noqa: S311 - a spread, not a secret
        due = answer.stale_at is not None and answer.stale_at - answer.answered_at < ahead
        return answer.status is CacheStatus.HIT and due

    def stale_result[R](
        self,
        result: R,
        entry: Entry,
        now: float,
    ) -> StaleResult[R]:
        """``result``: what entry stores; the windows of Stale count from now, not from the end of a load after it."""
        since = now - entry.stale_at
        windows = StaleWindow(0)
        if_error, if_slow = self.stale.if_error, self.stale.if_slow
        if if_error is not None and since < if_error.stale_for:
            windows |= StaleWindow.IF_ERROR
        if if_slow is not None and since < if_slow.stale_for:
            windows |= StaleWindow.IF_SLOW
        return StaleResult(
            result=result,
            stale_at=entry.stale_at,
            load_seconds=entry.load_seconds,
            windows=windows,
        )

    def stale_answer[R](
        self,
        stale: StaleResult[R],
        error: Exception,
        now: float,
        *,
        load_seconds: float,
        when_full: WhenFull,
    ) -> Answer[R] | None:
        """The stale result that answers instead of error, if a window of Stale lets it.

        ``when_full``: what the load that failed did at a full limit: this result answers what it refused.
        """
        if isinstance(error, OverloadedError) and when_full is WhenFull.REFUSE:
            status = CacheStatus.STALE_IF_SLOW if StaleWindow.IF_SLOW in stale.windows else CacheStatus.STALE_IF_ERROR
            return stale.answer(status, answered_at=now, load_seconds=load_seconds)
        if_error = self.stale.if_error
        answers = if_error is not None and isinstance(error, if_error.on) and not self.is_not_found(error)
        if StaleWindow.IF_ERROR in stale.windows and answers and not isinstance(error, NotFoundError):
            return stale.answer(CacheStatus.STALE_IF_ERROR, answered_at=now, load_seconds=load_seconds)
        return None

    def _validate_ttl(self, ttl: float) -> None:
        if ttl == 0 and self.stale_seconds == 0:
            msg = "ttl is 0 and no Stale window is set, so no result would ever be stored: set either"
            raise InvalidOptionsError(msg)

        # as jitter may spread it
        shortest = ttl * (1 - self.stampede.jitter)
        window = self.stampede.refresh_early
        if not isinstance(window, XFetch) and 0 < shortest <= window:
            msg = (
                f"Stampede.refresh_early is {window:g} and ttl is {ttl:g}: "
                "it refreshes in the last seconds of the TTL, so it must be shorter, jitter counted"
            )
            raise InvalidOptionsError(msg)
