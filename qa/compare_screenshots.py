"""Compare decoded screenshot pixels locally, without cropping, masking or resizing.

Requires numpy and Pillow. No network calls or repository writes are performed
other than writing the requested output directory.
"""
import argparse
from collections import defaultdict
from functools import lru_cache
import hashlib
import html
from itertools import combinations
import json
import os
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image


@lru_cache(maxsize=2)
def pixels(path):
    with Image.open(path) as image:
        return np.asarray(image.convert('RGBA'))


def describe(path, root):
    data = pixels(str(path))
    height, width = data.shape[:2]
    value = hashlib.sha256(f'{width}x{height}:RGBA:'.encode())
    value.update(data)
    return {'path': str(path), 'relative': path.relative_to(root).as_posix(),
            'variant': path.parent.name, 'name': path.name,
            'width': width, 'height': height, 'pixel_sha256': value.hexdigest(),
            'file_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def compare_arrays(left, right):
    """Count differing RGBA pixels; unequal extents are always differences.

    Percent denominator is the union of both image footprints aligned at (0,0).
    Channel-error metrics cover their overlapping area only. Work in strips to
    avoid allocating a full-size signed difference for long Help screenshots.
    """
    ah, aw = left.shape[:2]
    bh, bw = right.shape[:2]
    height, width = min(ah, bh), min(aw, bw)
    overlap = height * width
    union = ah * aw + bh * bw - overlap
    changed = ah * aw + bh * bw - 2 * overlap
    total_error, max_error = 0, 0
    for start in range(0, height, 128):
        a = left[start:start + 128, :width]
        b = right[start:start + 128, :width]
        # Slice the final strip to the common height if one image is taller.
        a, b = a[:min(len(a), len(b), height - start)], b[:min(len(a), len(b), height - start)]
        changed += int(np.any(a != b, axis=2).sum())
        difference = np.abs(a.astype(np.int16) - b.astype(np.int16))
        total_error += int(difference.sum(dtype=np.int64))
        max_error = max(max_error, int(difference.max(initial=0)))
    return {'pixel_identical': changed == 0 and left.shape == right.shape,
            'same_dimensions': left.shape == right.shape,
            'changed_pixels': changed, 'compared_pixels': union,
            'changed_percent': changed / union * 100 if union else 0,
            'overlap_mae_rgba': total_error / (overlap * 4) if overlap else None,
            'overlap_max_channel_error': max_error if overlap else None}


def compare_images(left, right):
    if left['pixel_sha256'] == right['pixel_sha256']:
        count = left['width'] * left['height']
        result = {'pixel_identical': True, 'same_dimensions': True,
                  'changed_pixels': 0, 'compared_pixels': count,
                  'changed_percent': 0, 'overlap_mae_rgba': 0,
                  'overlap_max_channel_error': 0}
    else:
        result = compare_arrays(pixels(left['path']), pixels(right['path']))
    result.update(left=left['relative'], right=right['relative'],
                  left_size=[left['width'], left['height']],
                  right_size=[right['width'], right['height']])
    return result


def summarize(pairs):
    differences = [p['changed_percent'] for p in pairs]
    return {'pairs': len(pairs),
            'identical': sum(p['pixel_identical'] for p in pairs),
            'dimension_mismatches': sum(not p['same_dimensions'] for p in pairs),
            'min_changed_percent': min(differences, default=0),
            'max_changed_percent': max(differences, default=0),
            'median_changed_percent': float(np.median(differences)) if differences else 0}


def inventory_gaps(inventory, variants, names):
    present = {(image['variant'], image['name']) for image in inventory}
    return {name: absent for name in sorted(names)
            if (absent := [variant for variant in variants if (variant, name) not in present])}


def matrix_table(pairs, lookup, label):
    labels = sorted({lookup[p[key]][label] for p in pairs for key in ['left', 'right']})
    matrix = {(lookup[p['left']][label], lookup[p['right']][label]): p for p in pairs}
    heading = ''.join(f'<th>{html.escape(v)}</th>' for v in labels)
    rows = []
    for a in labels:
        cells = []
        for b in labels:
            p = matrix.get((a, b), matrix.get((b, a)))
            if a == b:
                cells.append('<td class="same">—</td>')
            elif p:
                color = 'same' if p['pixel_identical'] else 'different'
                cells.append(f'<td class="{color}">{p["changed_percent"]:.4f}%</td>')
            else:
                cells.append('<td>Missing</td>')
        rows.append('<tr><th>' + html.escape(a) + '</th>' + ''.join(cells) + '</tr>')
    return '<div class="scroll"><table><thead><tr><th>Changed pixels</th>' + heading + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>'


def difference_image(left, right, destination):
    """Show exact changed pixels in magenta; missing image area in orange."""
    a, b = pixels(left['path']), pixels(right['path'])
    h, w = min(len(a), len(b)), min(a.shape[1], b.shape[1])
    result = np.full((max(len(a), len(b)), max(a.shape[1], b.shape[1]), 3), 255, dtype=np.uint8)
    # Two footprints may leave a bottom-right area covered by neither image.
    result[:len(a), :a.shape[1]] = (255, 170, 35)
    result[:len(b), :b.shape[1]] = (255, 170, 35)
    for start in range(0, h, 128):
        stop = min(start + 128, h)
        mask = np.any(a[start:stop, :w] != b[start:stop, :w], axis=2)
        result[start:stop, :w] = np.where(mask[:, :, None], (210, 0, 125), (255, 255, 255))
    Image.fromarray(result).save(destination)


def url(path, output):
    return quote(os.path.relpath(path, output).replace(os.sep, '/'), safe='/.-_')


def render(groups, case_groups, inventory, expected, missing, output, context):
    escape = html.escape
    sections, table, markdown = [], [], []
    lookup = {image['relative']: image for image in inventory}
    for index, (name, pairs) in enumerate(groups.items()):
        stats = summarize(pairs)
        identity = f'image-{index}'
        values = sorted({f"{v['width']}×{v['height']}" for v in inventory if v['name'] == name})
        table.append(f'<tr><th><a href="#{identity}">{escape(name)}</a></th><td>{stats["identical"]}/{stats["pairs"]}</td>'
                     f'<td>{stats["min_changed_percent"]:.4f}–{stats["max_changed_percent"]:.4f}%</td>'
                     f'<td>{stats["dimension_mismatches"]}</td></tr>')
        markdown.append(f'| {name} | {stats["identical"]}/{stats["pairs"]} | '
                        f'{stats["min_changed_percent"]:.4f}–{stats["max_changed_percent"]:.4f}% | {stats["dimension_mismatches"]} |')
        detail = f'<h2 id="{identity}">{escape(name)}</h2><p>Dimensions: {escape(", ".join(values))}</p>'
        detail += matrix_table(pairs, lookup, 'variant')
        if pairs:
            worst = max(pairs, key=lambda p: p['changed_percent'])
            if not worst['pixel_identical']:
                left, right = lookup[worst['left']], lookup[worst['right']]
                diff = output / 'diffs' / name
                difference_image(left, right, diff)
                images = [(left['path'], left['variant']), (right['path'], right['variant']),
                          (diff, 'Exact differences: magenta; unequal extents: orange')]
                detail += f'<p>Largest difference: {worst["changed_percent"]:.4f}%. Images below are display-scaled only; comparison uses full resolution.</p><div class="images">'
                for path, caption in images:
                    link = url(path, output)
                    detail += f'<figure><a href="{link}"><img loading="lazy" src="{link}" alt="{escape(caption)}"></a><figcaption>{escape(caption)}</figcaption></figure>'
                detail += '</div>'
        sections.append(detail)
    within_rows, within_matrices = [], []
    for name, pairs in case_groups.items():
        s = summarize(pairs)
        within_rows.append(f'<tr><th>{escape(name)}</th><td>{s["identical"]}/{s["pairs"]}</td>'
                           f'<td>{s["min_changed_percent"]:.4f}–{s["max_changed_percent"]:.4f}%</td></tr>')
        within_matrices.append('<details><summary>' + escape(name) + '</summary>' + matrix_table(pairs, lookup, 'name') + '</details>')
    all_pairs = [pair for pairs in groups.values() for pair in pairs]
    overall = summarize(all_pairs)
    title = f'{len(inventory)} screenshots · {len(expected)} platform/build combinations · {overall["identical"]}/{overall["pairs"]} matching-case pairs pixel-identical'
    note = ('Exact decoded RGBA pixels, aligned at the top left. No masks, tolerance, cropping, resizing or image registration. '
            'PNG metadata/compression differences do not count as pixel differences. Percentages include unequal image extents; '
            'channel errors in JSON cover only overlap. Different pixels do not imply different sleep stages. '
            'Between-case comparisons below are diagnostic: different models and recording lengths should produce different outputs.')
    provenance = ''
    if context and context.get('results'):
        source = context['results'][0]
        provenance = f"Source version {source['version']}; tested commit {source['commit']}."
        metrics = [case['metrics'] for row in context['results'] for case in row['cases'].values() if 'metrics' in case]
        if metrics:
            matches = sum(m['stage_agreement'] == 1 for m in metrics)
            error = max(m['max_probability_error'] for m in metrics)
            provenance += f' {matches}/{len(metrics)} scoring cases have exactly the reference stage labels; maximum probability deviation from that reference is {error:.8g}.'
    css = 'body{font:14px system-ui,sans-serif;max-width:1250px;margin:2rem auto;padding:0 1rem;color:#24292f}h1{font-size:24px}h2{font-size:18px;margin-top:3rem}table{border-collapse:collapse;width:100%;font-size:12px}th,td{border-bottom:1px solid #ddd;padding:.45rem;text-align:right}th:first-child{text-align:left}th{font-weight:500}.same{background:#e2f2e7}.different{background:#fff0d6}.scroll{overflow:auto}.images{display:flex;gap:12px;align-items:flex-start}figure{width:33%;margin:0}img{width:100%;max-height:600px;object-fit:contain;object-position:top;border:1px solid #ddd}figcaption{overflow-wrap:anywhere;font-size:12px}a{color:#245d9c}p{line-height:1.5}.warning{color:#a11b1b}'
    document = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>NIDRA screenshot comparison</title><style>' + css + '</style><h1>NIDRA screenshot comparison</h1>'
    document += '<p>' + escape(title) + '</p><p>' + escape(note) + '</p>'
    if provenance:
        document += '<p>' + escape(provenance) + '</p>'
    if missing:
        document += '<p class="warning">Missing images: ' + escape(str(missing)) + '</p>'
    document += '<table><thead><tr><th>Same case across platforms/builds</th><th>Identical pairs</th><th>Changed pixels: min–max</th><th>Unequal sizes</th></tr></thead><tbody>' + ''.join(table) + '</tbody></table>'
    document += '<h2>Different cases within each platform/build</h2><p>These are expected to differ. GUI images are compared with GUI images; plots with plots.</p><table><thead><tr><th>Platform/build · image kind</th><th>Identical pairs</th><th>Changed pixels: min–max</th></tr></thead><tbody>' + ''.join(within_rows) + '</tbody></table>'
    document += ''.join(within_matrices)
    document += ''.join(sections) + '<p><a href="comparisons.json">Full pairwise metrics and source image hashes</a></p></html>'
    (output / 'index.html').write_text(document, encoding='utf-8')
    summary = '# Local screenshot comparison\n\n' + title + '\n\n' + note + '\n\n' + provenance + '\n\n'
    summary += '| Screenshot | Identical pairs | Changed pixels: min–max | Unequal sizes |\n| :--- | ---: | ---: | ---: |\n' + '\n'.join(markdown) + '\n'
    if missing:
        summary += '\nMissing images: ' + str(missing) + '\n'
    (output / 'summary.md').write_text(summary, encoding='utf-8')
    return overall


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='Directory containing platform/build screenshot folders')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--results', type=Path, help='Original results.json, for expected variants and scoring context')
    args = parser.parse_args()
    root, output = args.input.resolve(), args.output.resolve()
    if output == root or root in output.parents:
        parser.error('Output must be outside the input screenshot tree')
    inventory = [describe(p, root) for p in sorted(root.glob('*/*.png'))]
    if not inventory:
        parser.error('No platform/build PNG screenshots found')
    context = json.loads(args.results.read_text()) if args.results else None
    expected = sorted({row['platform'] + '-' + row['engine'] for row in context['results']}) if context else sorted({image['variant'] for image in inventory})
    grouped, within = defaultdict(list), defaultdict(list)
    for image in inventory:
        grouped[image['name']].append(image)
        for suffix in ['-gui.png', '-plot.png']:
            if image['name'].endswith(suffix):
                within[image['variant'] + ' · ' + suffix[1:-4]].append(image)
    if context:
        # Also notice an image missing everywhere, rather than silently dropping it.
        for row in context['results']:
            for case in row['cases'].values():
                for image in case.get('images', []):
                    grouped.setdefault(Path(image).name, [])
    missing = inventory_gaps(inventory, expected, grouped)
    cross_pairs, within_pairs = {}, {}
    for name, images in sorted(grouped.items()):
        cross_pairs[name] = [compare_images(a, b) for a, b in combinations(images, 2)]
        print(name, json.dumps(summarize(cross_pairs[name])), flush=True)
    for name, images in sorted(within.items()):
        within_pairs[name] = [compare_images(a, b) for a, b in combinations(images, 2)]
    output.mkdir(parents=True, exist_ok=True)
    (output / 'diffs').mkdir(exist_ok=True)
    overall = render(cross_pairs, within_pairs, inventory, expected, missing, output, context)
    data = {'method': 'exact decoded RGBA pixels; no masks/tolerance/cropping/resizing',
            'expected_variants': expected, 'missing_images': missing, 'inventory': inventory,
            'matching_case_summary': overall, 'matching_case_pairs': cross_pairs,
            'different_case_pairs': within_pairs, 'source_results': context}
    (output / 'comparisons.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    print('OVERALL', json.dumps(overall), flush=True)
    print('REPORT', output / 'index.html', flush=True)


if __name__ == '__main__':
    main()
