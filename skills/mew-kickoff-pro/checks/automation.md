# Automation checks

Run the actual entry point using controlled fixtures in an isolated test destination, with outbound effects disabled or redirected to an approved local stub. State fixture inputs, expected output/state and the reset procedure. Real messages, live purchases or account changes require explicit authorization; mock success does not prove a live integration.

Check one ordinary input, malformed/missing input, dependency failure, timeout and interrupted execution where applicable. Retry the same event, including a failure after partial progress: verify the approved retry limit/backoff and whether duplicate writes or deliveries occur. Test the documented recovery path and a permanent failure that stops or alerts without an endless loop. Count attempts from observed execution rather than intended configuration.

Retain command, exit code, logs, observed destination state and cleanup result without sensitive payloads. Assertions should check outputs and side effects, not merely exit zero. If the required failure cannot be injected or the destination cannot be inspected, that criterion remains unverified. After a fix, rerun the failing fixture and the relevant success/retry path on the final candidate.
