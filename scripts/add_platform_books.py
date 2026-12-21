#!/usr/bin/env python3
"""Add books from the National Smart Education Platform that the kebiao library does not hold (maintainers only).

Usage:
  python3 scripts/add_platform_books.py <download_dir> <release_dir> <platform_id> [<platform_id> ...]

<download_dir> holds <platform_id>.pdf, saved from the signed-in platform reader.
Each file is checked against the platform's MD5 (plain, or S3 multipart `md5-N`),
copied to 学段/学科/版本/ (split into parts over 95 MB, the whole file going to
<release_dir> for the Release) and recorded in extra_books.json. Then run
  python3 scripts/build_from_kebiao.py --from-catalog
to rewrite catalog.json, SHA256SUMS.txt, .gitignore and README.md.
"""
import datetime
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from build_from_kebiao import EXTRA, GRADES, PART_SIZE, REPO, SPLIT_AT, VOLUME_SLUG, sha256_of

DETAILS = 'https://s-file-{}.ykt.cbern.com.cn/zxx/ndrv2/resources/tch_material/details/{}.json'
PAGE = 'https://basic.smartedu.cn/tchMaterial/detail?contentType=assets_document&contentId={}&catalogType=tchMaterial&subCatalog=dzjc'
STAGES = {'小学': 'primary', '初中': 'junior'}
SUBJECT_SLUG = {'语文': 'chinese', '数学': 'math', '英语': 'english', '科学': 'science', '物理': 'physics',
                '化学': 'chemistry', '生物学': 'biology', '地理': 'geography', '历史': 'history'}
EDITION_SLUG = {'苏教版': 'sj', '浙教版': 'zj', '苏科版': 'sk', '译林版': 'yl', '北师大版': 'bsd',
                '北京版': 'bj', '沪教版': 'hj', '沪教版（五四学制）': 'hj54', '青岛版': 'qd', '冀教版': 'jj', '湘教版': 'xj'}
REVISED = '根据2022年版课程标准修订'


def details(pid):
    for host in (1, 2, 3):
        try:
            with urllib.request.urlopen(DETAILS.format(host, pid), timeout=60) as r:
                return json.load(r)
        except OSError:
            continue
    sys.exit(f'no platform details for {pid}')


def md5_ok(path, want):
    data = Path(path).read_bytes()
    if '-' not in want:
        return hashlib.md5(data).hexdigest() == want
    for mib in (5, 8, 16, 40, 50):
        size = mib << 20
        parts = [hashlib.md5(data[i:i + size]).digest() for i in range(0, len(data), size)]
        if f"{hashlib.md5(b''.join(parts)).hexdigest()}-{len(parts)}" == want:
            return True
    return False


def pdf_page_count(src, pdf):
    """Accept qpdf warnings only when the reported page count matches the platform."""
    result = subprocess.run(['qpdf', '--show-npages', str(src)], capture_output=True, text=True)
    props = pdf.get('custom_properties') or {}
    expected = next((item['value'] for item in props.get('requirements', [])
                     if item.get('name') == 'pagesize'), None)
    if result.returncode != 3 or expected is None:
        result.check_returncode()
    pages = int(result.stdout.strip())
    if pages < 1 or (expected is not None and pages != int(expected)):
        sys.exit(f'page count does not match the platform file: {src}')
    if result.returncode == 3:
        print(result.stderr.strip(), file=sys.stderr)
    return pages


def main():
    download_dir, release_dir, ids = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
    release_dir.mkdir(parents=True, exist_ok=True)
    extras = json.loads(EXTRA.read_text(encoding='utf-8')) if EXTRA.exists() else []
    today = datetime.date.today().isoformat()
    for pid in ids:
        d = details(pid)
        tags = {}
        for t in d.get('tag_list') or []:
            tags.setdefault(t['tag_dimension_id'], t['tag_name'])
        pdf = next(x for x in d['ti_items'] if x.get('ti_format') == 'pdf')
        src = download_dir / f'{pid}.pdf'
        if src.stat().st_size != int(pdf['ti_size']) or not md5_ok(src, pdf['ti_md5']):
            sys.exit(f'does not match the platform file: {src}')
        pages = pdf_page_count(src, pdf)
        stage, subject, edition = tags['zxxxd'], tags['zxxxk'], tags['zxxbb']
        if stage in ('初中（五•四学制）', '初中（五·四学制）') and edition == '沪教版':
            stage, edition = '初中', '沪教版（五四学制）'
        grade, volume = GRADES.index(tags['zxxnj'][0]) + 1, tags['zxxcc']
        path = f"{stage}/{subject}/{edition}/{subject}{tags['zxxnj']}{volume}·{edition}.pdf"
        dest = REPO / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        size = src.stat().st_size
        asset = f"{STAGES[stage]}-{SUBJECT_SLUG[subject]}-{EDITION_SLUG[edition]}-g{grade}-{VOLUME_SLUG[volume]}.pdf"
        if size <= SPLIT_AT:
            shutil.copyfile(src, dest)
        else:
            shutil.copyfile(src, release_dir / asset)
            with open(src, 'rb') as f:
                for i in range(1, -(-size // PART_SIZE) + 1):
                    dest.with_name(f'{dest.name}.part{i}').write_bytes(f.read(PART_SIZE))
        row = {'path': path, 'stage': stage, 'subject': subject, 'grade': grade, 'volume': volume,
               'edition': edition, 'status_key': 'new' if REVISED in d['title'] else 'current',
               'pages': pages, 'bytes': size, 'sha256': sha256_of(src), 'platform_md5': pdf['ti_md5'],
               'platform_url': PAGE.format(pid), 'source': '国家中小学智慧教育平台', 'asset': asset, 'added': today}
        extras = [e for e in extras if e['path'] != path] + [row]
        print('added', path, pages, 'pages')
    EXTRA.write_text(json.dumps(extras, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
