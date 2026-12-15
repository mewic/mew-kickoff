"""Project-local Pro execution ledger. It records evidence; it does not judge semantics."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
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
    require(resolved.is_relative_to(project), 'path escapes project')
    return path


def parent_fd(project, path, create=False):
    """Open a project-relative directory without following any directory symlink."""
    parts = path.relative_to(project).parts
    fd = os.open(project, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part, dir_fd=fd)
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
        os.mkdir(path.name, dir_fd=fd)
    finally:
        os.close(fd)


def new_file(project, path, data, mode=0o644):
    fd = parent_fd(project, path.parent, create=True)
    try:
        output = os.open(path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         mode, dir_fd=fd)
        try:
            with os.fdopen(output, 'wb', closefd=False) as stream:
                stream.write(data)
            os.fchmod(output, mode)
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


def tree(project, plan_rel, run_rel):
    names = set(git(project, 'ls-files', '--cached', '--others', '--exclude-standard', '-z').decode().strip('\0').split('\0'))
    names.discard('')
    result = {}
    for name in sorted(names):
        if name == plan_rel or name == run_rel or name.startswith(run_rel + '/'):
            continue
        path = safe_path(project, name, must_exist=False)
        if not path.exists():
            continue
        require(path.is_file(), 'non-file artifact requires explicit handling: ' + name)
        result[name] = file_state(path)
    return result


def fingerprint(files):
    return sha(json.dumps(files, sort_keys=True, separators=(',', ':')).encode())


def evidence_fingerprint(ledger):
    return fingerprint(dict(candidate=ledger['candidate'], artifacts={a['path']: a['state']
                                                                   for a in ledger['artifacts']}))


def copy_snapshot(project, run, label, paths):
    root = run / 'snapshots' / label
    new_directory(project, root)
    for name in paths:
        path = safe_path(project, name, must_exist=False)
        if path.is_file():
            destination = root / name
            new_file(project, destination, path.read_bytes(), stat.S_IMODE(path.stat().st_mode))


def report_hash(project, run_rel, name):
    path = safe_path(project, name)
    require(name.startswith(run_rel + '/') and path.resolve().is_relative_to(project / run_rel)
            and path.is_file(), 'report must be a file in this run')
    return sha(path.read_bytes())


def run_files(project, run):
    result = set()
    for path in run.rglob('*'):
        require(not path.is_symlink(), 'symlink inside run is unsupported')
        if path.is_file():
            result.add(path.relative_to(project).as_posix())
        else:
            require(path.is_dir(), 'unsupported run entry')
    return result


def artifacts_match(project, ledger):
    try:
        return all(file_state(safe_path(project, item['path'])) == item['state']
                   for item in ledger['artifacts'])
    except (ValueError, OSError):
        return False


def load(project, plan_id, run_id):
    require(approval.identifier(run_id), 'invalid run ID')
    run_rel = 'docs/plans/mew-kickoff-pro/reports/' + plan_id + '/' + run_id
    run = project / run_rel
    require(not run.is_symlink() and run.resolve().is_relative_to(project), 'run directory escapes project')
    path = run / 'ledger.json'
    require(path.is_file() and not path.is_symlink(), 'missing execution ledger')
    ledger = json.loads(path.read_text())
    require(ledger['schema'] == 3 and ledger['plan_id'] == plan_id and ledger['run_id'] == run_id
            and ledger['run_rel'] == run_rel, 'ledger identity mismatch')
    return run, ledger


def approval_check(project, plan, plan_id, session, run_id=None):
    original, contract, body, current = approval.read_plan(plan, project, plan_id)
    approval.apply('check', contract, current, session, run_id, None)
    return original, contract, body, current


def verify(project, plan, plan_id, run_id, session, ledger, allow_changes=False, allow_verified=False,
           allow_artifact_change=None):
    if allow_verified:
        _, contract, _, current_digest = approval.read_plan(plan, project, plan_id)
        require(contract['state'] in ('executing', 'verified')
                and contract['ready_digest'] == current_digest
                and contract['execution'] == dict(session=session, run_id=run_id),
                'verified run identity or approval mismatch')
    else:
        _, contract, _, _ = approval_check(project, plan, plan_id, session, run_id)
        require(contract['state'] == 'executing', 'execution is not active')
    require(ledger['revision'] == contract['revision'] and ledger['decision_digest'] == contract['ready_digest']
            and ledger['session'] == session and ledger['base_head'], 'ledger differs from approved run')
    current = tree(project, ledger['plan_rel'], ledger['run_rel'])
    if not allow_changes:
        require(current == ledger['candidate'], 'stale ledger: current files differ; preserve dirty work and inspect')
    for item in ledger['tasks']:
        require(report_hash(project, ledger['run_rel'], item['report']) == item['report_hash'],
                'task report changed: ' + item['task'])
        for name, digest in item['changed'].items():
            archived = ledger['run_rel'] + '/snapshots/' + item['task'] + '/' + name
            if digest is not None:
                require(file_state(safe_path(project, archived)) == digest,
                        'snapshot changed: ' + name)
    for name in ledger['baseline_dirty']:
        if name in ledger['baseline']:
            archived = ledger['run_rel'] + '/snapshots/base/' + name
            require(file_state(safe_path(project, archived)) == ledger['baseline'][name],
                    'baseline snapshot changed: ' + name)
    for artifact in ledger['artifacts']:
        if artifact['path'] != allow_artifact_change:
            require(file_state(safe_path(project, artifact['path'])) == artifact['state'],
                    'registered artifact changed: ' + artifact['path'])
    return current


def validate_gate(project, plan, plan_id, run_id, session):
    run, ledger = load(project, plan_id, run_id)
    verify(project, plan, plan_id, run_id, session, ledger, allow_verified=True)
    require(ledger['tasks'], 'no accepted tasks')
    known = {ledger['run_rel'] + '/ledger.json'}
    known.update(item['report'] for item in ledger['tasks'])
    known.update(item['report'] for item in ledger['checks'])
    known.update(item['report'] for item in ledger['reviews'])
    known.update(item['archive'] for item in ledger['reviews'])
    known.update(item['path'] for item in ledger['artifacts'])
    known.update(ledger['run_rel'] + '/snapshots/base/' + name for name in ledger['baseline_dirty']
                 if name in ledger['baseline'])
    known.update(ledger['run_rel'] + '/snapshots/' + item['task'] + '/' + name
                 for item in ledger['tasks'] for name, state in item['changed'].items() if state is not None)
    present = run_files(project, run)
    require(present == known, 'run files differ; unregistered=' + repr(sorted(present - known))
            + ' missing=' + repr(sorted(known - present)))
    candidate = evidence_fingerprint(ledger)
    for criterion in ledger['criteria']:
        matching = [e for e in ledger['checks'] if e['criterion'] == criterion and e['candidate'] == candidate]
        require(matching and matching[-1]['passed'],
                'mandatory criterion lacks latest current passing evidence: ' + criterion)
    for item in ledger['checks']:
        require(report_hash(project, ledger['run_rel'], item['report']) == item['report_hash'],
                'check evidence changed: ' + item['criterion'])
    for item in ledger['reviews']:
        require(report_hash(project, ledger['run_rel'], item['archive']) == item['report_hash'],
                'review evidence changed: ' + item['kind'])
    latest_sources = {item['report']: item['report_hash'] for item in ledger['reviews']}
    for name, digest in latest_sources.items():
        require(report_hash(project, ledger['run_rel'], name) == digest,
                'latest review report changed without a recorded rerun: ' + name)
    risks = {item['risk'] for item in ledger['tasks']}
    required = [('task', item['task']) for item in ledger['tasks'] if item['risk'] in ('medium', 'high')]
    if risks.intersection(('medium', 'high')):
        required.append(('integrated', None))
    if 'high' in risks:
        required.append(('security', None))
    for kind, task in required:
        matching = [r for r in ledger['reviews'] if r['kind'] == kind and r['task'] == task
                    and r['candidate'] == candidate]
        require(matching and matching[-1]['passed'],
                'missing latest current independent pass: ' + kind + ' ' + str(task))
    return ledger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('init', 'dispatch', 'accept', 'verify', 'rebind',
                                            'artifact', 'check', 'review', 'gate'))
    for name in ('project', 'plan', 'plan-id', 'run-id', 'session'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--criteria')
    parser.add_argument('--budget', type=int)
    parser.add_argument('--reserve', type=int)
    parser.add_argument('--task')
    parser.add_argument('--final-review', action='store_true')
    parser.add_argument('--risk', choices=('low', 'medium', 'high'))
    parser.add_argument('--report')
    parser.add_argument('--paths', nargs='*')
    parser.add_argument('--previous-session')
    parser.add_argument('--criterion')
    parser.add_argument('--kind', choices=('task', 'integrated', 'security'))
    parser.add_argument('--artifact')
    args, command_tail = parser.parse_known_args()
    try:
        project = Path(args.project).resolve(strict=True)
        require(git(project, 'rev-parse', '--show-toplevel').decode().strip() == str(project),
                'project must be the Git worktree root')
        plan = safe_path(project, args.plan)
        plan_rel = args.plan
        require(approval.identifier(args.run_id), 'invalid run ID')
        run_rel = 'docs/plans/mew-kickoff-pro/reports/' + args.plan_id + '/' + args.run_id
        if args.command == 'init':
            _, contract, body, _ = approval_check(project, plan, args.plan_id, args.session)
            require(contract['state'] == 'approved', 'init requires approved revision')
            criteria = args.criteria.split(',') if args.criteria else []
            require(criteria and len(criteria) == len(set(criteria)) and all(approval.identifier(c) for c in criteria),
                    'declare every mandatory criterion')
            mapped = set(re.findall(r'(?m)^\|\s*(AC[0-9]+)\s*\|', body.split(approval.RECORDS, 1)[0]))
            if mapped:
                require(set(criteria) == mapped, 'declared criteria must match every mapped AC row')
            require(args.budget is not None and args.reserve is not None and args.budget > args.reserve >= 0,
                    'invalid bounded dispatch budget')
            run = project / run_rel
            new_directory(project, run)
            baseline = tree(project, plan_rel, run_rel)
            dirty = set(git(project, 'diff', '--name-only', '-z', 'HEAD').decode().strip('\0').split('\0'))
            dirty.update(git(project, 'ls-files', '--others', '--exclude-standard', '-z').decode().strip('\0').split('\0'))
            dirty.discard('')
            dirty.discard(plan_rel)
            dirty = {x for x in dirty if not x.startswith(run_rel + '/')}
            copy_snapshot(project, run, 'base', dirty)
            ledger = dict(schema=3, plan_id=args.plan_id, run_id=args.run_id, run_rel=run_rel,
                          plan_rel=plan_rel, revision=contract['revision'], decision_digest=contract['ready_digest'],
                          session=args.session, base_head=git(project, 'rev-parse', 'HEAD').decode().strip(),
                          baseline=baseline, candidate=baseline, baseline_dirty=sorted(dirty),
                          criteria=criteria, budget=args.budget, reserve=args.reserve,
                          dispatches=[], tasks=[], artifacts=[], checks=[], reviews=[])
            atomic_json(project, run / 'ledger.json', ledger)
            original, contract, body, current = approval.read_plan(plan, project, args.plan_id)
            approval.apply('start', contract, current, args.session, args.run_id, None)
            approval.save(plan, original, contract, body)
        else:
            run, ledger = load(project, args.plan_id, args.run_id)
            if args.command == 'rebind':
                require(approval.identifier(args.previous_session) and args.previous_session != args.session,
                        'require distinct previous session')
                verify(project, plan, args.plan_id, args.run_id, args.previous_session, ledger)
                original, contract, body, current = approval.read_plan(plan, project, args.plan_id)
                require(args.session != contract['planning_session'], 'rebind requires a fresh execution session')
                contract['execution']['session'] = args.session
                approval.save(plan, original, contract, body)
                ledger['session'] = args.session
                atomic_json(project, run / 'ledger.json', ledger)
            elif args.command == 'verify':
                verify(project, plan, args.plan_id, args.run_id, args.session, ledger)
            elif args.command == 'gate':
                validate_gate(project, plan, args.plan_id, args.run_id, args.session)
            else:
                require(args.command == 'check' or not command_tail, 'unexpected trailing arguments')
                current = verify(project, plan, args.plan_id, args.run_id, args.session, ledger,
                                 allow_changes=args.command == 'accept',
                                 allow_artifact_change=args.artifact if args.command == 'artifact' else None)
                candidate = fingerprint(ledger['candidate'])
                if args.command == 'dispatch':
                    require(approval.identifier(args.task), 'invalid task ID')
                    limit = ledger['budget'] if args.final_review else ledger['budget'] - ledger['reserve']
                    require(len(ledger['dispatches']) < limit, 'dispatch budget exhausted; stop incomplete')
                    ledger['dispatches'].append(dict(task=args.task, final_review=args.final_review,
                                                     base=candidate, head=git(project, 'rev-parse', 'HEAD').decode().strip()))
                elif args.command == 'accept':
                    require(approval.identifier(args.task) and args.risk and args.report and args.paths,
                            'accept requires task, risk, report and changed paths')
                    require(not any(t['task'] == args.task for t in ledger['tasks']), 'task already accepted')
                    dispatched = [d for d in ledger['dispatches'] if d['task'] == args.task and not d['final_review']]
                    require(len(dispatched) == 1, 'accept requires exactly one prior task dispatch')
                    new = tree(project, plan_rel, run_rel)
                    changed = {name: new.get(name) for name in set(ledger['candidate']) | set(new)
                               if ledger['candidate'].get(name) != new.get(name)}
                    require(changed and set(args.paths) == set(changed) and len(args.paths) == len(set(args.paths)),
                            'declared paths must equal every actual changed path')
                    for name in args.paths:
                        safe_path(project, name, must_exist=False)
                    digest = report_hash(project, run_rel, args.report)
                    copy_snapshot(project, run, args.task, changed)
                    ledger['tasks'].append(dict(task=args.task, risk=args.risk,
                                                base=dispatched[0]['base'], base_head=dispatched[0]['head'],
                                                integration_base=candidate,
                                                candidate=fingerprint(new), changed=changed,
                                                report=args.report, report_hash=digest))
                    ledger['candidate'] = new
                elif args.command == 'artifact':
                    require(args.artifact and args.artifact.startswith(run_rel + '/'),
                            'artifact must be inside this run')
                    reserved = {run_rel + '/ledger.json'}
                    reserved.update(item['report'] for item in ledger['tasks'] + ledger['checks'] + ledger['reviews'])
                    require(args.artifact not in reserved and '/snapshots/' not in args.artifact
                            and not Path(args.artifact).name.startswith('check-'),
                            'artifact path is reserved for control evidence')
                    state = file_state(safe_path(project, args.artifact))
                    previous = [a for a in ledger['artifacts'] if a['path'] == args.artifact]
                    if previous:
                        previous[0]['state'] = state
                    else:
                        ledger['artifacts'].append(dict(path=args.artifact, state=state))
                elif args.command == 'check':
                    command = command_tail
                    if command and command[0] == '--':
                        command = command[1:]
                    require(args.criterion in ledger['criteria'] and command, 'check needs mandatory criterion and command')
                    result = subprocess.run(command, cwd=project, capture_output=True, text=True)
                    unchanged = tree(project, plan_rel, run_rel) == current and artifacts_match(project, ledger)
                    name = run_rel + '/check-' + args.criterion + '-' + uuid.uuid4().hex + '.txt'
                    output = ('command: ' + json.dumps(command) + '\nexit: ' + str(result.returncode)
                              + '\nstdout:\n' + result.stdout + '\nstderr:\n' + result.stderr)
                    new_file(project, project / name, output.encode())
                    ledger['checks'].append(dict(criterion=args.criterion,
                                                 candidate=evidence_fingerprint(ledger),
                                                 report=name, report_hash=report_hash(project, run_rel, name),
                                                 passed=result.returncode == 0 and unchanged,
                                                 exit_code=result.returncode))
                elif args.command == 'review':
                    require(args.kind and args.report, 'review kind and report required')
                    require('/review-evidence/' not in args.report, 'review source cannot be an evidence archive')
                    if args.kind == 'task':
                        require(any(t['task'] == args.task for t in ledger['tasks']), 'reviewed task not accepted')
                    else:
                        require(args.task is None, 'integrated review has no task ID')
                    path = safe_path(project, args.report)
                    report_text = path.read_text().lstrip()
                    passed = report_text.startswith('status: pass\n')
                    require(passed or report_text.startswith(('status: fail\n', 'status: unverified\n')),
                            'review report must state status: pass, fail or unverified')
                    archive = run_rel + '/review-evidence/' + uuid.uuid4().hex + '.md'
                    archive_path = project / archive
                    new_file(project, archive_path, path.read_bytes())
                    ledger['reviews'].append(dict(kind=args.kind, task=args.task,
                                                  candidate=evidence_fingerprint(ledger),
                                                  report=args.report, archive=archive,
                                                  report_hash=report_hash(project, run_rel, archive),
                                                  passed=passed))
                atomic_json(project, run / 'ledger.json', ledger)
                if args.command == 'check':
                    require(unchanged, 'check modified candidate; evidence invalid; see ' + name)
                    require(result.returncode == 0, 'check failed; see ' + name)
                if args.command == 'review':
                    require(passed, 'review failed; see ' + args.report)
        print(json.dumps(dict(status='ok', command=args.command, run=run_rel)))
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(1, 'BLOCKED: ' + str(error) + '\n')


if __name__ == '__main__':
    main()
