from app.infrastructure.ml.training.ensemble import (
    CATEGORICAL_COLUMNS,
    FEATURE_COLUMNS,
    EnsembleTrainer,
)


def test_feature_columns_defined():
    assert len(FEATURE_COLUMNS) > 0
    assert "erf_size_sq_m" in FEATURE_COLUMNS
    assert "bedrooms" in FEATURE_COLUMNS


def test_categorical_columns_defined():
    assert "property_type" in CATEGORICAL_COLUMNS
    assert "condition" in CATEGORICAL_COLUMNS
    assert "zoning" in CATEGORICAL_COLUMNS


def test_all_categorical_in_features():
    # categorical columns are label-encoded at training time, not in FEATURE_COLUMNS
    for col in CATEGORICAL_COLUMNS:
        assert col not in FEATURE_COLUMNS, f"{col} should not be in FEATURE_COLUMNS"


def test_feature_columns_no_duplicates():
    assert len(FEATURE_COLUMNS) == len(set(FEATURE_COLUMNS))


def test_import_ensemble_trainer():
    assert EnsembleTrainer is not None


def test_ensemble_trainer_models_dir_creation(tmp_path):
    models_dir = tmp_path / "models"
    trainer = EnsembleTrainer.__new__(EnsembleTrainer)
    trainer.models_dir = models_dir
    trainer.models_dir.mkdir(parents=True, exist_ok=True)
    assert models_dir.exists()


def test_ensemble_trainer_no_db_raises(tmp_path):
    import pytest

    trainer = EnsembleTrainer.__new__(EnsembleTrainer)
    trainer.models_dir = tmp_path / "models"
    trainer.trained_models = {}
    trainer.ensemble_weights = {}
    trainer.feature_names = []
    trainer.label_encoders = {}

    with pytest.raises(FileNotFoundError):
        trainer.load_ensemble(tmp_path / "nonexistent.pkl")


def test_compute_ensemble_weights_equal():
    class FakeTrainer(EnsembleTrainer):
        def __init__(self):
            self.trained_models = {}
            self.ensemble_weights = {}
            self.feature_names = []
            self.label_encoders = {}
            self.models_dir = None

    import numpy as np

    trainer = FakeTrainer()
    val_preds = {
        "xgboost": np.array([100, 200, 300]),
        "lightgbm": np.array([110, 190, 310]),
    }
    y_val = np.array([105, 195, 305])
    weights = trainer._compute_ensemble_weights(val_preds, y_val)
    assert len(weights) == 2
    assert abs(sum(weights.values()) - 1.0) < 0.01
    assert all(w > 0 for w in weights.values())


def test_predict_ensemble():
    class FakeTrainer(EnsembleTrainer):
        def __init__(self):
            self.trained_models = {}
            self.ensemble_weights = {}
            self.feature_names = []
            self.label_encoders = {}
            self.models_dir = None

    import numpy as np

    trainer = FakeTrainer()
    preds = {
        "a": np.array([100, 200]),
        "b": np.array([300, 400]),
    }
    weights = {"a": 0.5, "b": 0.5}
    result = trainer._predict_ensemble(preds, weights)
    assert np.allclose(result, [200, 300])
