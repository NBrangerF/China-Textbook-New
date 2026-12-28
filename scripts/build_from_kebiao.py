#!/usr/bin/env python3
"""Build this repository from a kebiao.org textbook library generation (maintainers only).

Usage:
  python3 scripts/build_from_kebiao.py <asset_manifest.jsonl> <library_root> <release_dir>
  python3 scripts/build_from_kebiao.py --from-catalog
  python3 scripts/build_from_kebiao.py --index-only

Copies each book into 学段/学科/版本/, splits files over SPLIT_AT bytes into parts
(the whole file goes to <release_dir> for the GitHub Release), and writes
catalog.json, SHA256SUMS.txt, .gitignore, README.md and a README.md in every
folder under 小学/ and 初中/ (those are generated too: edit the templates in scripts/).

Books in extra_books.json (other editions readers asked for, added with
scripts/add_platform_books.py) are kept as they are, each edition on its own row.
--from-catalog rewrites the index files from catalog.json and extra_books.json
alone, for when the kebiao library is not at hand.
--index-only rewrites only the READMEs from catalog.json as it stands (no PDFs
needed), for a change to the templates or to how the pages are laid out.
"""
import hashlib
import json
import posixpath
import re
import shutil
import sys
import unicodedata
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
GITHUB = 'https://github.com/NBrangerF/China-Textbook-New'
KEBIAO = 'https://www.kebiao.org'
RELEASE_TAG = 'big-files'
SPLIT_AT = 95_000_000          # GitHub rejects files over 100 MiB
PART_SIZE = 90 * 1024 * 1024
CONTENT_DIRS = ['小学', '初中']
EXTRA = REPO / 'extra_books.json'
BOOK_FILE = re.compile(r'\.pdf(\.part\d+)?$')

STAGES = {'primary': '小学', 'junior': '初中'}
GRADES = '一二三四五六七八九'
STAGE_LABEL = {'小学': '一至六年级', '初中': '七至九年级'}
SUBJECT_ORDER = ['语文', '数学', '英语', '道德与法治', '科学', '历史', '地理', '地理图册',
                 '物理', '化学', '生物学', '体育与健康', '音乐', '美术']
VOLUME_ORDER = {'上册': 0, '下册': 1, '全一册': 2}
VOLUME_SLUG = {'上册': '1', '下册': '2', '全一册': '0'}
VOLUME_SHORT = {'上册': '上', '下册': '下', '全一册': '全一册'}
STATUS = {
    'new': '2022 课标修订版',
    'current': '现行版（平台尚未发布修订版）',
    'atlas': '现行版（配套图册，平台不提供）',
}
MARK = {'new': '✅', 'current': '⏳', 'atlas': '⏳'}


def nfc(s):
    return unicodedata.normalize('NFC', str(s))


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(8 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def status_of(row):
    if row['revision_status'] == 'current_2022_revision':
        return 'new'
    return 'atlas' if row['resource_type'] == 'student_companion' else 'current'


def source_of(row):
    if row.get('source_kind') == 'local_platform_pdf':
        return '国家中小学智慧教育平台'
    return 'TapXWorld/ChinaTextbook（平台尚无新版时沿用）'


def kebiao_editions():
    """Edition ids that have a book page on kebiao.org right now."""
    ids, offset = set(), 0
    while True:
        with urllib.request.urlopen(f'{KEBIAO}/api/v1/textbooks?limit=200&offset={offset}', timeout=60) as r:
            body = json.load(r)
        ids.update(item['edition_id'] for item in body['data'])
        offset += len(body['data'])
        if not body['data'] or offset >= body['meta']['total']:
            return ids


def load_books(manifest, live):
    books = []
    for line in open(manifest, encoding='utf-8'):
        row = json.loads(line)
        # Only official books; skip unofficial early copies of future terms.
        if row['revision_status'].startswith('future_candidate'):
            continue
        stage = STAGES[row['stage']]
        grade = f"{GRADES[row['grade'] - 1]}年级"
        edition = row['edition_name']
        name = f"{row['subject']}{grade}{row['volume']}·{edition}.pdf"
        books.append({
            'path': f"{stage}/{row['subject']}/{edition}/{name}",
            'stage': stage,
            'subject': row['subject'],
            'grade': row['grade'],
            'volume': row['volume'],
            'edition': edition,
            'status': STATUS[status_of(row)],
            'pages': row['pages'],
            'bytes': row['bytes'],
            'sha256': row['sha256'],
            'platform_md5': row.get('source_md5'),
            'platform_url': row.get('source_url'),
            'kebiao_url': f"{KEBIAO}/textbooks/{row['edition_id']}" if row['edition_id'] in live else None,
            'source': source_of(row),
            '_status_key': status_of(row),
            '_object': row['object_path'],
            '_asset': f"{row['stage']}-{row['subject_slug']}-g{row['grade']}-{VOLUME_SLUG[row['volume']]}.pdf",
            '_group': row['subject'],
        })
    return books


def load_extras():
    """Books outside the kebiao library; each edition gets its own row, e.g. 数学（苏教版）."""
    if not EXTRA.exists():
        return []
    books = []
    for row in json.loads(EXTRA.read_text(encoding='utf-8')):
        book = {k: v for k, v in row.items() if k not in ('status_key', 'asset', 'added')}
        label = row['edition'].replace('（五四学制）', '·五四学制')
        book.update(status=STATUS[row['status_key']], kebiao_url=None, _status_key=row['status_key'],
                    _object=None, _asset=row['asset'], _added=row['added'],
                    _group=f"{row['subject']}（{label}）")
        books.append(book)
    return books


def sort_books(books):
    rank = {s: i for i, s in enumerate(SUBJECT_ORDER)}
    books.sort(key=lambda b: (b['stage'] != '小学', rank.get(b['subject'], len(rank)), b['subject'],
                              b['_group'] != b['subject'], b['_group'], b['grade'], VOLUME_ORDER[b['volume']]))
    return books


def place(book, library_root, release_dir, verified):
    """Write the book (or its parts) into the repo; return the repo files it owns.

    `verified` maps path -> sha256 from the previous SHA256SUMS.txt, which is only
    written after every file was checked, so matching sizes there skip re-hashing.
    """
    dest = REPO / book['path']
    if book['_object'] is None:
        return place_extra(book, dest)
    src = Path(library_root) / book['_object']
    dest.parent.mkdir(parents=True, exist_ok=True)
    known = verified.get(nfc(book['path'])) == book['sha256']

    if book['bytes'] <= SPLIT_AT:
        if not (known and dest.exists() and dest.stat().st_size == book['bytes']):
            shutil.copyfile(src, dest)
            if sha256_of(dest) != book['sha256']:
                sys.exit(f'checksum mismatch after copy: {dest}')
        return [dest]

    whole = Path(release_dir) / book['_asset']
    count = -(-book['bytes'] // PART_SIZE)
    parts = [dest.with_name(f'{dest.name}.part{i}') for i in range(1, count + 1)]
    sizes_ok = (whole.exists() and whole.stat().st_size == book['bytes']
                and all(p.exists() for p in parts) and sum(p.stat().st_size for p in parts) == book['bytes'])
    if not (known and sizes_ok):
        shutil.copyfile(src, whole)
        if sha256_of(whole) != book['sha256']:
            sys.exit(f'checksum mismatch after copy: {whole}')
        with open(whole, 'rb') as f:
            for part in parts:
                part.write_bytes(f.read(PART_SIZE))
    book['parts'] = [str(p.relative_to(REPO)) for p in parts]
    book['download_url'] = f"{GITHUB}/releases/download/{RELEASE_TAG}/{book['_asset']}"
    book['release_asset'] = book['_asset']
    return parts


def place_extra(book, dest):
    """Extra books are already in the repo (add_platform_books.py put them there): check they are whole."""
    if book['bytes'] <= SPLIT_AT:
        if not dest.exists() or dest.stat().st_size != book['bytes']:
            sys.exit(f'extra book missing: {dest}')
        return [dest]
    count = -(-book['bytes'] // PART_SIZE)
    parts = [dest.with_name(f'{dest.name}.part{i}') for i in range(1, count + 1)]
    if not all(p.exists() for p in parts) or sum(p.stat().st_size for p in parts) != book['bytes']:
        sys.exit(f'extra book parts missing: {dest}')
    book['parts'] = [str(p.relative_to(REPO)) for p in parts]
    book['download_url'] = f"{GITHUB}/releases/download/{RELEASE_TAG}/{book['_asset']}"
    book['release_asset'] = book['_asset']
    return parts


def esc(path):
    """A repo path as a Markdown link target: GitHub takes Chinese as is, so only
    escape what would end or break the link (% first, so it is not escaped twice)."""
    for char, code in (('%', '%25'), (' ', '%20'), ('(', '%28'), (')', '%29'), ('#', '%23'), ('?', '%3F')):
        path = path.replace(char, code)
    return path


def rel(path, page_dir):
    """Link from the README in page_dir ('' = repo root) to a repo path."""
    return esc(posixpath.relpath(path, page_dir or '.'))


def href(book, page_dir):
    return book.get('download_url') or rel(book['path'], page_dir)


def groups_of(books, stage):
    out = []
    for b in books:
        if b['stage'] == stage and b['_group'] not in out:
            out.append(b['_group'])
    return out


def subjects_of(books, stage):
    return list(dict.fromkeys(b['subject'] for b in books if b['stage'] == stage))


def main_edition(group):
    editions = [b['edition'] for b in group]
    return max(dict.fromkeys(editions), key=editions.count)


def subject_index(books, page_dir, stages=('小学', '初中')):
    """One line per stage: each subject links to its folder page."""
    lines = []
    for stage in stages:
        links = ' · '.join(f"[{s}]({rel(f'{stage}/{s}', page_dir)})" for s in subjects_of(books, stage))
        lines.append(f'{stage}：{links}' if len(stages) > 1 else links)
    return '<br>\n'.join(lines)


def listed_grades(books, stages):
    # A six-year primary school and a four-year junior school can both have grade 6.
    return sorted({b['grade'] for b in books if b['stage'] in stages})


def grade_jump(books, stages=('小学', '初中')):
    grades = listed_grades(books, stages)
    return ' · '.join(f'[{GRADES[g - 1]}](#{GRADES[g - 1]}年级)' for g in grades)


def edition_label(edition):
    return edition.replace('（2022课标学生用书）', '')


def group_anchor(name):
    return '版本-' + re.sub(r'[（）、·， ]', '', name)


def version_index(books):
    rows = []
    for stage in CONTENT_DIRS:
        for subject in subjects_of(books, stage):
            sub = [b for b in books if b['stage'] == stage and b['subject'] == subject]
            names = groups_of(sub, stage)
            if len(names) > 1:
                links = []
                for name in names:
                    group = [b for b in sub if b['_group'] == name]
                    label = edition_label(main_edition(group))
                    links.append(f'[{label}]({stage}/{subject}/README.md#{group_anchor(name)})')
                rows.append(f"- **{stage}{subject}**　" + ' · '.join(links))
    return '\n'.join(rows)


def grade_tables(books, page_dir, stages=('小学', '初中'), level=3):
    # Standalone grade pages include one standards link per volume when available.
    marks = ({'new': '', 'current': '（现行）', 'atlas': '（图册）'} if level
             else {'new': '', 'current': '·现行', 'atlas': ''})
    separator = ' · ' if level else '<br>'
    out = []
    for g in listed_grades(books, stages):
        if level:
            out.append(f"{'#' * level} {GRADES[g - 1]}年级\n")
        out.extend(['| 学科与版本 | 册次 |' if level else '| 学科与版本 | 教材与课标 |', '|---|---|'])
        for stage in stages:
            for name in groups_of(books, stage):
                hit = sorted((b for b in books if b['stage'] == stage and b['_group'] == name and b['grade'] == g),
                             key=lambda b: VOLUME_ORDER[b['volume']])
                for edition in dict.fromkeys(b['edition'] for b in hit):
                    group = [b for b in hit if b['edition'] == edition]
                    subject = group[0]['subject']
                    target = rel(f"{stage}/{subject}/README.md", page_dir) + '#' + group_anchor(name)
                    label = f"{subject} · {edition_label(edition)}"
                    if not level:
                        label = label.replace('（', '<br>（', 1)
                    links = []
                    for b in group:
                        suffix = marks[b['_status_key']]
                        arrow = '↓ ' if b.get('download_url') else ''
                        link = f"[{arrow}{b['volume']}{suffix}]({href(b, page_dir)})"
                        if not level and b.get('kebiao_url'):
                            link += f"　[课标]({b['kebiao_url']}/standards)"
                        if len(hit) == 1 and b['volume'] != '全一册':
                            link += '（仅此册）' if level else '<br><sub>仅收此册</sub>'
                        links.append(link)
                    out.append(f"| [{label}]({target}) | {separator.join(links)} |")
        if level:
            out.extend(['', '[返回年级导航](#年级导航)', ''])
    return '\n'.join(out)


def short_source(book):
    return book['source'].split('（')[0]


def source_counts(books):
    sources = [short_source(b) for b in books]
    return '、'.join(f'{s} {sources.count(s)} 册' for s in dict.fromkeys(sources))


def book_row(book, main, page_dir):
    status = {'new': '2022 课标修订版', 'current': '现行版', 'atlas': '配套图册'}[book['_status_key']]
    info = f"{status} · {book['pages']} 页 · {book['bytes'] / 1e6:.0f} MB"
    if book.get('download_url'):
        info += ' · 整本下载'
    if book['edition'] != main:
        info += f"<br><sub>{book['edition']}</sub>"
    extra = []
    if book.get('kebiao_url'):
        extra.append(f"[课标对应]({book['kebiao_url']})")
    if short_source(book) != '国家中小学智慧教育平台':
        extra.append('来源 ' + short_source(book))
    if book.get('platform_url'):
        extra.append(f"[平台原页]({book['platform_url']})")
    if extra:
        info += '<br>' + ' · '.join(extra)
    name = f"{GRADES[book['grade'] - 1]}年级{book['volume']}"
    return f"| [{name}]({href(book, page_dir)}) | {info} |"


def book_table(group, page_dir):
    main = main_edition(group)
    rows = sorted(group, key=lambda b: (b['grade'], VOLUME_ORDER[b['volume']]))
    return '\n'.join(['| 册 | 状态 · 页数 · 大小 · 链接 |', '|---|---|'] + [book_row(b, main, page_dir) for b in rows])


def old_anchors(books):
    """The old README linked each subject as #小学语文 etc.; keep those links landing somewhere."""
    return '\n'.join(f'<a name="{stage}{name}"></a>' for stage in ('小学', '初中') for name in groups_of(books, stage))


def counts(books):
    count = {k: sum(1 for b in books if b['_status_key'] == k) for k in MARK}
    return {
        'TOTAL': len(books),
        'NEW': count['new'],
        'CURRENT': count['current'],
        'ATLAS': count['atlas'],
        'SIZE_GB': f"{sum(b['bytes'] for b in books) / 1e9:.1f}",
        'SPLIT_COUNT': sum(1 for b in books if b.get('parts')),
        'PLATFORM': sum(1 for b in books if b.get('platform_md5')),
        'LEGACY': sum(1 for b in books if not b.get('platform_md5')),
        'KEBIAO_COUNT': sum(1 for b in books if b.get('kebiao_url')),
        'NO_KEBIAO': sum(1 for b in books if not b.get('kebiao_url')),
    }


def fill(template, values):
    text = (REPO / 'scripts' / template).read_text(encoding='utf-8')
    for key, value in values.items():
        text = text.replace('{{' + key + '}}', str(value))
    if '{{' in text:
        sys.exit(f'unfilled placeholder in {template}')
    return text


def grade_grid(books):
    """Preserve grade anchors and keep the grades in natural reading order."""
    grades = listed_grades(books, CONTENT_DIRS)
    out = ['<table>']
    for n in (1, 4, 7):
        out.append('<tr>')
        if n == 1:
            out.append('<th rowspan="2" width="130" align="center"><a href="小学">小学</a></th>')
        if n == 7:
            out.append('<th width="130" align="center"><a href="初中">初中</a></th>')
        for g in range(n, n + 3):
            name = GRADES[g-1] + '年级'
            link = f'<a href="docs/grades/{g}.md">{name}</a>' if g in grades else '—'
            out.append(f'<td align="center" width="246"><a name="{name}"></a>{link}</td>')
        out.append('</tr>')
    return '\n'.join(out + ['</table>'])


def latest_changes(books, previous, snapshot):
    """Match the same edition, grade and volume. Metadata edits are not new books."""
    def key(b):
        return tuple(b[k] for k in ('stage', 'subject', 'edition', 'grade', 'volume'))

    old = {key(b): b for b in previous}
    added = [b for b in books if key(b) not in old]
    revised = [b for b in books if key(b) in old and old[key(b)]['status'] == STATUS['current']
               and b['status'] == STATUS['new']]
    if not added and not revised:
        return None
    return dict(date=snapshot, added=len(added), revised=len(revised),
                editions=sorted({b['edition'] for b in added + revised}))


def recent_note(books):
    # Before the first catalog rebuild the existing edition list supplies dated additions.
    change_file = REPO / 'docs' / 'latest-changes.json'
    if change_file.exists():
        change = json.loads(change_file.read_text(encoding='utf-8'))
    else:
        paths = {b['path'] for b in books}
        extras = [b for b in load_extras() if b['path'] in paths]
        if not extras:
            return ''
        date = max(b['_added'] for b in extras)
        change = latest_changes([b for b in extras if b['_added'] == date], [], date)
    actions = []
    if change['added']:
        actions.append(f"新增 {change['added']} 册")
    if change['revised']:
        actions.append(f"{change['revised']} 册换成修订版")
    labels = change['editions']
    editions = '、'.join(labels[:4]) + ('等' if len(labels) > 4 else '')
    return f"**{change['date']}**　{'，'.join(actions)} · {editions}"


def write_readme(books, snapshot):
    values = dict(counts(books), DATE=snapshot,
                  SUBJECT_INDEX=subject_index(books, ''),
                  GRADE_GRID=grade_grid(books), RECENT_NOTE=recent_note(books),
                  OLD_ANCHORS=old_anchors(books), VERSION_INDEX=version_index(books),
                  SOURCE_COUNTS=source_counts(books))
    (REPO / 'README.md').write_text(fill('README.template.md', values), encoding='utf-8')


def grade_pages(books, snapshot):
    pages = {}
    grades = listed_grades(books, CONTENT_DIRS)
    for g in grades:
        group = [b for b in books if b['grade'] == g]
        nav = ' · '.join(f'**{GRADES[n-1]}**' if n == g else f'[{GRADES[n-1]}]({n}.md)' for n in grades)
        notes = []
        if len({b['stage'] for b in group}) > 1:
            notes.append('含五四学制沪教版数学。')
        if any(b['_status_key'] == 'current' for b in group):
            notes.append('「现行」表示暂未收录修订版。')
        if any(b['_status_key'] == 'atlas' for b in group):
            notes.append('地理图册为配套资料。')
        notes.append('其余教材按 2022 年版课标修订。' if any(b['_status_key'] != 'new' for b in group) else '本页教材均按 2022 年版课标修订。')
        pages[f'docs/grades/{g}.md'] = fill('grade.template.md', dict(
            GRADE=GRADES[g-1], TOTAL=len(group), DATE=snapshot, NAV=nav, NOTES=''.join(notes),
            TABLE=grade_tables(group, 'docs/grades', level=0)))
    return pages


def link_note(sub):
    notes = []
    linked = sum(1 for b in sub if b.get('kebiao_url'))
    if linked:
        notes.append(f'{linked} 册可点「课标对应」在线翻书。')
    if any(b.get('platform_url') for b in sub):
        notes.append('「平台原页」指向国家中小学智慧教育平台。文件如取自其他网站，会另注来源。')
    if any(b['_status_key'] == 'current' for b in sub):
        notes.append('「现行版」表示整理时平台尚未提供对应修订版。')
    if any(b['_status_key'] == 'atlas' for b in sub):
        notes.append('配套图册由其他项目收录，国家平台未提供。')
    return ''.join(notes)


def folder_pages(books, snapshot):
    """{repo-relative README path: text} for every folder under 小学/ and 初中/."""
    pages = {}
    base = dict(counts(books), DATE=snapshot)
    for stage in ('小学', '初中'):
        sb = [b for b in books if b['stage'] == stage]
        pages[f'{stage}/README.md'] = fill('stage.template.md', dict(
            base, STAGE=stage, STAGE_GRADES=('六至九年级，含五四学制' if stage == '初中' and 6 in listed_grades(sb, (stage,)) else STAGE_LABEL[stage]),
            STAGE_TOTAL=len(sb),
            STAGE_KEBIAO=sum(1 for b in sb if b.get('kebiao_url')),
            SUBJECT_INDEX=subject_index(books, stage, stages=(stage,)),
            GRADE_JUMP=grade_jump(books, stages=(stage,)),
            GRADE_TABLES=grade_tables(books, stage, stages=(stage,), level=2)))

        for subject in subjects_of(books, stage):
            folder = f'{stage}/{subject}'
            group_names = [n for n in groups_of(books, stage) if n == subject or n.startswith(subject + '（')]
            sections = []
            jumps = []
            for name in group_names:
                group = [b for b in books if b['stage'] == stage and b['_group'] == name]
                title = f'{name} · {main_edition(group)}' if name == subject else name
                anchor = group_anchor(name)
                jumps.append(f'[{edition_label(main_edition(group))}](#{anchor})')
                sections.append(f'<a name="{anchor}"></a>\n\n## {title}\n\n{book_table(group, folder)}\n')
            sub = [b for b in books if b['stage'] == stage and b['subject'] == subject]
            pages[f'{folder}/README.md'] = fill('subject.template.md', dict(
                base, STAGE=stage, SUBJECT=subject, SUBJECT_TOTAL=len(sub),
                EDITION_JUMP=('**按版本找**　' + ' · '.join(jumps) + '\n\n' if len(jumps) > 1 else ''),
                LINK_NOTE=link_note(sub), SECTIONS='\n'.join(sections)))

        for folder in dict.fromkeys(posixpath.dirname(b['path']) for b in sb):
            eb = [b for b in books if posixpath.dirname(b['path']) == folder]
            linked = sum(1 for b in eb if b.get('kebiao_url'))
            lines = [f"# {stage}{eb[0]['subject']} · {eb[0]['edition']}", '',
                     f'这里有 {len(eb)} 本。点文件名打开，再点右上角的下载按钮。'
                     f'每本的页数、大小{"和课标对应" if linked else ""}，见[{eb[0]["subject"]}书单](..)。']
            if linked:
                lines += ['', f'{"这几本" if linked == len(eb) else f"其中 {linked} 本"}可以在 '
                              f'[kebiao.org](https://www.kebiao.org/textbooks) 在线翻原书，看每一课对应哪几条课标。']
            if any(b.get('parts') for b in eb):
                names = '、'.join(f"{GRADES[b['grade'] - 1]}年级{b['volume']}" for b in eb if b.get('parts'))
                lines += ['', f'{names}超过 95 MB，在这里拆成了 `.part1`、`.part2`…… '
                              f'[书单](..)里的链接下载的是整本，不用自己拼。']
            pages[f'{folder}/README.md'] = '\n'.join(lines) + '\n'
    return pages


def write_folder_readmes(books, snapshot):
    """Folder READMEs are the generator's: rewrite them all, remove ones for folders that left."""
    pages = folder_pages(books, snapshot)
    pages.update(grade_pages(books, snapshot))
    for d in CONTENT_DIRS:
        for p in (REPO / d).rglob('README.md'):
            if nfc(p.relative_to(REPO)) not in {nfc(k) for k in pages}:
                print('removing', p.relative_to(REPO))
                p.unlink()
    for path, text in pages.items():
        (REPO / path).parent.mkdir(parents=True, exist_ok=True)
        (REPO / path).write_text(text, encoding='utf-8')
    return [REPO / p for p in pages]


def from_catalog():
    """Rewrite the index files from catalog.json + extra_books.json (no library needed)."""
    catalog = json.loads((REPO / 'catalog.json').read_text(encoding='utf-8'))
    extras = load_extras()
    extra_paths = {b['path'] for b in extras}
    key_of = {v: k for k, v in STATUS.items()}
    books = []
    for b in catalog['books']:
        if b['path'] in extra_paths:
            continue
        books.append(dict(b, _status_key=key_of[b['status']], _group=b['subject']))
    for b in extras:
        place_extra(b, REPO / b['path'])
    snapshot = max([catalog['snapshot_date']] + [b['_added'] for b in extras])
    write_index(sort_books(books + extras), snapshot)


def index_only():
    """Rewrite README.md and the folder READMEs from catalog.json alone (no PDFs needed)."""
    catalog = json.loads((REPO / 'catalog.json').read_text(encoding='utf-8'))
    group_of = {b['path']: b['_group'] for b in load_extras()}
    key_of = {v: k for k, v in STATUS.items()}
    books = [dict(b, _status_key=key_of[b['status']], _group=group_of.get(b['path'], b['subject']))
             for b in catalog['books']]
    books = sort_books(books)
    write_readme(books, catalog['snapshot_date'])
    write_folder_readmes(books, catalog['snapshot_date'])
    print(f'{len(books)} books; READMEs rewritten')


def write_index(books, snapshot):
    catalog_file = REPO / 'catalog.json'
    if catalog_file.exists():
        previous = json.loads(catalog_file.read_text(encoding='utf-8'))['books']
        change = latest_changes(books, previous, snapshot)
        if change:
            change_file = REPO / 'docs' / 'latest-changes.json'
            change_file.parent.mkdir(exist_ok=True)
            change_file.write_text(json.dumps(change, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    public = [{k: v for k, v in b.items() if not k.startswith('_')} for b in books]
    (REPO / 'catalog.json').write_text(
        json.dumps({'snapshot_date': snapshot, 'books': public}, ensure_ascii=False, indent=1) + '\n',
        encoding='utf-8')
    (REPO / 'SHA256SUMS.txt').write_text(''.join(f"{b['sha256']}  {b['path']}\n" for b in books), encoding='utf-8')
    ignore = ['._*', '.DS_Store', '', '# Whole files rebuilt locally from parts (scripts/merge_parts.py)']
    ignore += ['/' + b['path'] for b in books if b.get('parts')]
    (REPO / '.gitignore').write_text('\n'.join(ignore) + '\n', encoding='utf-8')
    write_readme(books, snapshot)
    write_folder_readmes(books, snapshot)
    print(f"{len(books)} books; kebiao pages {sum(1 for b in books if b.get('kebiao_url'))}; "
          f"split {sum(1 for b in books if b.get('parts'))}")


def remove_stale_books(owned):
    """Remove books that left the library (e.g. replaced by a new printing): only
    PDFs and their parts, so the folder READMEs and anything else in these folders
    stay. Compare NFC forms: the drive may hand names back decomposed."""
    keep = {nfc(p) for p in owned}
    for d in CONTENT_DIRS:
        for p in (REPO / d).rglob('*'):
            if (p.is_file() and not p.name.startswith('._') and BOOK_FILE.search(p.name)
                    and nfc(p) not in keep):
                print('removing', p.relative_to(REPO))
                p.unlink()


def main():
    if sys.argv[1:] == ['--from-catalog']:
        return from_catalog()
    if sys.argv[1:] == ['--index-only']:
        return index_only()
    manifest, library_root, release_dir = sys.argv[1:4]
    Path(release_dir).mkdir(parents=True, exist_ok=True)
    extras = load_extras()
    books = sort_books(load_books(manifest, kebiao_editions()) + extras)

    verified = {}
    sums = REPO / 'SHA256SUMS.txt'
    if sums.exists():
        for line in sums.read_text(encoding='utf-8').splitlines():
            digest, path = line.split('  ', 1)
            verified[nfc(path)] = digest

    owned = set()
    for b in books:
        owned.update(place(b, library_root, release_dir, verified))

    remove_stale_books(owned)
    snapshot = max([json.loads(l)['ingested_at'][:10] for l in open(manifest, encoding='utf-8')]
                   + [b['_added'] for b in extras])
    write_index(books, snapshot)


if __name__ == '__main__':
    main()
