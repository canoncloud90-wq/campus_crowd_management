from app.cv.tripwire import Tripwire, level, occupancy


def make(**kw):
    t = Tripwire(orientation="vertical", position=0.5, margin_px=10, cooldown_s=1.0, **kw)
    t.set_frame_size(640, 480)  # line at x=320
    return t


def test_left_to_right_is_entry():
    t = make()
    events = [t.update(1, (x, 200), i * 0.1) for i, x in enumerate(range(100, 500, 20))]
    assert events.count("entry") == 1 and "exit" not in events


def test_right_to_left_is_exit():
    t = make()
    events = [t.update(1, (x, 200), i * 0.1) for i, x in enumerate(range(500, 100, -20))]
    assert events.count("exit") == 1 and "entry" not in events


def test_entry_direction_can_be_inverted():
    t = make(entry_direction="negative")
    events = [t.update(1, (x, 200), i * 0.1) for i, x in enumerate(range(100, 500, 20))]
    assert events == [e for e in events if e != "entry"] and events.count("exit") == 1


def test_jitter_inside_dead_zone_never_counts():
    t = make()
    t.update(1, (200, 200), 0)
    events = [t.update(1, (320 + (5 if i % 2 else -5), 200), 0.1 * i) for i in range(1, 50)]
    assert all(e is None for e in events)


def test_bounce_within_cooldown_is_not_double_counted():
    t = make()
    assert t.update(1, (300, 0), 0.0) is None
    assert t.update(1, (340, 0), 0.1) == "entry"
    assert t.update(1, (300, 0), 0.2) is None      # bounce back inside cooldown → ignored
    assert t.update(1, (340, 0), 0.3) is None      # still on the entry side → no second entry
    assert t.update(1, (345, 0), 5.0) is None


def test_same_direction_twice_requires_crossing_back():
    t = make()
    t.update(1, (100, 0), 0)
    assert t.update(1, (500, 0), 1) == "entry"
    assert t.update(1, (600, 0), 5) is None        # keeps walking: no extra entry
    assert t.update(1, (100, 0), 10) == "exit"     # genuine return is an exit
    assert t.update(1, (500, 0), 15) == "entry"    # and a genuine re-entry counts


def test_track_first_seen_on_far_side_does_not_count():
    t = make()
    assert t.update(7, (500, 0), 0) is None
    assert t.update(7, (550, 0), 1) is None


def test_independent_tracks():
    t = make()
    t.update(1, (100, 0), 0); t.update(2, (500, 0), 0)
    assert t.update(1, (500, 0), 1) == "entry"
    assert t.update(2, (100, 0), 1) == "exit"


def test_horizontal_line_uses_feet():
    t = Tripwire(orientation="horizontal", position=0.5, margin_px=5, cooldown_s=0)
    t.set_frame_size(640, 480)  # y = 240
    assert Tripwire.anchor((0, 100, 50, 200), "horizontal") == (25, 200)
    t.update(1, Tripwire.anchor((0, 100, 50, 200), "horizontal"), 0)
    assert t.update(1, Tripwire.anchor((0, 200, 50, 300), "horizontal"), 1) == "entry"


def test_reconfigure_geometry_resets_memory():
    t = make()
    t.update(1, (100, 0), 0)
    t.reconfigure(position=0.25)
    assert t._tracks == {}


def test_prune_forgets_stale_tracks():
    t = make()
    t.update(1, (100, 0), 0)
    t.update(2, (100, 0), 50)
    t.prune(now=55, max_age_s=10)
    assert set(t._tracks) == {2}


def test_occupancy_never_negative():
    assert occupancy(0, 3, 5) == 0
    assert occupancy(10, 3, 5) == 8


def test_levels():
    assert level(5, 10, 0.8) == "NORMAL"
    assert level(8, 10, 0.8) == "BUSY"
    assert level(10, 10, 0.8) == "BUSY"
    assert level(11, 10, 0.8) == "OVERCROWDED"
