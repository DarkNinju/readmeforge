"""Ecosystem detectors. Importing this package registers all of them."""

from readmeforge.detectors import (  # noqa: F401
    dart,
    dotnet,
    elixir,
    go,
    java,
    node,
    php,
    python,
    ruby,
    rust,
)
from readmeforge.detectors.base import Detector, register, registered_detectors

__all__ = ["Detector", "register", "registered_detectors"]
