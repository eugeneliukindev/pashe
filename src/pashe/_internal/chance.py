"""The randomness of pashe: spreads and jitter, never a secret."""

import random
from typing import Final

# its own, so pashe neither moves the random module of the application nor follows its seed
RANDOM: Final = random.Random()  # noqa: S311 - spreads, not secrets
