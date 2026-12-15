"""Reserve an unused Pro plan path using only the Python standard library."""
import argparse
from datetime import date
from pathlib import Path
import re


def reserve_plan(project: Path, plan_id: str) -> Path:
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*', plan_id):
        raise ValueError('plan ID must be YYYY-MM-DD-lowercase-slug')
    date.fromisoformat(plan_id[:10])
    project = project.resolve(strict=True)
    directory = project / 'docs/plans/mew-kickoff-pro'
    if not directory.resolve().is_relative_to(project):
        raise ValueError('plan storage must stay within the target project')
    directory.mkdir(parents=True, exist_ok=True)
    suffix = 1
    while True:
        name = plan_id if suffix == 1 else f'{plan_id}-{suffix}'
        path = directory / f'{name}.md'
        try:
            with path.open('x'):
                pass
            return path
        except FileExistsError:
            suffix += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('plan_id')
    args = parser.parse_args()
    try:
        path = reserve_plan(args.project, args.plan_id)
    except (ValueError, OSError) as error:
        parser.exit(1, f'{error}\n')
    print(path.relative_to(args.project.resolve()).as_posix())


if __name__ == '__main__':
    main()
