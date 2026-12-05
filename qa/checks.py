"""Numerical checks shared by the GUI tests and reference preparation."""
from pathlib import Path
import numpy as np

STAGES = [0, 1, 2, 3, 5]
PROBABILITY_ATOL = 0.002


def human_metrics(annotation_path, prediction):
    import mne
    annotations = mne.read_annotations(annotation_path)
    truth = np.full(len(prediction), -1, dtype=int)
    starts = np.arange(len(prediction)) * 30
    mapping = {'Sleep stage W': 0, 'Sleep stage 1': 1, 'Sleep stage 2': 2,
               'Sleep stage 3': 3, 'Sleep stage 4': 3, 'Sleep stage R': 5}
    for onset, duration, description in zip(annotations.onset, annotations.duration, annotations.description):
        if description in mapping:
            truth[(starts >= onset) & (starts < onset + duration)] = mapping[description]
    valid = truth >= 0
    assert valid.sum() > 100, 'Too few aligned human-scored epochs'
    matrix = np.zeros((5, 5), dtype=int)
    for actual, predicted in zip(truth[valid], prediction[valid]):
        if int(predicted) in STAGES:
            matrix[STAGES.index(int(actual)), STAGES.index(int(predicted))] += 1
    assert matrix.sum() == valid.sum(), 'Unexpected predicted class in five-stage evaluation'
    total = int(matrix.sum())
    accuracy = float(np.trace(matrix) / total)
    expected = float(matrix.sum(axis=0) @ matrix.sum(axis=1) / total ** 2)
    kappa = (accuracy - expected) / (1 - expected)
    denominators = matrix.sum(axis=0) + matrix.sum(axis=1)
    f1 = np.divide(2 * matrix.diagonal(), denominators, out=np.zeros(5), where=denominators > 0)
    return {'epochs': total, 'accuracy': accuracy, 'kappa': float(kappa),
            'macro_f1': float(f1.mean()), 'confusion_matrix': matrix.tolist()}


def compare(stages, probabilities, baseline):
    expected = np.load(baseline, allow_pickle=False)
    assert probabilities.shape == expected['probabilities'].shape, 'Probability/epoch shape changed'
    assert stages.shape == expected['stages'].shape, 'Stage/epoch shape changed'
    assert len(stages) > 0 and np.isfinite(probabilities).all(), 'Missing or non-finite predictions'
    assert probabilities.min() >= -1e-6 and probabilities.max() <= 1.000001
    np.testing.assert_allclose(probabilities.sum(axis=1), 1, atol=1e-4)
    class_codes = np.array([0, 1, 2, 3, 5, 6][:probabilities.shape[1]])
    np.testing.assert_array_equal(stages, class_codes[probabilities.argmax(axis=1)])
    maximum = float(np.max(np.abs(probabilities - expected['probabilities'])))
    assert maximum <= PROBABILITY_ATOL, f'Probability regression: max difference {maximum:.6g}'
    mismatch = stages != expected['stages']
    ordered = np.sort(expected['probabilities'], axis=1)
    margin = ordered[:, -1] - ordered[:, -2]
    assert not np.any(mismatch & (margin > 2 * PROBABILITY_ATOL)), 'Confident stage predictions changed'
    assert mismatch.mean() <= 0.005, 'Stage agreement fell below 99.5%'
    return {'epochs': len(stages), 'stage_agreement': float(np.mean(~mismatch)),
            'near_tie_disagreements': int(mismatch.sum()), 'max_probability_error': maximum}
