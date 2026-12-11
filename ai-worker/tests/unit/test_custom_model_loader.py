"""Checkpoint compatibility and forward safety for the owner-provided CoordAttn."""
import io
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import torch
import ultralytics
from torch import nn

from app.detection.coord_attention import CoordAttn, register_coord_attention
from app.detection.model_loader import load_yolo_model
from app.detection.detector import UltralyticsDetector
from app import runtime


@pytest.mark.parametrize("channels,c2",[(8,None),(16,16)])
def test_initialized_attention_keeps_parameters_and_nonsquare_shape(channels,c2):
    layer=CoordAttn(channels,c2).eval()
    before={name:value.clone() for name,value in layer.state_dict().items()}
    output=layer(torch.ones(2,channels,5,7))
    assert output.shape==(2,channels,5,7) and torch.isfinite(output).all()
    assert ((output>0)&(output<1)).all()
    assert all(torch.equal(value,layer.state_dict()[name]) for name,value in before.items())


def test_lazy_constructor_matches_user_implementation():
    layer=CoordAttn()
    assert not layer.initialized
    assert layer(torch.ones(2,8,5,7)).shape==(2,8,5,7)
    assert layer.initialized


def test_registration_resolves_legacy_main_pickle_and_is_idempotent(monkeypatch):
    import ultralytics.nn.modules as modules
    import ultralytics.nn.tasks as tasks
    main=sys.modules["__main__"]
    for module in (main,modules,tasks):monkeypatch.setattr(module,"CoordAttn",CoordAttn,raising=False)
    original=CoordAttn.__module__
    buffer=io.BytesIO()
    try:
        CoordAttn.__module__="__main__"
        torch.save(CoordAttn(8).eval(),buffer)
    finally:CoordAttn.__module__=original
    monkeypatch.delattr(main,"CoordAttn")
    buffer.seek(0)
    with pytest.raises(AttributeError,match="CoordAttn"):torch.load(buffer,weights_only=False)
    register_coord_attention();register_coord_attention()
    assert all(module.CoordAttn is CoordAttn for module in (main,modules,tasks))
    buffer.seek(0);loaded=torch.load(buffer,weights_only=False)
    before={name:value.clone() for name,value in loaded.state_dict().items()}
    assert loaded(torch.ones(2,8,5,7)).shape==(2,8,5,7)
    assert all(torch.equal(value,loaded.state_dict()[name]) for name,value in before.items())


def fake_checkpoint(monkeypatch,tmp_path,layers):
    weights=tmp_path/"test.pt";weights.write_bytes(b"checkpoint-fixture")
    model=SimpleNamespace(model=SimpleNamespace(modules=lambda:iter(layers)),names={0:"moto"})
    def loader(path):
        assert sys.modules["__main__"].CoordAttn is CoordAttn
        assert path==str(weights)
        return model
    monkeypatch.setattr(ultralytics,"YOLO",loader)
    return weights,model


@pytest.mark.parametrize("attention",[False,True])
def test_loader_registers_before_deserialization_and_accepts_old_models(monkeypatch,tmp_path,capsys,attention):
    layers=[CoordAttn(8)] if attention else [nn.Identity()]
    weights,model=fake_checkpoint(monkeypatch,tmp_path,layers)
    assert load_yolo_model(weights) is model
    captured=capsys.readouterr()
    assert captured.out==""  # Existing JSON-producing command-line tools retain clean stdout.
    assert '"event": "model_loaded"' in captured.err


@pytest.mark.parametrize("failure",["uninitialized","missing_layer"])
def test_loaded_attention_cannot_silently_create_random_weights(monkeypatch,tmp_path,failure):
    layer=CoordAttn() if failure=="uninitialized" else CoordAttn(8)
    if failure=="missing_layer":del layer.conv_h
    weights,_=fake_checkpoint(monkeypatch,tmp_path,[layer])
    with pytest.raises(RuntimeError,match="CoordAttn"):load_yolo_model(weights)


def test_weights_changed_during_load_are_rejected(monkeypatch,tmp_path):
    weights,model=fake_checkpoint(monkeypatch,tmp_path,[])
    def loader(path):weights.write_bytes(b"another-checkpoint");return model
    monkeypatch.setattr(ultralytics,"YOLO",loader)
    with pytest.raises(RuntimeError,match="changed"):load_yolo_model(weights)


def test_missing_ultralytics_has_actionable_error(monkeypatch,tmp_path):
    monkeypatch.setitem(sys.modules,"ultralytics",None)
    with pytest.raises(RuntimeError,match="Ultralytics"):load_yolo_model(tmp_path/"weights.pt")


def test_shared_runtime_and_direct_detector_use_the_same_loader(monkeypatch,tmp_path):
    from app.detection import model_loader
    calls=[]
    model=SimpleNamespace(__call__=lambda *a,**kw:[])
    def loader(path):calls.append(path);return model
    monkeypatch.setattr(model_loader,"load_yolo_model",loader)
    weights=str(tmp_path/"weights.pt")
    direct=UltralyticsDetector(weights,{0:"moto"},.25,.45,"cpu")
    shared=runtime.SharedModel(weights)
    assert direct.model is model and shared.model is model
    assert calls==[weights,weights]


def test_detector_passes_lower_inference_threshold_for_bytetrack(monkeypatch, tmp_path):
    from app.detection import model_loader
    seen_confs = []
    def predict(*_args, **kwargs):
        seen_confs.append(kwargs["conf"])
        return []
    monkeypatch.setattr(model_loader, "load_yolo_model", lambda _path: predict)
    det_default = UltralyticsDetector(str(tmp_path / "w.pt"), {3: "person"}, 0.25, 0.45, "cpu")
    det_dual = UltralyticsDetector(str(tmp_path / "w.pt"), {3: "person"}, 0.25, 0.45, "cpu", inference_confidence_threshold=0.15)
    frame = tmp_path  # dummy value forwarded untouched to fake predictor
    det_default.detect(frame)
    det_dual.detect(frame)
    assert seen_confs == [0.25, 0.15]
