from app.infrastructure.ml.training.clustering import CLUSTER_NAMES, CLUSTER_DESCRIPTIONS, CLUSTER_FEATURES


def test_cluster_features_defined():
    assert len(CLUSTER_FEATURES) > 0
    assert "population" in CLUSTER_FEATURES
    assert "avg_income" in CLUSTER_FEATURES
    assert "walk_score" in CLUSTER_FEATURES


def test_cluster_names_up_to_10():
    for i in range(10):
        assert i in CLUSTER_NAMES
        assert isinstance(CLUSTER_NAMES[i], str)
        assert len(CLUSTER_NAMES[i]) > 0


def test_cluster_descriptions_up_to_10():
    for i in range(10):
        assert i in CLUSTER_DESCRIPTIONS
        assert isinstance(CLUSTER_DESCRIPTIONS[i], str)
        assert len(CLUSTER_DESCRIPTIONS[i]) > 0


def test_cluster_0_is_affluent():
    assert "Affluent" in CLUSTER_NAMES[0]


def test_cluster_names_unique():
    assert len(set(CLUSTER_NAMES.values())) == len(CLUSTER_NAMES)


def test_cluster_features_all_strings():
    assert all(isinstance(f, str) for f in CLUSTER_FEATURES)


def test_import_clustering_trainer():
    from app.infrastructure.ml.training.clustering import ClusteringTrainer
    assert ClusteringTrainer is not None
