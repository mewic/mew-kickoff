#!/usr/bin/env python3
"""Resolve a Pro dispatch from host-observed session settings, never a model catalog."""

import argparse
import json


EFFORTS = ("none", "low", "medium", "high", "xhigh", "max", "ultra", "persistent")
TARGET = {
    "mew-pro-worker": "medium", "researcher": "medium",
    "mew-pro-worker-heavy": "high", "mew-pro-worker-mech": "low",
    "mew-pro-reviewer": "high", "mew-pro-reviewer-heavy": "xhigh",
    "mew-pro-critic": "high", "explorer": "low",
}


def choose(host, provider, session_model, role, supported_efforts,
           default_model=None, session_effort=None):
    """Return requested settings. Empty supported_efforts means session-only effort."""
    if host not in ("codex", "antigravity", "grok", "cursor"):
        raise ValueError("use the Claude adapter for family routing")
    if not provider or not session_model:
        raise ValueError("host-reported provider and active session model are required")
    if role not in TARGET:
        raise ValueError("unknown Pro role")
    if session_effort is not None and session_effort not in EFFORTS:
        raise ValueError("unknown session effort")
    if any(level not in EFFORTS for level in supported_efforts):
        raise ValueError("unknown supported effort")
    target = TARGET[role]
    if supported_efforts:
        at_or_below = [x for x in supported_efforts if EFFORTS.index(x) <= EFFORTS.index(target)]
        if not at_or_below:
            raise ValueError("no supported effort at or below " + target)
        effort = max(at_or_below, key=EFFORTS.index)
    else:
        effort = session_effort
    return {
        "host": host, "provider": provider, "model": session_model,
        "role": role, "requested_effort": target, "effort": effort,
        "child_effort": effort if supported_efforts else None,
        "model_source": "active_session", "default_model_ignored": default_model is not None,
    }


def verify(request, observed_provider, observed_model):
    """A hidden runtime identity is unverified; a reported mismatch blocks the route."""
    if observed_provider and observed_provider != request["provider"]:
        return "mismatch"
    if observed_model and observed_model != request["model"]:
        return "mismatch"
    if not observed_provider or not observed_model:
        return "unverified"
    return "verified"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=("codex", "antigravity", "grok", "cursor"))
    parser.add_argument("provider")
    parser.add_argument("session_model")
    parser.add_argument("role", choices=tuple(TARGET))
    parser.add_argument("--supported-efforts", default="",
                        help="Comma-separated levels; omit for session-only effort")
    parser.add_argument("--session-effort")
    parser.add_argument("--default-model", help="Conflicting host default, for audit only")
    parser.add_argument("--observed-provider")
    parser.add_argument("--observed-model")
    args = parser.parse_args()
    request = choose(args.host, args.provider, args.session_model, args.role,
                     tuple(filter(None, args.supported_efforts.split(","))),
                     args.default_model, args.session_effort)
    request["verification"] = verify(request, args.observed_provider, args.observed_model)
    print(json.dumps(request, sort_keys=True))
    return 2 if request["verification"] == "mismatch" else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as error:
        raise SystemExit("unsupported route: " + str(error))
