from desktop.launcher import find_free_port


def test_find_free_port_is_valid() -> None:
    port = find_free_port()
    assert 1024 <= port <= 65535
