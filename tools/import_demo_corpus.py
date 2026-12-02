"""Import the private 20-lecture corpus into the local demo, without duplicates."""
import argparse
import hashlib
import json
from pathlib import Path

from slidemate.app.auth import Accounts
from slidemate.app.config import WEB_ROOT
from slidemate.app.teaching import Teaching


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--data-dir', type=Path, default=Path.home() / '.local/share/slidemate-demo')
    args = parser.parse_args()
    rows = json.loads(args.manifest.read_text())['lectures']
    if len(rows) != 20 or len({r['lecture_id'] for r in rows}) != 20:
        raise ValueError('Expected 20 unique lectures')
    for row in rows:
        if hashlib.sha256(Path(row['source_pdf_path']).read_bytes()).hexdigest() != row['source_sha256']:
            raise ValueError('Source hash mismatch: ' + row['lecture_id'])
    accounts = Accounts(args.data_dir / 'accounts.sqlite3')
    teaching = Teaching(accounts, WEB_ROOT)
    for row in rows:
        course = 'corpus-' + row['lecture_id']
        title = Path(row['source_filename']).stem.replace('_', ' ')
        with accounts.connect() as db:
            item = dict(id=course, title=title, zh='', category='Other', color='green', icon='matrix', description='Original lecture slides', code='', term='')
            db.execute('INSERT OR IGNORE INTO teaching_courses VALUES (?,?)', (course, json.dumps(item)))
            db.execute('INSERT OR IGNORE INTO course_owners VALUES (?,?)', ('202400000', course))
            if db.execute('SELECT 1 FROM teaching_lectures WHERE course=?', (course,)).fetchone():
                print('Already imported:', title, flush=True)
                continue
        result = teaching.upload('202400000', course, row['source_filename'], Path(row['source_pdf_path']).read_bytes())
        with accounts.connect() as db:
            db.execute("UPDATE teaching_lectures SET status='published' WHERE course=? AND id=?", (course, result['id']))
        print('Imported:', title, flush=True)


if __name__ == '__main__':
    main()
