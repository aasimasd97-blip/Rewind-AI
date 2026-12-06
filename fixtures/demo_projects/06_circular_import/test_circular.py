from module_a import greet


def test_greet():
    assert greet("Engineer") == "Hello, Engineer!"
