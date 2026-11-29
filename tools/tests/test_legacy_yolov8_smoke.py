"""Prevent raw YOLOv8 IDs from being mistaken for the five canonical IDs."""
import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"ai-worker/scripts"))
from legacy_yolov8_smoke import raw_to_canonical

CANONICAL={0:"moto",1:"truck",2:"bus",3:"person",4:"car"}
LEGACY={0:"red_light",4:"person",5:"person_moto",6:"car",7:"bus",8:"truck",9:"moto"}


def test_legacy_mapping_uses_names_instead_of_numeric_order():
    assert raw_to_canonical(LEGACY,CANONICAL)=={9:0,8:1,7:2,4:3,6:4}


def test_direct_canonical_model_requires_no_remapping():
    assert raw_to_canonical(CANONICAL,CANONICAL)=={index:index for index in CANONICAL}


def test_unrelated_native_classes_are_not_silently_aliased():
    assert 5 not in raw_to_canonical(LEGACY,CANONICAL)


@pytest.mark.parametrize("missing",[4,6,7,8,9])
def test_missing_supported_class_is_rejected(missing):
    names=dict(LEGACY);names.pop(missing)
    with pytest.raises(ValueError,match="Missing"):raw_to_canonical(names,CANONICAL)


def test_duplicate_model_label_is_rejected():
    with pytest.raises(ValueError,match="Ambiguous"):raw_to_canonical({**LEGACY,11:"person"},CANONICAL)
