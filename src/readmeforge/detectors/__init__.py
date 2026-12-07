"""Ecosystem detectors. Importing this package registers all of them."""

from readmeforge.detectors import dotnet, go, java, node, php, python, ruby, rust  # noqa: F401
from readmeforge.detectors.base import Detector, register, registered_detectors

__all__ = ["Detector", "register", "registered_detectors"]
