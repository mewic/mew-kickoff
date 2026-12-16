"""Project-local Pro execution ledger. It records evidence; it does not judge semantics."""
import argparse
import codecs
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import uuid

import approval


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_state(path):
    require(path.is_file() and not path.is_symlink() and stat.S_ISREG(path.stat().st_mode),
            'artifact must be a regular file')
    return dict(type='file', mode=stat.S_IMODE(path.stat().st_mode), sha256=sha(path.read_bytes()))


def git(project, *args):
    result = subprocess.run(['git', *args], cwd=project, capture_output=True)
    require(result.returncode == 0, 'git ' + ' '.join(args) + ': ' + result.stderr.decode(errors='replace'))
    return result.stdout


def safe_path(project, name, must_exist=True):
    require(isinstance(name, str) and name and not name.startswith('/') and '\\' not in name
            and ':' not in name and all(part not in ('', '.', '..') for part in name.split('/')),
            'require a safe project-relative path')
    path = project / name
    require(not path.is_symlink(), 'symlink evidence or artifact is not supported')
    resolved = path.resolve(strict=must_exist)
    require(resolved == path, 'path escapes project or crosses a link')
    return path


def parent_fd(project, path, create=False):
    """Open a project-relative directory without following any directory symlink."""
    parts = path.relative_to(project).parts
    fd = os.open(project, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def new_directory(project, path):
    fd = parent_fd(project, path.parent, create=True)
    try:
        os.mkdir(path.name, 0o700, dir_fd=fd)
    finally:
        os.close(fd)


def new_file(project, path, data, mode=0o600):
    fd = parent_fd(project, path.parent, create=True)
    try:
        output = os.open(path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         mode & 0o600, dir_fd=fd)
        try:
            with os.fdopen(output, 'wb', closefd=False) as stream:
                stream.write(data)
        finally:
            os.close(output)
    finally:
        os.close(fd)


def atomic_json(project, path, value):
    data = json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + '\n'
    fd = parent_fd(project, path.parent)
    name = '.' + path.name + '.' + uuid.uuid4().hex
    try:
        try:
            existing = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
            require(stat.S_ISREG(existing.st_mode), 'ledger destination is not a regular file')
        except FileNotFoundError:
            pass
        temp = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        try:
            with os.fdopen(temp, 'w', encoding='utf-8', closefd=False) as output:
                output.write(data)
            os.replace(name, path.name, src_dir_fd=fd, dst_dir_fd=fd)
        finally:
            os.close(temp)
            try:
                os.unlink(name, dir_fd=fd)
            except FileNotFoundError:
                pass
    finally:
        os.close(fd)


def artifacts(contract, run_rel):
    return [name.replace('$RUN/', run_rel + '/', 1) if name.startswith('$RUN/') else name
            for name in contract['artifacts']]


def git_state(project, paths):
    """Detect ordinary undeclared edits without storing unrelated names or reading file bodies."""
    if not paths:
        return None, {}  # Export-only runs never enumerate the project.
    staged = os.fsdecode(git(project, 'ls-files', '--stage', '-z')).split('\0')
    new = os.fsdecode(git(project, 'ls-files', '--others', '--exclude-standard', '-z')).split('\0')
    entries = [row.split('\t', 1) for row in staged if row]
    entries.extend((None, name) for name in new if name)
    other, approved = [], {}
    for index, name in entries:
        if name in paths:
            if index:
                require(index.endswith(' 0'), 'resolve index conflicts before execution')
                approved[name] = index
            continue
        if name.startswith('docs/plans/mew-kickoff-pro/'):
            continue
        try:
            info = (project / name).lstat()
            metadata = (info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        except FileNotFoundError:
            metadata = None
        other.append((index, name, metadata))
    return fingerprint(other), approved


def tree(project, ledger, accepting=False):
    outside, index = git_state(project, ledger['paths'])
    require(outside == ledger.setdefault('outside', outside),
            'undeclared project change; preserve work and inspect')
    if accepting:
        ledger['index'] = index
    require(index == ledger.setdefault('index', index), 'approved file staging changed')
    files = {}
    for name in set(ledger['paths'] + ledger['artifacts']):
        path = safe_path(project, name, must_exist=False)
        if path.exists():
            files[name] = file_state(path)
            if name in index:
                files[name]['index'] = index[name]
    return files


def fingerprint(files):
    return sha(json.dumps(files, sort_keys=True, separators=(',', ':')).encode())


def copy_snapshot(project, run, label, states):
    root = run / 'snapshots' / label
    new_directory(project, root)
    for name, state in states.items():
        if state is not None:
            source = safe_path(project, name)
            new_file(project, root / name, source.read_bytes(), state['mode'])


def verify_snapshot(project, run_rel, label, states):
    for name, state in states.items():
        if state is not None:
            saved = file_state(safe_path(project, run_rel + '/snapshots/' + label + '/' + name))
            require(saved['sha256'] == state['sha256'] and saved['mode'] == state['mode'] & 0o600,
                    'snapshot changed: ' + name)


def report_path(project, run_rel, name):
    require(name.startswith(run_rel + '/'), 'report must be a file in this run')
    path = safe_path(project, name)
    require(path.is_file(), 'report must be a file in this run')
    return path


def report_hash(project, run_rel, name):
    return sha(report_path(project, run_rel, name).read_bytes())


def run_files(project, run):
    result = set()
    for path in run.rglob('*'):
        require(not path.is_symlink(), 'symlink inside run is unsupported')
        if path.is_file():
            result.add(path.relative_to(project).as_posix())
        else:
            require(path.is_dir(), 'unsupported run entry')
    return result


def load(project, plan_id, run_id):
    require(approval.identifier(run_id), 'invalid run ID')
    run_rel = 'docs/plans/mew-kickoff-pro/reports/' + plan_id + '/' + run_id
    run = project / run_rel
    require(not run.is_symlink() and run.resolve().is_relative_to(project), 'run directory escapes project')
    path = run / 'ledger.json'
    require(path.is_file() and not path.is_symlink(), 'missing execution ledger')
    ledger = json.loads(path.read_text())
    require(ledger['schema'] == 5 and ledger['plan_id'] == plan_id and ledger['run_id'] == run_id
            and ledger['run_rel'] == run_rel, 'ledger identity mismatch')
    return run, ledger


def approval_check(project, plan, plan_id, session, run_id=None):
    original, contract, body, current = approval.read_plan(plan, project, plan_id)
    approval.apply('check', contract, current, session, run_id, None)
    return original, contract, body, current


def verify_identity(project, plan, plan_id, run_id, session, ledger, allow_verified):
    if allow_verified:
        _, contract, body, current_digest = approval.read_plan(plan, project, plan_id)
        require(contract['state'] in ('executing', 'verified')
                and contract['ready_digest'] == current_digest
                and contract['execution'] == dict(session=session, run_id=run_id),
                'verified run identity or approval mismatch')
    else:
        _, contract, body, _ = approval_check(project, plan, plan_id, session, run_id)
        require(contract['state'] == 'executing', 'execution is not active')
    require(ledger['revision'] == contract['revision'] and ledger['decision_digest'] == contract['ready_digest']
            and ledger['session'] == session and ledger['paths'] == contract['paths']
            and ledger['artifacts'] == artifacts(contract, ledger['run_rel'])
            and ledger['required_tasks'] == contract['tasks']
            and ledger['criteria'] == approval.criteria(body)
            and (ledger['base_head'] or not ledger['paths']), 'ledger differs from approved run')
    require(ledger.get('write_scope') != 'violation', 'write-scope violation recorded; stop this run')


def verify(project, plan, plan_id, run_id, session, ledger, allow_changes=False, allow_verified=False):
    verify_identity(project, plan, plan_id, run_id, session, ledger, allow_verified)
    current = tree(project, ledger, accepting=allow_changes)
    if not allow_changes:
        require(current == ledger['candidate'], 'stale ledger: current files differ; preserve dirty work and inspect')
    for item in ledger['tasks']:
        require(report_hash(project, ledger['run_rel'], item['report']) == item['report_hash'],
                'task report changed: ' + item['task'])
        verify_snapshot(project, ledger['run_rel'], item['task'], item['changed'])
    verify_snapshot(project, ledger['run_rel'], 'base', ledger['baseline'])
    require(sum(r['kind'] == 'artifact' and not r['passed'] for r in ledger['reviews']) < 3,
            'three unsuccessful critique rounds; stop incomplete')
    return current


def stop_scope(project, ledger, scope):
    # Persist a known violation even if the temporary file was removed or the report is replaced.
    ledger['write_scope'] = scope
    atomic_json(project, project / ledger['run_rel'] / 'ledger.json', ledger)
    raise ValueError('write-scope ' + scope + '; stop and inspect the run')


def check_report_scope(project, ledger, lines, position):
    declarations = [line.strip().lower() for line in lines if line.strip().lower().startswith('write-scope:')]
    if 'write-scope: violation' in declarations:
        stop_scope(project, ledger, 'violation')
    require(declarations == ['write-scope: clean'] and lines[position:position+1] == declarations,
            'report requires one write-scope: clean header after the identity fields')


def validate_gate(project, plan, plan_id, run_id, session, write_scope=None):
    run, ledger = load(project, plan_id, run_id)
    if write_scope in ('violation', 'unverified'):
        verify_identity(project, plan, plan_id, run_id, session, ledger, allow_verified=True)
        stop_scope(project, ledger, write_scope)
    verify(project, plan, plan_id, run_id, session, ledger, allow_verified=True)
    require(write_scope == 'clean' or ledger.get('write_scope') == 'clean',
            'final write-scope audit required before verification or delivery')
    accepted = {t['task'] for t in ledger['tasks']}
    require(set(ledger['required_tasks']) <= accepted and
            all(not d['task'] or d['task'] in accepted for d in ledger['dispatches']),
            'unfinished required task or correction')
    if ledger['paths']:
        staged = set(os.fsdecode(git(project, 'diff', '--cached', '--name-only', '--no-renames', '-z')).split('\0'))
        for name in staged.intersection(ledger['paths']):
            require((name in ledger['index']) == (name in ledger['candidate']) and
                    not git(project, '--literal-pathspecs', 'diff', '--name-only', '--', name),
                    'staged and working versions differ: ' + name)
    known = {ledger['run_rel'] + '/ledger.json'}
    known.update(item['report'] for item in ledger['tasks'])
    known.update(item['report'] for item in ledger['checks'] if item['report'])
    known.update(item['report'] for item in ledger['reviews'] if item['report'])
    known.update(item['archive'] for item in ledger['reviews'] if item['archive'])
    require(set(ledger['artifacts']) <= ledger['candidate'].keys(), 'missing required artifact')
    known.update(name for name in ledger['artifacts'] if name.startswith(ledger['run_rel'] + '/'))
    known.update(ledger['run_rel'] + '/snapshots/base/' + name for name in ledger['baseline'])
    known.update(ledger['run_rel'] + '/snapshots/' + item['task'] + '/' + name
                 for item in ledger['tasks'] for name, state in item['changed'].items() if state is not None)
    present = run_files(project, run)
    require(present == known, 'run files differ; unregistered=' + repr(sorted(present - known))
            + ' missing=' + repr(sorted(known - present)))
    candidate = fingerprint(ledger['candidate'])
    for criterion in ledger['criteria']:
        matching = [e for e in ledger['checks'] if e['criterion'] == criterion and e['candidate'] == candidate]
        require(matching and matching[-1]['passed'],
                'mandatory criterion lacks latest current passing evidence: ' + criterion)
    for item in ledger['checks']:
        if not item['report']:
            continue  # Interrupted attempts stay incomplete until a later passing check.
        require(report_hash(project, ledger['run_rel'], item['report']) == item['report_hash'],
                'check evidence changed: ' + item['criterion'])
    for item in ledger['reviews']:
        if not item['archive']:
            continue
        require(report_hash(project, ledger['run_rel'], item['archive']) == item['report_hash'],
                'review evidence changed: ' + item['kind'])
    latest_sources = {item['report']: item['report_hash'] for item in ledger['reviews'] if item['report']}
    for name, digest in latest_sources.items():
        require(report_hash(project, ledger['run_rel'], name) == digest,
                'latest review report changed without a recorded rerun: ' + name)
    risks = {item['risk'] for item in ledger['tasks']}
    required = [('task', item['task']) for item in ledger['tasks'] if item['risk'] in ('medium', 'high')]
    if ledger['artifacts']:
        required.append(('artifact', None))
    if risks.intersection(('medium', 'high')):
        required.append(('integrated', None))
    if 'high' in risks:
        required.append(('security', None))
    attempted = {(r['kind'], r['task']) for r in ledger['reviews'] if r['candidate'] == candidate}
    for kind, task in set(required) | attempted:
        matching = [r for r in ledger['reviews'] if r['kind'] == kind and r['task'] == task
                    and r['candidate'] == candidate]
        require(matching and matching[-1]['passed'],
                'missing latest current independent pass: ' + kind + ' ' + str(task))
    if write_scope == 'clean':
        ledger['write_scope'] = 'clean'
        atomic_json(project, run / 'ledger.json', ledger)
    return ledger


def head(project, paths):
    if not paths:
        return None
    require(git(project, 'rev-parse', '--show-toplevel').decode().strip() == str(project),
            'project files require the Git worktree root')
    return git(project, 'rev-parse', 'HEAD').decode().strip()


def initialize(project, plan, run_rel, args):
    original, contract, body, current = approval_check(project, plan, args.plan_id, args.session)
    require(contract['state'] == 'approved', 'init requires approved revision')
    criteria = approval.criteria(body)
    if args.criteria is not None:
        require(sorted(args.criteria.split(',')) == sorted(criteria), 'declare every mapped AC exactly once')
    require(args.budget is not None and args.reserve is not None and args.budget > args.reserve >= 0,
            'invalid bounded dispatch budget')
    paths = contract['paths']
    ledger = dict(schema=5, plan_id=args.plan_id, run_id=args.run_id, run_rel=run_rel,
                  revision=contract['revision'], decision_digest=current, session=args.session,
                  base_head=head(project, paths), paths=paths, artifacts=artifacts(contract, run_rel),
                  required_tasks=contract['tasks'], criteria=criteria,
                  budget=args.budget, reserve=args.reserve, dispatches=[], tasks=[], checks=[], reviews=[])
    run = project / run_rel
    new_directory(project, run)
    if any(name.startswith(run_rel + '/') for name in ledger['artifacts']):
        new_directory(project, run / 'exports')
    ledger['baseline'] = ledger['candidate'] = tree(project, ledger)
    copy_snapshot(project, run, 'base', ledger['baseline'])
    atomic_json(project, run / 'ledger.json', ledger)
    approval.apply('start', contract, current, args.session, args.run_id, None)
    approval.save(plan, original, contract, body)


def minimum_risk(ledger, task):
    original = re.sub(r'-fix[0-9]+$', '', task)
    require(original in ledger['required_tasks'], 'unknown task ID')
    if original != task:
        require(any(item['task'] == original for item in ledger['tasks']), 'fix needs accepted original')
    return ledger['required_tasks'][original]


def dispatch(project, ledger, args, candidate):
    require((args.task is None) != (args.review is None) and approval.identifier(args.task or args.review),
            'dispatch requires one task or review ID')
    if args.task:
        minimum_risk(ledger, args.task)
        require(not args.final_review and args.task != 'base' and
                not any(t['task'] == args.task for t in ledger['tasks']), 'invalid or accepted task')
    else:
        require(not any(d['review'] == args.review for d in ledger['dispatches']), 'review ID already reserved')
    limit = ledger['budget'] if args.final_review else ledger['budget'] - ledger['reserve']
    require(len(ledger['dispatches']) < limit, 'dispatch budget exhausted; stop incomplete')
    ledger['dispatches'].append(dict(task=args.task, review=args.review, final_review=args.final_review,
                                     base=candidate, head=head(project, ledger['paths'])))


def accept(project, run, ledger, args, candidate, current):
    require(approval.identifier(args.task) and args.risk and args.report and args.paths,
            'accept requires task, risk, report and changed paths')
    require(not any(t['task'] == args.task for t in ledger['tasks']), 'task already accepted')
    dispatched = [d for d in ledger['dispatches'] if d['task'] == args.task]
    require(dispatched, 'accept requires prior task dispatch')
    require(approval.RISKS.index(args.risk) >= approval.RISKS.index(minimum_risk(ledger, args.task)),
            'task risk below approved minimum')
    worker = report_path(project, ledger['run_rel'], args.report)
    data = worker.read_bytes()
    lines = data.decode('utf-8').splitlines()
    check_report_scope(project, ledger, lines, 1)
    require(lines[:1] == ['status: pass'], 'worker did not report success')
    changed = {name: current.get(name) for name in set(ledger['candidate']) | set(current)
               if ledger['candidate'].get(name) != current.get(name)}
    require(changed and sorted(args.paths) == sorted(changed),
            'declared paths must equal every actual changed path')
    digest = sha(data)
    copy_snapshot(project, run, args.task, changed)
    ledger['tasks'].append(dict(task=args.task, risk=args.risk,
                                base=dispatched[-1]['base'], base_head=dispatched[-1]['head'],
                                integration_base=candidate, candidate=fingerprint(current), changed=changed,
                                report=args.report, report_hash=digest))
    ledger['candidate'] = current


def check(project, run, ledger, criterion, command, candidate):
    require(criterion in ledger['criteria'] and command, 'check needs mandatory criterion and command')
    attempt = dict(criterion=criterion, candidate=candidate, passed=False, exit_code=None, report=None)
    ledger['checks'].append(attempt)
    atomic_json(project, run / 'ledger.json', ledger)  # Invalidate an earlier pass even on interruption.
    try:
        with subprocess.Popen(command, cwd=project, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
            decoder = codecs.getincrementaldecoder('utf-8')()
            reason = 'completed'
            while True:
                data = proc.stdout.read(8192)
                try:
                    decoder.decode(data, final=not data)
                except UnicodeDecodeError:
                    reason = 'invalid UTF-8 output'
                if not data:
                    break
            attempt['exit_code'] = proc.wait()
    except (OSError, subprocess.SubprocessError):
        reason = 'launch or capture failed'
    if tree(project, ledger) != ledger['candidate']:
        reason = 'check modified candidate'
    name = ledger['run_rel'] + '/check-' + criterion + '-' + uuid.uuid4().hex + '.txt'
    output = (f"criterion: {criterion}\ncommand_sha256: {fingerprint(command)}\n"
              f"exit: {attempt['exit_code']}\nresult: {reason}\n")
    new_file(project, project / name, output.encode())
    attempt.update(report=name, report_hash=sha(output.encode()),
                   passed=attempt['exit_code'] == 0 and reason == 'completed')
    atomic_json(project, run / 'ledger.json', ledger)
    require(attempt['passed'], 'check failed; see ' + name)


def review(project, ledger, args, candidate):
    require(args.kind and args.report and approval.identifier(args.review), 'review ID, kind and report required')
    require(any(d['review'] == args.review and d['base'] == candidate for d in ledger['dispatches']),
            'reserve this review start on the current candidate')
    if args.kind == 'task':
        require(any(t['task'] == args.task for t in ledger['tasks']), 'reviewed task not accepted')
    else:
        require(args.task is None, 'only task review has a task ID')
    if args.kind == 'artifact':
        require(ledger['artifacts'] and set(ledger['artifacts']) <= ledger['candidate'].keys(),
                'critique requires the actual registered artifacts')
    for other in ledger['reviews']:
        same_duty = (other['kind'], other['task']) == (args.kind, args.task)
        if other['review'] == args.review:
            require(not same_duty, 'review retry needs a fresh reservation')
            require(not {'artifact', 'security'}.intersection((other['kind'], args.kind)),
                    'artifact and security reviews need separate starts')
        if other['report'] == args.report:
            require(same_duty, 'different review duties require distinct reports')
    run_rel = ledger['run_rel']
    require(args.report.startswith(run_rel + '/'), 'review source must be in this run')
    attempt = dict(review=args.review, kind=args.kind, task=args.task, candidate=candidate,
                   report=None, archive=None, report_hash=None, passed=False)
    ledger['reviews'].append(attempt)
    atomic_json(project, project / run_rel / 'ledger.json', ledger)
    path = report_path(project, run_rel, args.report)
    require(path.parent == project / run_rel and not path.name.startswith('check-')
            and not any(t['report'] == args.report for t in ledger['tasks']),
            'use a distinct review source at the run root')
    data = path.read_bytes()
    lines = data.decode('utf-8').splitlines()
    require(lines[1:3] == ['candidate: ' + candidate, 'review: ' + args.review],
            'review must identify the dispatched candidate and review ID')
    check_report_scope(project, ledger, lines, 3)
    status = lines[0]
    require(status in ('status: pass', 'status: fail', 'status: unverified'),
            'review report must state status: pass, fail or unverified')
    archive = run_rel + '/review-evidence/' + uuid.uuid4().hex + '.md'
    new_file(project, project / archive, data, path.stat().st_mode)
    attempt.update(report=args.report, archive=archive, report_hash=sha(data), passed=status == 'status: pass')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('init', 'dispatch', 'accept', 'verify', 'rebind',
                                            'check', 'review', 'gate'))
    for name in ('project', 'plan', 'plan-id', 'run-id', 'session'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--criteria')
    parser.add_argument('--budget', type=int)
    parser.add_argument('--reserve', type=int)
    parser.add_argument('--task')
    parser.add_argument('--review')
    parser.add_argument('--final-review', action='store_true')
    parser.add_argument('--risk', choices=('low', 'medium', 'high'))
    parser.add_argument('--report')
    parser.add_argument('--paths', nargs='*')
    parser.add_argument('--previous-session')
    parser.add_argument('--criterion')
    parser.add_argument('--write-scope', choices=('clean', 'unverified', 'violation'))
    parser.add_argument('--kind', choices=('task', 'integrated', 'security', 'artifact'))
    args, tail = parser.parse_known_args()
    try:
        project = Path(args.project).resolve(strict=True)
        plan = safe_path(project, args.plan)
        require(approval.identifier(args.run_id) and approval.identifier(args.session), 'invalid run or session ID')
        require(not tail or (args.command == 'check' and tail[0] == '--'), 'unexpected trailing arguments')
        run_rel = 'docs/plans/mew-kickoff-pro/reports/' + args.plan_id + '/' + args.run_id
        require(args.command == 'gate' or args.write_scope is None, '--write-scope is only valid for gate')
        if args.command == 'init':
            initialize(project, plan, run_rel, args)
        elif args.command == 'gate':
            validate_gate(project, plan, args.plan_id, args.run_id, args.session, args.write_scope)
        else:
            run, ledger = load(project, args.plan_id, args.run_id)
            session = args.previous_session if args.command == 'rebind' else args.session
            current = verify(project, plan, args.plan_id, args.run_id, session, ledger,
                             allow_changes=args.command == 'accept',
                             allow_verified=args.command in ('verify', 'rebind'))
            candidate = fingerprint(ledger['candidate'])
            if args.command in ('dispatch', 'accept', 'check', 'review'):
                ledger.pop('write_scope', None)
            if args.command == 'rebind':
                original, contract, body, _ = approval.read_plan(plan, project, args.plan_id)
                if contract['state'] == 'verified':
                    validate_gate(project, plan, args.plan_id, args.run_id, session)
                require(args.session not in (session, contract['planning_session']),
                        'rebind requires a fresh execution session')
                contract['execution']['session'] = args.session
                approval.save(plan, original, contract, body)
                ledger['session'] = args.session
            elif args.command == 'dispatch':
                dispatch(project, ledger, args, candidate)
            elif args.command == 'accept':
                accept(project, run, ledger, args, candidate, current)
            elif args.command == 'check':
                check(project, run, ledger, args.criterion, tail[1:], candidate)
            elif args.command == 'review':
                review(project, ledger, args, candidate)
            if args.command not in ('check', 'verify'):
                atomic_json(project, run / 'ledger.json', ledger)
            if args.command == 'review':
                require(ledger['reviews'][-1]['passed'], 'review failed; see ' + args.report)
        result = dict(status='ok', command=args.command, run=run_rel)
        if args.command == 'dispatch' and args.review:
            result.update(candidate=candidate, review=args.review)
        print(json.dumps(result))
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(1, 'BLOCKED: ' + str(error) + '\n')


if __name__ == '__main__':
    main()
