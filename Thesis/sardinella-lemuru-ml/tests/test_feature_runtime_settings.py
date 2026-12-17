from types import SimpleNamespace
from threading import RLock
from unittest.mock import Mock
import json

import pytest
from fastapi import HTTPException

from src.api import app
from src.api.domain import InspectionState
from src.inference.supporting_feature_fusion import SupportingFusionConfig


@pytest.fixture
def settings(monkeypatch,tmp_path):
    (tmp_path/'configs').mkdir()
    engine=SimpleNamespace(supporting_fusion_config=SupportingFusionConfig(enabled=True))
    quality=SimpleNamespace(_grading_engine=engine,reset_tracks=Mock())
    monkeypatch.setattr(app,'REPO_ROOT',tmp_path)
    monkeypatch.setattr(app,'state',InspectionState())
    monkeypatch.setattr(app,'quality_model',quality)
    monkeypatch.setattr(app,'service',SimpleNamespace(has_live_worker=lambda:False,_processing_lock=RLock()))
    monkeypatch.setattr(app,'inspection_sessions',SimpleNamespace(active=False))
    monkeypatch.setattr(app,'_status_payload',lambda:{})
    monkeypatch.delenv('FISH_FEATURE_FUSION_MODE',raising=False)
    monkeypatch.delenv('FISH_WEIGHTED_SUPPORT',raising=False)
    return engine,quality,tmp_path/'configs/feature_runtime.json'


@pytest.mark.parametrize('mode', ['assisted', 'experimental'])
def test_setting_executes_and_persists_actual_engine_mode(settings, mode):
    engine,quality,path=settings
    response=app._update_settings_locked({'feature_fusion_mode':mode,'feature_measurement_profile':'realtime'})
    assert response['supporting_features']['mode']==engine.supporting_fusion_config.mode==mode
    assert engine.supporting_fusion_config.measurement_profile=='realtime'
    assert json.loads(path.read_text())=={'mode':mode,'measurement_profile':'realtime'}
    quality.reset_tracks.assert_called_once()
    assert not any(response['supporting_features']['calibration_approved'].values())


@pytest.mark.parametrize('value',[None,[],{},True,'invalid'])
def test_invalid_settings_are_atomic(settings,value):
    engine,_,path=settings
    old=engine.supporting_fusion_config
    with pytest.raises(HTTPException):app._update_settings_locked({'feature_measurement_profile':value})
    assert engine.supporting_fusion_config is old and not path.exists()


def test_environment_override_is_honored(settings,monkeypatch):
    monkeypatch.setenv('FISH_FEATURE_FUSION_MODE','validated')
    with pytest.raises(HTTPException) as error:app._update_settings_locked({'feature_fusion_mode':'experimental'})
    assert error.value.status_code==409


def test_session_failure_rolls_back_persistence_and_runtime(settings,monkeypatch):
    engine,_,path=settings;old=engine.supporting_fusion_config
    path.write_text('{"mode":"validated"}')
    monkeypatch.setattr(app,'inspection_sessions',SimpleNamespace(active=True))
    monkeypatch.setattr(app,'rotate_durable_session',Mock(side_effect=OSError('injected')))
    with pytest.raises(HTTPException):app._update_settings_locked({'feature_fusion_mode':'experimental'})
    assert engine.supporting_fusion_config is old and json.loads(path.read_text())=={'mode':'validated'}


def test_live_worker_locks_mode(settings,monkeypatch):
    monkeypatch.setattr(app.service,'has_live_worker',lambda:True)
    with pytest.raises(HTTPException) as error:app._update_settings_locked({'feature_fusion_mode':'experimental'})
    assert error.value.status_code==409
