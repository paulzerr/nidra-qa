"""Download immutable public fixtures/models and derive boundary-case EDFs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent


def digest(path):
    with Path(path).open('rb') as f:
        value = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            value.update(chunk)
        return value.hexdigest()


def download(asset, destination):
    destination = Path(destination)
    if destination.exists() and digest(destination) == asset['sha256']:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + '.download')
    print('Fetching', destination.name, flush=True)
    with urlopen(asset['url'], timeout=120) as response, temporary.open('wb') as f:
        shutil.copyfileobj(response, f)
    if digest(temporary) != asset['sha256']:
        temporary.unlink()
        raise ValueError('Checksum mismatch: ' + destination.name)
    temporary.replace(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    manifest = json.loads((HERE / 'assets.json').read_text())
    for asset in manifest['assets']:
        target = args.cache / asset['path']
        if args.verify_only:
            assert digest(target) == asset['sha256'], target
        else:
            download(asset, target)
    if args.verify_only:
        generated = json.loads((args.cache / 'fixtures/generated.json').read_text())
        for name, value in generated.items():
            assert digest(args.cache / 'fixtures' / name) == value, name
        print('All fixture and model checksums verified.')
        return
    import mne
    import numpy as np
    import edfio
    raw_l = mne.io.read_raw_edf(args.cache / 'fixtures/forehead/EEG_L.edf', preload=True, verbose=False)
    raw_r = mne.io.read_raw_edf(args.cache / 'fixtures/forehead/EEG_R.edf', preload=True, verbose=False)
    assert raw_l.info['sfreq'] == raw_r.info['sfreq']
    generated = {}
    for epochs in [50, 100, 101]:
        samples = int(epochs * 30 * raw_l.info['sfreq'])
        data = np.vstack([raw_l.get_data()[0, :samples], raw_r.get_data()[0, :samples]])
        assert data.shape[1] == samples
        name = f'forehead-{epochs}.edf'
        path = args.cache / 'fixtures' / name
        signals = [edfio.EdfSignal(values * 1e6, raw_l.info['sfreq'], label=label,
                   physical_dimension='uV') for values, label in zip(data, ['EEG left', 'EEG right'])]
        edfio.Edf(signals).write(path)
        generated[name] = digest(path)
    (args.cache / 'fixtures/generated.json').write_text(json.dumps(generated, indent=2) + '\n')
    print('Prepared fixtures:', args.cache)


if __name__ == '__main__':
    main()
