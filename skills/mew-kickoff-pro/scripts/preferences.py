"""Local, optional presentation preferences shared by Pro clients in one OS home."""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile

FILE = Path.home() / '.mew-kickoff-pro-preferences.json'
OPTIONS = {'detail': ('brief', 'standard', 'detailed'), 'questions': ('single', 'grouped')}


def validate(data):
    if not isinstance(data, dict) or data.keys() - {'name', 'language', *OPTIONS}:
        raise ValueError('unexpected preference fields')
    for key, value in data.items():
        if not isinstance(value, str) or not value.strip() or len(value) > 64 or not value.isprintable():
            raise ValueError('invalid preference value')
        if key in OPTIONS and value not in OPTIONS[key]:
            raise ValueError('invalid choice for ' + key)
        if key == 'language' and not re.fullmatch(r'[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8}){0,2}', value):
            raise ValueError('use a language code such as th or en')
    return data


def load():
    if FILE.is_symlink() or (FILE.exists() and not FILE.is_file()):
        raise ValueError('expected a regular preferences file')
    if not FILE.exists():
        return {}
    if FILE.stat().st_size > 4096:
        raise ValueError('oversized preferences file')
    return validate(json.loads(FILE.read_text(encoding='utf-8')))


def save(data):
    stream = tempfile.NamedTemporaryFile(dir=FILE.parent, delete=False, mode='w', encoding='utf-8')
    try:
        with stream:
            json.dump(data, stream, ensure_ascii=False)
        os.replace(stream.name, FILE)
    finally:
        Path(stream.name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('show')
    commands.add_parser('clear')
    edit = commands.add_parser('set', allow_abbrev=False)
    edit.add_argument('--name')
    edit.add_argument('--language')
    for field, choices in OPTIONS.items():
        edit.add_argument('--' + field, choices=choices)
    args = vars(parser.parse_args())
    action = args.pop('action')
    try:
        data = load()
        if action == 'set':
            changes = {k: v for k, v in args.items() if v is not None}
            if not changes:
                parser.error('choose at least one preference')
            data.update(validate(changes))
            save(data)
        elif action == 'clear':
            FILE.unlink(missing_ok=True)
            data = {}
        print(json.dumps(data, ensure_ascii=False))
    except (ValueError, OSError) as error:
        parser.exit(1, f'preferences unchanged: {error}\n')


if __name__ == '__main__':
    main()
