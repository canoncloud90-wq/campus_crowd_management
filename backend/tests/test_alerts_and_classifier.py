from types import SimpleNamespace

import numpy as np

from app.cv.classifier import LabelVoter, NoClassifier, UniformColorClassifier, build_classifier
from app.services.alert_service import ThresholdAlertEngine

CFG = SimpleNamespace(crowd_threshold=10, occupancy_threshold=50, warning_ratio=0.8)


def test_crowd_alert_fires_once_with_hysteresis():
    e = ThresholdAlertEngine()
    assert e.evaluate(5, 0, CFG) == []
    first = e.evaluate(11, 0, CFG)
    assert [a.type for a in first] == ["crowd_threshold"]
    assert e.evaluate(12, 0, CFG) == []        # still above → no spam
    assert e.evaluate(9, 0, CFG) == []         # 9 >= 8 (80 %) → still latched
    assert e.evaluate(7, 0, CFG) == []         # below 8 → reset
    assert [a.type for a in e.evaluate(11, 0, CFG)] == ["crowd_threshold"]


def test_occupancy_alert_and_severity():
    e = ThresholdAlertEngine()
    a = e.evaluate(0, 80, CFG)
    assert a[0].type == "occupancy_threshold" and a[0].severity == "critical"  # 80 >= 1.5*50
    e2 = ThresholdAlertEngine()
    assert e2.evaluate(0, 51, CFG)[0].severity == "warning"


def test_threshold_equal_is_not_exceeded():
    assert ThresholdAlertEngine().evaluate(10, 50, CFG) == []


def test_default_classifier_is_unclassified():
    c = build_classifier(SimpleNamespace(classifier="none"))
    assert isinstance(c, NoClassifier)
    assert c.classify(np.zeros((10, 10, 3), np.uint8), (0, 0, 5, 5))[0] == "unclassified"


def test_uniform_heuristic():
    c = UniformColorClassifier(hue_low=100, hue_high=130, min_ratio=0.3)
    blue = np.zeros((200, 100, 3), np.uint8); blue[:] = (200, 60, 20)     # BGR blue
    red = np.zeros((200, 100, 3), np.uint8); red[:] = (20, 20, 200)
    assert c.classify(blue, (0, 0, 100, 200))[0] == "uniform_match"
    assert c.classify(red, (0, 0, 100, 200))[0] == "no_match"
    assert c.classify(blue, (0, 0, 3, 3))[0] == "unclassified"  # crop too small


def test_label_voter_majority():
    v = LabelVoter(window=5)
    for lab in ["no_match", "uniform_match", "uniform_match", "no_match", "uniform_match"]:
        out = v.add(1, lab)
    assert out == "uniform_match"
