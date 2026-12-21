from collections import Counter
from random import Random
from unittest.mock import Mock

from aeroforge.learning.curriculum import TRAIN_FAMILIES, pick_family, pick_skill
from aeroforge.skills.registry import active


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


def test_exploitation_randomizes_only_tied_minima():
    for names, pick in [(tuple(active()), pick_skill), (TRAIN_FAMILIES, pick_family)]:
        stats = {name: [name not in names[:2]] * 5 for name in names}
        picks = {pick(stats, Random(seed)) for seed in range(100) if Random(seed).random() >= 0.2}
        assert picks == set(names[:2])


def test_zero_rate_curriculum_shares():
    stats = {name: [] for name in active()}
    recent = []
    rng = Random(42)
    for _ in range(1000):
        name = pick_skill(stats, rng, recent)
        stats[name].append(False)
        recent.append(name)
    counts = Counter(recent)
    assert all(80 <= counts[name] <= 350 for name in stats)


def test_starvation_precedes_exploitation_but_preserves_cold_start():
    names = tuple(active())
    stats = {name: [True] * 5 for name in names}
    stats[names[-1]] = [False] * 5
    recent = list(names) + list(names[2:] * 30)[-30:]
    assert {pick_skill(stats, Random(seed), recent) for seed in range(50)} == set(names[:2])
    stats[names[-1]].pop()
    assert pick_skill(stats, Random(1), recent) == names[-1]


def test_share_cap_applies_to_exploration_and_exploitation():
    names = tuple(active())
    stats = {name: [True] * 5 for name in names}
    stats[names[0]] = [False] * 5
    others = (names[1:] * 66)[:66]
    recent = names * 100 + (names[0],) * 34 + others[:65] + (names[0],)
    assert all(pick_skill(stats, Random(seed), recent) != names[0] for seed in range(100))
    assert pick_skill(stats, Random(0), (names[0],) * 33 + others + (names[0],)) == names[0]
