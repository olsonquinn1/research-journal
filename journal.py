#!/usr/bin/env python3
"""Local-only journal validation, derived Markdown and disposable SQLite indexing."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sqlite3
import tempfile
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
SCHEMA = json.loads((ROOT / 'schema/journal.schema.json').read_text())
SECTIONS = ('activities', 'decisions', 'outcomes', 'open_threads')


def timestamp(value):
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})', value):
        raise ValueError('expected RFC3339 timestamp with explicit offset')
    return datetime.fromisoformat(value.replace('Z', '+00:00'))


def check_schema(value, schema, path='$'):
    """Validate the deliberately small keyword subset used by our bundled schema.

    This is not a general-purpose JSON Schema implementation.
    """
    def fail(message):
        raise ValueError(f'{path}: {message}')
    types = schema.get('type', [])
    types = [types] if isinstance(types, str) else types
    matches = {'object': isinstance(value, dict), 'array': isinstance(value, list),
               'string': isinstance(value, str), 'null': value is None,
               'integer': type(value) is int, 'boolean': type(value) is bool}
    if types and not any(matches[t] for t in types):
        fail(f'expected {types}')
    if 'const' in schema and value != schema['const']:
        fail('unexpected constant')
    if 'enum' in schema and value not in schema['enum']:
        fail('unknown enum value')
    if isinstance(value, dict):
        missing = set(schema.get('required', [])) - value.keys()
        extra = value.keys() - schema.get('properties', {}).keys()
        if missing:
            fail(f'missing fields: {sorted(missing)}')
        if extra and schema.get('additionalProperties') is False:
            fail(f'unknown fields: {sorted(extra)}')
        for key, sub in schema.get('properties', {}).items():
            if key in value:
                check_schema(value[key], sub, f'{path}.{key}')
    if isinstance(value, list):
        if len(value) < schema.get('minItems', 0):
            fail('too few items')
        if schema.get('uniqueItems') and len({json.dumps(x, sort_keys=True) for x in value}) != len(value):
            fail('duplicate items')
        for i, item in enumerate(value):
            check_schema(item, schema.get('items', {}), f'{path}[{i}]')
    if isinstance(value, str):
        if len(value) < schema.get('minLength', 0) or not value.strip():
            fail('empty string')
        if 'pattern' in schema and not re.search(schema['pattern'], value):
            fail('invalid pattern')
        try:
            if schema.get('format') == 'date':
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                    raise ValueError('expected YYYY-MM-DD')
                date.fromisoformat(value)
            if schema.get('format') == 'date-time':
                timestamp(value)
            if schema.get('format') == 'uri':
                parsed = urlsplit(value)
                if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or any(c.isspace() for c in value):
                    raise ValueError('expected HTTPS source URL without credentials')
        except ValueError as exc:
            fail(str(exc))
    if type(value) is int and value < schema.get('minimum', value):
        fail('below minimum')


def validate(record):
    check_schema(record, SCHEMA)
    if record['id'] != 'journal:' + record['date']:
        raise ValueError('record ID must be journal:YYYY-MM-DD')
    claims = [c for section in SECTIONS for c in record[section]]
    sources = {s['id'] for s in record['sources']}
    ids = [record['id']] + [s['id'] for s in record['sources']] + [c['id'] for c in claims]
    if len(ids) != len(set(ids)):
        raise ValueError('IDs must be unique within a record')
    def source_refs(refs):
        if not set(refs) <= sources:
            raise ValueError('dangling source reference')
    source_refs(record['work_style']['source_ids'])
    if not record['work_style']['source_ids']:
        raise ValueError('interpretation requires source evidence')
    for source in record['sources']:
        if any(source[k] is None for k in ('url', 'chat_id', 'message_id')) and not source['locator_limitation']:
            raise ValueError('missing exact source locators require an explicit limitation')
        if not record['synthetic'] and source['url'] and urlsplit(source['url']).hostname.endswith('.invalid'):
            raise ValueError('synthetic URLs cannot be real evidence')
    updated = timestamp(record['last_updated'])
    if updated.astimezone(ZoneInfo(record['timezone'])).date() < date.fromisoformat(record['date']):
        raise ValueError('last_updated precedes journal date')
    for claim in claims:
        source_refs(claim['source_ids'])
        source_refs(claim['authority']['source_ids'])
        if claim['authority']['status'] in ('explicitly_authorized', 'denied', 'requested') and not claim['authority']['source_ids']:
            raise ValueError('authority assertion requires source evidence')
        if claim['evidence_class'] == 'independently_verified' and not claim['verification_note']:
            raise ValueError('independent verification requires method/result note')
        if claim['occurred_at'] is None:
            if not claim['timestamp_limitation']:
                raise ValueError('unknown event time requires explicit limitation')
        else:
            occurred = timestamp(claim['occurred_at'])
            if occurred.astimezone(ZoneInfo(record['timezone'])).date().isoformat() != record['date']:
                raise ValueError('claim belongs to a different New York local date')
            if occurred > updated:
                raise ValueError('claim occurs after last_updated')
        if not set(claim['project_tags']) <= set(record['project_tags']):
            raise ValueError('claim project tags missing from record')
    revisions = record['revisions']
    if [r['number'] for r in revisions] != list(range(1, record['revision'] + 1)):
        raise ValueError('revision numbers must be contiguous and end at revision')
    times = [timestamp(r['updated_at']) for r in revisions]
    if times != sorted(times) or times[-1] != updated:
        raise ValueError('revision timestamps must be ordered and end at last_updated')
    return record


def load_records(paths, allow_synthetic=False):
    records = []
    for path in paths:
        record = validate(json.loads(path.read_text(encoding='utf-8')))
        if path.stem != record['date']:
            raise ValueError(f'{path}: filename must equal date')
        if record['synthetic'] and not allow_synthetic:
            raise ValueError('synthetic record excluded; use --allow-synthetic for fixtures only')
        records.append(record)
    if len({r['date'] for r in records}) != len(records):
        raise ValueError('multiple records for one local date')
    # Claims and sources may recur on later days, retaining their identity.
    return records


def summary(record):
    def safe(value):
        return html.escape(value).replace('\n', ' ').replace('\r', ' ')
    lines = [f"# {record['date']} — research journal", '',
             '**SYNTHETIC FIXTURE — NOT USER HISTORY**' if record['synthetic'] else 'Derived from the adjacent JSON record.', '',
             f"Status: {record['status']} · Revision: {record['revision']} · Timezone: {record['timezone']}",
             f"Updated: {record['last_updated']}", '',
             '**Work style (interpretation):** ' + safe(record['work_style']['description'])]
    for section in SECTIONS:
        lines += ['', '## ' + section.replace('_', ' ').title(), '']
        lines += [f"- {safe(c['text'])} (stage: {c['stage']}; evidence: {c['evidence_class']}; authority: {c['authority']['status']}; sources: {', '.join(c['source_ids'])})" for c in record[section]] or ['None recorded in supplied evidence.']
    lines += ['', '## Sources', '']
    for source in record['sources']:
        lines += [f"- {source['id']}: {safe(source['chat_title'])}; chat: {safe(source['chat_id'] or 'unavailable')}; message: {safe(source['message_id'] or 'unavailable')}; URL: {safe(source['url'] or 'unavailable')}."]
        if source['locator_limitation']:
            lines += ['  Limitation: ' + safe(source['locator_limitation'])]
    lines += ['', '## Coverage', '', safe(record['coverage']['scope'])]
    lines += ['- ' + safe(x) for x in record['coverage']['limitations']]
    return '\n'.join(lines) + '\n'


def build_index(records, destination):
    """Build from validated inputs, then atomically replace disposable output."""
    for record in records:
        validate(record)
    if len({r['date'] for r in records}) != len(records):
        raise ValueError('duplicate dates')
    if destination.suffix != '.sqlite':
        raise ValueError('disposable index must have .sqlite extension')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, suffix='.sqlite', delete=False) as f:
        temporary = Path(f.name)
    try:
        with sqlite3.connect(temporary) as db:
            db.executescript('''
                CREATE TABLE days (id TEXT PRIMARY KEY, date TEXT UNIQUE, status TEXT, revision INTEGER, record_json TEXT);
                CREATE TABLE claims (day_id TEXT, id TEXT, section TEXT, text TEXT, stage TEXT, evidence_class TEXT, authority_status TEXT, PRIMARY KEY(day_id,id));
                CREATE TABLE sources (day_id TEXT, id TEXT, chat_title TEXT, chat_id TEXT, message_id TEXT, url TEXT, PRIMARY KEY(day_id,id));
                CREATE TABLE edges (day_id TEXT, from_id TEXT, relation TEXT, to_id TEXT);
                CREATE TABLE tags (day_id TEXT, entity_id TEXT, tag TEXT);
            ''')
            for r in records:
                day = r['id']
                db.execute('INSERT INTO days VALUES (?,?,?,?,?)', (day,r['date'],r['status'],r['revision'],json.dumps(r,sort_keys=True)))
                for tag in r['project_tags']:
                    db.execute('INSERT INTO tags VALUES (?,?,?)', (day,day,tag))
                for s in r['sources']:
                    db.execute('INSERT INTO sources VALUES (?,?,?,?,?,?)',(day,s['id'],s['chat_title'],s['chat_id'],s['message_id'],s['url']))
                for section in SECTIONS:
                    for c in r[section]:
                        db.execute('INSERT INTO claims VALUES (?,?,?,?,?,?,?)',(day,c['id'],section,c['text'],c['stage'],c['evidence_class'],c['authority']['status']))
                        for relation, targets in [('evidence',c['source_ids']),('authority',c['authority']['source_ids']),('related',c['related_ids'])]:
                            db.executemany('INSERT INTO edges VALUES (?,?,?,?)', [(day,c['id'],relation,target) for target in targets])
                        db.executemany('INSERT INTO tags VALUES (?,?,?)',[(day,c['id'],tag) for tag in c['project_tags']])
        db.close()
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['validate','summarize','index'])
    parser.add_argument('paths', nargs='*', type=Path)
    parser.add_argument('--allow-synthetic', action='store_true')
    parser.add_argument('--output', type=Path, default=ROOT / '.cache/journal.sqlite')
    args = parser.parse_args()
    paths = args.paths or sorted((ROOT / 'entries').glob('*.json'))
    try:
        records = load_records(paths, args.allow_synthetic)
        if args.command == 'summarize':
            for path, record in zip(paths, records):
                path.with_suffix('.md').write_text(summary(record), encoding='utf-8')
        elif args.command == 'index':
            build_index(records, args.output)
        print(f'{args.command}: {len(records)} record(s) OK')
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f'error: {exc}\n')


if __name__ == '__main__':
    main()
