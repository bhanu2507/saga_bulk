from app import _format_lrc_timestamp, _sanitize_folder_name


def test_sanitize_folder_name():
    assert _sanitize_folder_name("Hello / World!!") == "Hello_World"


def test_lrc_timestamp_format():
    assert _format_lrc_timestamp(65.23) == "[01:05.23]"
