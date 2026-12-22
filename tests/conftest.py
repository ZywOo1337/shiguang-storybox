"""Keep collection and tests independent of the developer's live credentials.

An autouse fixture would be too late: importing xingya.app creates its default
application during collection. Tests can still monkeypatch these empty defaults
or inspect explicitly selected temporary files with the standalone helper.
"""
import os
from pathlib import Path
import sys
import tempfile


_CONFIG_PREFIXES = (
    "OPENAI_", "DASHSCOPE_", "BAILIAN_", "TEXT_", "IMAGE_", "TTS_",
    "XINGYA_", "API_", "CHARACTER_REFERENCE_",
)


def _empty_dotenv(_path):
    return {}


def _restore(state):
    # Modules imported during collection may retain a direct _dotenv alias.
    for name, module in tuple(sys.modules.items()):
        if name.startswith("xingya.") and vars(module).get("_dotenv") is _empty_dotenv:
            setattr(module, "_dotenv", state["dotenv"])
    for name in tuple(os.environ):
        if name.startswith(_CONFIG_PREFIXES):
            os.environ.pop(name, None)
    os.environ.update(state["environment"])


def pytest_configure(config):
    if hasattr(config, "_xingya_configuration_isolation"):
        return
    import xingya.config as app_config

    state = {
        "dotenv": app_config._dotenv,
        "environment": {name: value for name, value in os.environ.items()
                        if name.startswith(_CONFIG_PREFIXES)},
    }
    config._xingya_configuration_isolation = state
    try:
        for name, module in tuple(sys.modules.items()):
            if name.startswith("xingya.") and vars(module).get("_dotenv") is state["dotenv"]:
                setattr(module, "_dotenv", _empty_dotenv)
        for name in tuple(state["environment"]):
            os.environ.pop(name, None)
        # The app imported during collection must not recover jobs or create a
        # database in the user's real data directory. Keep this under ignored tmp.
        temporary_root = Path(config.rootpath) / "tmp"
        temporary_root.mkdir(exist_ok=True)
        os.environ["XINGYA_DATA_DIR"] = tempfile.mkdtemp(
            prefix="pytest-collection-", dir=temporary_root)
    except BaseException:
        _restore(state)
        del config._xingya_configuration_isolation
        raise


def pytest_unconfigure(config):
    state = getattr(config, "_xingya_configuration_isolation", None)
    if state is not None:
        _restore(state)
        del config._xingya_configuration_isolation
