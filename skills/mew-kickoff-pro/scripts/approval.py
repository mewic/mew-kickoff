"""Portable local approval gate. User consent is recorded, never inferred by this helper."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile

START = '<!-- mew-pro-contract\n'
END = '\n-->\n'
RECORDS = '<!-- mew-pro-records -->'
FIELDS = {'skill', 'plan_id', 'revision', 'state', 'planning_session', 'references', 'paths', 'artifacts', 'tasks',
          'open_decisions', 'pending_research', 'ready_digest', 'approval', 'execution'}
STATES = {'draft', 'ready', 'deferred', 'approved', 'executing', 'verified', 'delivered'}
BOUND = {'approved', 'executing', 'verified', 'delivered'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', value)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate metadata key: ' + key)
        result[key] = value
    return result


def digest(value):
    return hashlib.sha256(value).hexdigest()


def criteria(body):
    rows = re.findall(r'(?m)^[ \t]*\|[ \t]*(AC[0-9]+)[ \t]*\|', body.split(RECORDS, 1)[0])
    require(rows and len(rows) == len(set(rows)), 'map every criterion once in a | AC1 | … | row')
    return rows


RISKS = ('low', 'medium', 'high')


def validate_scope(contract):
    tasks = contract['tasks']
    require(isinstance(tasks, dict) and tasks and all(
        identifier(key) and key != 'base' and not re.search(r'-fix[0-9]+$', key) and risk in RISKS
        for key, risk in tasks.items()), 'declare each task ID and minimum risk')
    paths, artifacts = contract['paths'], contract['artifacts']
    require(paths or artifacts, 'declare authorized project files or required exports')
    for name in paths + artifacts:
        path = PurePosixPath(name)
        require(not path.is_absolute() and '..' not in path.parts and path.parts
                and '\\' not in name and ':' not in name and path.as_posix() == name
                and '.git' not in path.parts and path.parts[:3] != ('docs', 'plans', 'mew-kickoff-pro'),
                'require a project-relative file outside Pro control storage')
        if name in paths:
            require(path.parts[0] != '$RUN', 'declare run exports only in artifacts')
        else:
            require(name.startswith('$RUN/exports/'), 'artifact must be an authorized path or $RUN/exports/file')


def read_plan(path, project, selected_id):
    require(re.fullmatch(r'\d{4}-\d{2}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*', selected_id),
            'select a compatible Pro plan ID')
    expected = project / 'docs/plans/mew-kickoff-pro' / (selected_id + '.md')
    require(not path.is_symlink() and path.resolve(strict=True) == expected.resolve(strict=True),
            'selected plan path and ID must match Pro storage')
    require(path.resolve(strict=True).is_relative_to(project), 'plan escapes project')
    original = path.read_text(encoding='utf-8')
    require(original.startswith(START) and original.count('<!-- mew-pro-contract') == 1,
            'missing or ambiguous Pro contract')
    header, body = original[len(START):].split(END, 1)
    require(body.count(RECORDS) == 1, 'require exactly one non-authoritative records boundary')
    contract = json.loads(header, object_pairs_hook=unique_object)
    require(isinstance(contract, dict) and set(contract) == FIELDS, 'invalid contract fields')
    require(contract['skill'] == 'mew-kickoff-pro' and contract['plan_id'] == selected_id,
            'Pro identity or selected plan ID mismatch')
    require(type(contract['revision']) is int and contract['revision'] >= 1, 'invalid revision')
    require(isinstance(contract['state'], str) and contract['state'] in STATES, 'invalid state')
    require(identifier(contract['planning_session']), 'invalid planning session')
    for key in ('references', 'paths', 'artifacts', 'open_decisions', 'pending_research'):
        values = contract[key]
        require(isinstance(values, list) and all(isinstance(v, str) and v.strip() for v in values),
                'invalid ' + key)
        require(len(set(values)) == len(values), 'duplicate ' + key)
    decision_text = body.split(RECORDS, 1)[0]
    require(decision_text.strip(), 'empty decision-bearing plan')
    if contract['state'] != 'draft':
        validate_scope(contract)
        criteria(body)
    refs = {}
    for name in contract['references']:
        ref = PurePosixPath(name)
        require(not ref.is_absolute() and '..' not in ref.parts and '\\' not in name
                and ':' not in name and ref.as_posix() == name, 'reference must be project-relative')
        target = (project / name).resolve(strict=True)
        require(target.is_relative_to(project) and target != path.resolve(),
                'reference escapes project or refers to its own plan')
        refs[name] = digest(target.read_bytes())
    binding = {key: contract[key] for key in ('skill', 'plan_id', 'revision', 'planning_session',
                                            'references', 'paths', 'artifacts', 'tasks', 'open_decisions', 'pending_research')}
    binding.update(decisions=decision_text, reference_hashes=refs)
    current = digest(json.dumps(binding, sort_keys=True, ensure_ascii=False).encode('utf-8'))
    state = contract['state']
    if state == 'draft':
        require(all(contract[k] is None for k in ('ready_digest', 'approval', 'execution')),
                'draft contains stale authorization')
    else:
        require(isinstance(contract['ready_digest'], str)
                and re.fullmatch('[0-9a-f]{64}', contract['ready_digest']), 'missing ready digest')
        require(not contract['open_decisions'] and not contract['pending_research'],
                'unresolved decisions or research')
        if state in {'ready', 'deferred'}:
            require(contract['approval'] is None and contract['execution'] is None,
                    'unapproved state contains authorization')
        if state in BOUND:
            approval = contract['approval']
            require(isinstance(approval, dict) and set(approval) == {'revision', 'digest', 'session', 'quote'},
                    'missing or invalid approval record')
            require(type(approval['revision']) is int and approval['revision'] == contract['revision']
                    and approval['digest'] == contract['ready_digest']
                    and approval['session'] == contract['planning_session']
                    and isinstance(approval['quote'], str) and approval['quote'].strip(),
                    'inconsistent approval record')
            if state == 'approved':
                require(contract['execution'] is None, 'approved state contains an execution')
            else:
                execution = contract['execution']
                require(isinstance(execution, dict) and set(execution) == {'session', 'run_id'}
                        and identifier(execution['session']) and identifier(execution['run_id'])
                        and execution['session'] != contract['planning_session'], 'invalid execution identity')
    return original, contract, body, current


def apply(command, contract, current, session, run_id, quote):
    state = contract['state']
    require(identifier(session), 'require an opaque session identifier')
    if command == 'revise':
        contract.update(revision=contract['revision'] + 1, state='draft', planning_session=session,
                        ready_digest=None, approval=None, execution=None)
        return
    if command in {'ready', 'approve', 'defer'}:
        require(session == contract['planning_session'], 'planning session mismatch')
    if command == 'ready':
        require(state == 'draft', 'only a draft can become ready')
        require(not contract['open_decisions'] and not contract['pending_research'],
                'resolve open decisions and research before ready')
        contract.update(state='ready', ready_digest=current)
        return
    require(contract['ready_digest'] == current, 'stale decision content or referenced file; reopen affected decisions')
    if command == 'approve':
        require(state == 'ready', 'only a ready revision can be approved')
        require(isinstance(quote, str) and quote.strip(), 'record explicit user approval of this revision')
        contract.update(state='approved', approval=dict(revision=contract['revision'], digest=current,
                                                       session=session, quote=quote.strip()))
    elif command == 'defer':
        require(state == 'ready', 'only a ready proposal can be deferred')
        contract['state'] = 'deferred'
    else:
        require(state in BOUND, 'production requires approved state')
        require(session != contract['planning_session'], 'execution requires a fresh session')
        if state != 'approved':
            require(contract['execution'] == dict(session=session, run_id=run_id),
                    'execution session or run ID mismatch; recover explicitly using the execution ledger')
        if command == 'start':
            require(state == 'approved' and identifier(run_id), 'start requires approved state and valid run ID')
            contract.update(state='executing', execution=dict(session=session, run_id=run_id))
        elif command == 'check':
            require(state in {'approved', 'executing'}, 'completed plan cannot authorize more production')
        elif command == 'verified':
            require(state == 'executing', 'verification requires executing state')
            contract['state'] = 'verified'
        elif command == 'delivered':
            require(state == 'verified', 'delivery requires verified state')
            contract['state'] = 'delivered'


def save(path, original, contract, body):
    require(path.read_text(encoding='utf-8') == original, 'plan changed during transition; retry read-only')
    content = START + json.dumps(contract, ensure_ascii=False, indent=2) + END + body
    fd, temp = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            output.write(content)
        os.chmod(temp, path.stat().st_mode & 0o777)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('ready', 'approve', 'defer', 'revise', 'check', 'verified', 'delivered'))
    parser.add_argument('plan', type=Path)
    parser.add_argument('--project', required=True, type=Path)
    parser.add_argument('--plan-id', required=True)
    parser.add_argument('--session', required=True)
    parser.add_argument('--run-id')
    parser.add_argument('--approval')
    args = parser.parse_args()
    try:
        project = args.project.resolve(strict=True)
        path = args.plan if args.plan.is_absolute() else project / args.plan
        original, contract, body, current = read_plan(path, project, args.plan_id)
        if args.command == 'ready':
            validate_scope(contract)
            criteria(body)
        if args.command in {'verified', 'delivered'}:
            require(identifier(args.run_id), 'final transition requires a run ID')
            from execution import validate_gate
            validate_gate(project, path, args.plan_id, args.run_id, args.session)
        apply(args.command, contract, current, args.session, args.run_id, args.approval)
        if args.command != 'check':
            save(path, original, contract, body)
        print(json.dumps(dict(plan_id=args.plan_id, revision=contract['revision'], state=contract['state'],
                              decision_digest=contract['ready_digest'], execution=contract['execution'])))
    except (ValueError, OSError, TypeError, KeyError) as error:
        parser.exit(1, 'BLOCKED: ' + str(error) + '\n')


if __name__ == '__main__':
    main()
