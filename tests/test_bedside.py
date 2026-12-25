"""What the StandBy page remembers, and when it wakes."""
import pytest

try:
    from homehub import bedside
except ImportError:
    import bedside


@pytest.fixture
def bed(tmp_path):
    return bedside.Bedside(tmp_path)


def test_standby_look_is_kept_for_each_screen(bed, tmp_path):
    bed.change("phone", {"face": "flip", "color": "sky"})
    bed.change("tablet", {"face": "analog"})
    again = bedside.Bedside(tmp_path)
    assert again.look("phone")["face"] == "flip" and again.look("phone")["color"] == "sky"
    assert again.look("tablet")["face"] == "analog" and again.look("kitchen") == bedside.START


@pytest.mark.parametrize("wrong", [{"face": "none"}, {"sleep": 7}, {"sleep": True}, {"hour24": 1}, {"unknown": 1}, {"face": ["flip"]}])
def test_standby_refuses_unknown_choices(bed, wrong):
    with pytest.raises(ValueError):
        bed.change("phone", wrong)
    assert bed.look("phone") == bedside.START


def test_standby_with_a_damaged_file(tmp_path):
    (tmp_path / "standby.json").write_text("{not json")
    assert bedside.Bedside(tmp_path).look("phone") == bedside.START
    (tmp_path / "standby.json").write_text('{"looks": {"phone": {"face": "gone", "sleep": 5}}}')
    assert bedside.Bedside(tmp_path).look("phone") == {**bedside.START, "sleep": 5}


def test_standby_keeps_at_most_30_screens(bed):
    for i in range(30):
        bed.change(f"screen{i}", {"face": "flip"})
    with pytest.raises(ValueError):
        bed.change("one more", {"face": "flip"})
    bed.change("screen3", {"face": "solar"})


def test_standby_wakes_for_a_hand_a_bump_and_a_lamp(bed):
    still = dict(light=1, near=5, push=[6.1, -.5, 7.3])
    assert not bed.feel(**still) and not bed.feel(**{**still, "push": [6.12, -.51, 7.31]})
    assert bed.feel(**{**still, "near": 0})
    assert not bed.feel(**{**still, "near": 0}) and not bed.feel(**still)       # a hand that stays or leaves is no news
    assert bed.feel(**{**still, "push": [6.1, .4, 7.3]})
    bed.feel(**still)
    assert bed.feel(**{**still, "light": 60})
    assert not bed.feel(light=None, near=None, push=None)
    assert bed.stirs >= 3
    bed.feel(**still)
    bed.felt -= 60                              # a minute ago says nothing about now
    assert not bed.feel(**{**still, "push": [0, 9.8, 0]})


def test_stopwatch(bed):
    bed.watch("start", 1000)
    bed.watch("start", 1005)
    bed.watch("lap", 1010)
    bed.watch("pause", 1030)
    assert bed.data["watch"] == {"from": 0, "sum": 30, "laps": [10]}
    bed.watch("start", 2000)
    bed.watch("pause", 2005)
    assert bed.data["watch"]["sum"] == 35
    bed.watch("reset")
    assert bed.data["watch"] == {"from": 0, "sum": 0, "laps": []}


def test_sunrise_before_an_alarm(bed):
    now = 1_000_000.0
    bed.seen["main"] = now
    assert bed.dawn("main", now + 60, now) is None                  # off until somebody chooses it
    bed.change("main", {"sunrise": 10})
    assert bed.dawn("main", now + 601, now) is None and bed.dawn("main", None, now) is None
    assert bed.dawn("main", now + 300, now) == .5 and bed.dawn("main", now + 6, now) == .99
    assert bed.dawn("other", now + 300, now) is None                # each screen has its own choice
    bed.seen["main"] = now + 310
    assert bed.dawn("main", now + 90000, now + 310) == 1            # it stays light after the alarm
    bed.seen["main"] = now + 1000
    assert bed.dawn("main", now + 90000, now + 1000) is None


def test_sunrise_ends_when_the_alarm_is_switched_off(bed):
    now = 1_000_000.0
    bed.change("main", {"sunrise": 20})
    bed.seen["main"] = now
    assert bed.dawn("main", now + 600, now) == .5
    assert bed.dawn("main", None, now) is None and not bed.rises
    assert bed.dawn("main", now + 600, now + 61) is None            # StandBy is not open any more
