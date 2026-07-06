from transcript_engine import format_timestamp, safe_filename, validate_twitch_url


def test_srt_timestamp():
    assert format_timestamp(3661.234, srt=True) == "01:01:01,234"


def test_safe_filename():
    assert safe_filename('A Twitch: "Test" / Stream') == "A_Twitch_Test_Stream"


def test_valid_twitch_url():
    assert validate_twitch_url("https://www.twitch.tv/videos/123") == (
        "https://www.twitch.tv/videos/123"
    )


def test_invalid_domain():
    try:
        validate_twitch_url("https://example.com/video")
    except ValueError:
        return
    raise AssertionError("Expected a ValueError")
