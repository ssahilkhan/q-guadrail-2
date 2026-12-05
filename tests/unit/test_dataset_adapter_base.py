"""Regression tests for ``q_guardian.datasets.base`` (the dataset adapter base class).

Two defects existed at the base commit:

* ``base.py`` called ``logging.getLogger`` without importing ``logging``, so
  importing ``q_guardian.datasets`` raised ``NameError``.
* ``DatasetAdapter`` defined ``get_dataset_info`` three times; the last definition
  (the one that wins) called itself, so the inherited method recursed forever.
"""

from __future__ import annotations

import subprocess
import sys

from q_guardian.datasets.base import (
    BinaryDatasetAdapterMixin,
    DatasetAdapter,
    DatasetMetadata,
    MultiClassDatasetAdapterMixin,
)


def _metadata(num_classes: int = 5) -> DatasetMetadata:
    return DatasetMetadata(
        name="toy",
        version="1",
        source_url="",
        license="",
        num_samples=0,
        num_features=0,
        num_classes=num_classes,
        class_names=[],
        feature_names=[],
        label_names=[],
        checksum="",
    )


def test_datasets_package_imports_in_a_fresh_interpreter() -> None:
    """The package must import cleanly; a ``NameError`` here broke every consumer."""
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            "import q_guardian.datasets.base, q_guardian.datasets; "
            "assert q_guardian.datasets.base.logger.name == 'q_guardian.datasets.base'",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr


def test_inherited_get_dataset_info_returns_instead_of_recursing() -> None:
    class Minimal(DatasetAdapter):
        NAME = "minimal"
        VERSION = "9.9"

    info = Minimal().get_dataset_info()

    assert info["name"] == "minimal"
    assert info["version"] == "9.9"
    assert info["num_samples"] == 0
    assert info["class_distribution"] == {}


def test_get_dataset_info_is_defined_exactly_once() -> None:
    """The duplicate definitions silently shadowed each other; keep one."""
    import inspect

    source = inspect.getsource(DatasetAdapter)
    assert source.count("def get_dataset_info") == 1


def test_mixins_remain_plain_mixins_that_resolve_metadata_through_the_adapter() -> None:
    """Mixin semantics: they stay outside the ``DatasetAdapter`` hierarchy and rely on MRO."""
    assert not issubclass(BinaryDatasetAdapterMixin, DatasetAdapter)
    assert not issubclass(MultiClassDatasetAdapterMixin, DatasetAdapter)

    class Toy(DatasetAdapter):
        @property
        def metadata(self) -> DatasetMetadata:
            return _metadata()

        def get_class_names(self) -> list[str]:
            return ["a", "b", "c"]

    class BinaryToy(BinaryDatasetAdapterMixin, Toy):
        pass

    class MultiToy(MultiClassDatasetAdapterMixin, Toy):
        pass

    binary = BinaryToy().metadata
    assert binary.num_classes == 2
    assert binary.class_names == ["Normal", "Attack"]

    multi = MultiToy().metadata
    assert multi.num_classes == 3
    assert multi.class_names == ["a", "b", "c"]
