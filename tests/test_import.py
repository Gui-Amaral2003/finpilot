from importlib.metadata import version

import finpilot


def test_installed_package() -> None:
    assert finpilot.__name__ == "finpilot"
    assert version("finpilot")
