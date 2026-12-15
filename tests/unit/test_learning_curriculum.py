from random import Random
from unittest.mock import Mock

from aeroforge.learning.curriculum import TRAIN_FAMILIES, pick_family


def test_warm_up_all_train_families_before_exploring():
    histories = {}
    rng = Random(15)
    for _ in range(5 * len(TRAIN_FAMILIES)):
        family = pick_family(histories, rng)
        assert len(histories.setdefault(family, [])) < 5
        histories[family].append(True)
    assert set(histories) == set(TRAIN_FAMILIES)
    assert "unsafe" in histories


def test_exploit_uses_only_latest_twenty_and_handles_short_histories():
    stats = {family: [True] * 5 for family in TRAIN_FAMILIES}
    stats["line"] = [False] * 200 + [True] * 20
    stats["square"] = [True] * 100 + [False] * 10
    stats["unsafe"] = [False, True, True, True, True]
    rng = Mock(spec=Random)
    rng.random.return_value = 0.2
    assert pick_family(stats, rng) == "square"
    rng.choice.assert_not_called()


def test_exploration_is_uniform_across_supported_families():
    stats = {family: [False] * 5 for family in TRAIN_FAMILIES}
    rng = Mock(spec=Random)
    rng.random.return_value = 0.199
    rng.choice.return_value = "pentagon"
    assert pick_family(stats, rng) == "pentagon"
    rng.choice.assert_called_once_with(TRAIN_FAMILIES)
