"""Explicit maintainer operation: freeze outputs of the pinned PyPI 0.2.3 wheel.

CI never runs this script. The short case applies only the empty-batch fix to
the released scorer; all preprocessing and class mapping remain from 0.2.3.
These are regression references, not independent author or human labels.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    args = parser.parse_args()
    cache = args.cache.resolve()
    from prepare_assets import download, digest
    manifest = json.loads((HERE / 'assets.json').read_text())
    wheel = cache / 'reference/nidra-0.2.3-py3-none-any.whl'
    download(manifest['reference_wheel'], wheel)
    reference = cache / 'reference/installed'
    reference.mkdir(exist_ok=True)
    with zipfile.ZipFile(wheel) as z:
        z.extractall(reference)
    sys.path.insert(0, str(reference))
    import NIDRA
    assert Path(NIDRA.__file__).is_relative_to(reference)
    import numpy as np
    import onnxruntime as ort
    from appdirs import user_data_dir
    import shutil
    model_dir = Path(user_data_dir()) / 'NIDRA/models'
    model_dir.mkdir(parents=True, exist_ok=True)
    for p in (cache / 'models').glob('*.onnx'):
        target = model_dir / p.name
        if not target.exists() or digest(target) != digest(p):
            shutil.copyfile(p, target)
    # Limit threads on the maintainer's machine; all CI runners use CPU too.
    original_session = ort.InferenceSession
    def session(*a, **kw):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        return original_session(*a, sess_options=opts, providers=['CPUExecutionProvider'], **kw)
    ort.InferenceSession = session
    from NIDRA.forehead_scorer import ForeheadScorer
    original_predict = ForeheadScorer._predict
    def short_predict(self):
        valid = self.processed_data[0]
        valid = valid[np.isfinite(valid).all(axis=(1, 2))]
        self.raw_predictions = self.session.run(None, {self.input_name: valid[None].astype(np.float32)})[0].reshape(-1, 6)
    from checks import human_metrics
    output = HERE / 'baselines'
    output.mkdir(exist_ok=True)
    provenance = {'reference': manifest['reference_wheel'], 'cases': {}}
    for case in json.loads((HERE / 'cases.json').read_text()):
        print('Reference', case['id'], flush=True)
        ForeheadScorer._predict = short_predict if case.get('short_reference_fix') else original_predict
        input_path = cache / 'fixtures' / case['input']
        stages, probabilities = NIDRA.scorer(type=case['type'], input=input_path,
            model=case['model'], channels=case.get('channels'),
            hypnogram=False, hypnodensity=False, plot=False).score()
        assert stages is not None and probabilities is not None
        target = output / (case['id'] + '.npz')
        np.savez_compressed(target, stages=stages, probabilities=probabilities)
        info = {'epochs': len(stages), 'sha256': digest(target), 'input_sha256': digest(input_path),
                'short_reference_fix': bool(case.get('short_reference_fix'))}
        if case.get('truth'):
            info['human'] = human_metrics(cache / 'fixtures' / case['truth'], stages)
        provenance['cases'][case['id']] = info
    (output / 'provenance.json').write_text(json.dumps(provenance, indent=2) + '\n')
    print(json.dumps(provenance, indent=2))


if __name__ == '__main__':
    main()
