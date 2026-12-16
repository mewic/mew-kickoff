"""Install only explicitly selected Pro links, with ownership and rollback."""
import argparse
import json
import os
from pathlib import Path
import sys


CLIENTS = {
    'codex': ('.agents/skills', '.codex/agents', '.toml'),
    'antigravity': ('.gemini/config/skills', '.gemini/config/agents', '.md'),
    'grok': ('.grok/skills', '.grok/agents', '.md'),
    'cursor': ('.cursor/skills', '.cursor/agents', '.md'),
    'claude': ('.claude/skills', '.claude/agents', '.md'),
}
ROLES = ('worker', 'worker-heavy', 'worker-mech', 'reviewer', 'reviewer-heavy', 'critic')
MARKER = '.mew-kickoff-pro-install.json'


def entries(home, client, repo):
    skills, agents, suffix = CLIENTS[client]
    result = {home / skills / 'mew-kickoff-pro': repo / 'skills/mew-kickoff-pro'}
    for role in ROLES:
        name = 'mew-pro-' + role + suffix
        result[home / agents / name] = repo / 'agents/pro' / client / name
    return result


def ancestors(home, path):
    while path != home:
        if not path.is_relative_to(home):
            raise ValueError(f'destination escapes selected home: {path}')
        yield path
        path = path.parent


def require_plain_directory(path):
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f'foreign or unsafe directory: {path}')


def client_directories(home, clients):
    return {str(parent) for client in clients for dest in entries(home, client, home)
            for parent in ancestors(home, dest.parent)}


def read_manifest(marker, home):
    if marker.is_symlink() or (marker.exists() and not marker.is_file()):
        raise ValueError(f'foreign install record: {marker}')
    if not marker.exists():
        return {'version': 1, 'clients': {}, 'created_dirs': []}
    try:
        data = json.loads(marker.read_text())
        if set(data) != {'version', 'clients', 'created_dirs'} or data['version'] != 1:
            raise ValueError('invalid install record shape')
        if not isinstance(data['clients'], dict) or not isinstance(data['created_dirs'], list):
            raise ValueError('invalid install record values')
        if any(client not in CLIENTS or not isinstance(root, str) or
               not Path(root).is_absolute() for client, root in data['clients'].items()):
            raise ValueError('invalid recorded client or root')
        allowed_dirs = client_directories(home, CLIENTS)
        if any(not isinstance(path, str) or path not in allowed_dirs
               for path in data['created_dirs']):
            raise ValueError('invalid recorded directory')
        return data
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise ValueError(f'invalid install record: {error}') from error


def preflight(home, repo, selected, remove):
    require_plain_directory(home)
    if not home.is_dir():
        raise ValueError(f'home does not exist: {home}')
    marker = home / MARKER
    data = read_manifest(marker, home)
    old = {}
    for client, root in data['clients'].items():
        for dest, source in entries(home, client, Path(root)).items():
            if dest in old:
                raise ValueError(f'duplicate owned destination: {dest}')
            old[dest] = source
    wanted = {}
    if not remove:
        if repo.is_symlink() or not repo.is_dir():
            raise ValueError(f'invalid source root: {repo}')
        for client in selected:
            for dest, source in entries(home, client, repo).items():
                if source.is_symlink() or not source.exists() or not source.is_relative_to(repo):
                    raise ValueError(f'missing or unsafe Pro source: {source}')
                if any(parent.is_symlink() for parent in ancestors(repo, source.parent)) or \
                        not source.resolve().is_relative_to(repo.resolve()):
                    raise ValueError(f'Pro source escapes checkout: {source}')
                if dest.name == 'mew-kickoff-pro' and not (source / 'SKILL.md').is_file():
                    raise ValueError(f'missing Pro skill: {source}')
                if dest.name != 'mew-kickoff-pro' and not source.is_file():
                    raise ValueError(f'missing Pro role: {source}')
                wanted[dest] = source
    for dest in set(old) | set(wanted):
        for parent in ancestors(home, dest.parent):
            require_plain_directory(parent)
        if dest in old:
            if not dest.is_symlink() or os.readlink(dest) != str(old[dest]):
                raise ValueError(f'owned entry changed or missing: {dest}')
        elif dest.is_symlink() or dest.exists():
            raise ValueError(f'foreign Pro entry: {dest}')
    for dirname in data['created_dirs']:
        require_plain_directory(Path(dirname))
    return data, old, wanted


def transact(home, repo, selected, remove):
    data, old, wanted = preflight(home, repo, selected, remove)
    new_clients = dict(data['clients'])
    for client in selected:
        if remove:
            new_clients.pop(client, None)
        else:
            new_clients[client] = str(repo)
    changes = {}
    for client in selected:
        for dest in entries(home, client, repo):
            target = None if remove else wanted[dest]
            if (dest in old and target == old[dest]) or (remove and dest not in old):
                continue
            changes[dest] = target
    # A later, unrelated uninstall must never reclaim a retired path.
    active = client_directories(home, new_clients)
    owned = set(data['created_dirs']) & client_directories(home, data['clients'])
    retired = owned - active
    created_dirs = sorted(owned & active)
    newly_created = []
    completed = []
    marker = home / MARKER
    temp_marker = home / (MARKER + '.tmp')
    if temp_marker.is_symlink() or temp_marker.exists():
        raise ValueError(f'foreign temporary install record: {temp_marker}')
    staged_links = {dest: dest.with_name(dest.name + '.mew-pro-tmp')
                    for dest, target in changes.items() if target is not None}
    for staged in staged_links.values():
        if staged.is_symlink() or staged.exists():
            raise ValueError(f'foreign temporary Pro entry: {staged}')
    marker_staged = False
    try:
        for dest, target in changes.items():
            if target is not None:
                for parent in reversed(list(ancestors(home, dest.parent))):
                    if not parent.exists():
                        parent.mkdir()
                        newly_created.append(parent)
                        created_dirs.append(str(parent))
                staged = staged_links[dest]
                staged.symlink_to(target, target_is_directory=dest.name == 'mew-kickoff-pro')
                try:
                    os.replace(staged, dest)
                finally:
                    if staged.is_symlink():
                        staged.unlink()
            else:
                dest.unlink()
            completed.append(dest)
            # Fault injection is used only by the disposable-home regression check.
            fault = os.environ.get('MEW_PRO_TEST_FAIL_AFTER')
            if fault and len(completed) >= int(fault):
                raise RuntimeError('injected installer failure')
        if new_clients:
            next_data = {'version': 1, 'clients': new_clients,
                         'created_dirs': sorted(set(created_dirs))}
            with temp_marker.open('x') as stream:
                marker_staged = True
                os.fchmod(stream.fileno(), 0o600)
                json.dump(next_data, stream, indent=2, sort_keys=True)
                stream.write('\n')
            os.replace(temp_marker, marker)
        elif marker.exists():
            marker.unlink()
        if remove:
            for dirname in sorted((Path(d) for d in retired), key=lambda p: len(p.parts), reverse=True):
                try:
                    dirname.rmdir()
                except OSError:
                    pass  # Another client or a user now uses this directory.
    except Exception:
        if marker_staged and temp_marker.exists():
            temp_marker.unlink()
        for dest in reversed(completed):
            if dest.is_symlink():
                dest.unlink()
            if dest in old:
                dest.symlink_to(old[dest], target_is_directory=dest.name == 'mew-kickoff-pro')
        for dirname in reversed(newly_created):
            dirname.rmdir()
        raise
    return len(changes)


def main():
    parser = argparse.ArgumentParser(description='Install selected Mew Kickoff Pro clients privately')
    parser.add_argument('--home', required=True, help='explicit client home')
    parser.add_argument('--clients', required=True, help='comma-separated: ' + ','.join(CLIENTS))
    parser.add_argument('--repo', default=str(Path(__file__).resolve().parents[1]),
                        help='source checkout for an owned update')
    parser.add_argument('--remove', action='store_true', help='remove verified Pro-owned entries')
    args = parser.parse_args()
    selected = args.clients.split(',')
    if not selected or any(client not in CLIENTS for client in selected) or len(set(selected)) != len(selected):
        parser.error('select one or more distinct supported clients')
    home = Path(args.home).absolute()
    repo = Path(args.repo).absolute()
    try:
        count = transact(home, repo, selected, args.remove)
    except (ValueError, OSError, RuntimeError) as error:
        print(f'install-pro: {error}', file=sys.stderr)
        return 1
    print(f'{"Removed" if args.remove else "Installed"} {count} Pro links for {", ".join(selected)} in {home}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
