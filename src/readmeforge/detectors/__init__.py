"""Ecosystem detectors. Importing this package registers all of them."""

from readmeforge.detectors import go, java, node, python, rust  # noqa: F401  (registration)
from readmeforge.detectors.base import Detector, register, registered_detectors

__all__ = ["Detector", "register", "registered_detectors"]
