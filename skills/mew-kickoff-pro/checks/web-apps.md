# Web and app checks

Use the approved environment and synthetic or authorized test data. Name the candidate build, entry point, user role and supported viewports. Perform the intended path from entry through the visible outcome; verify the resulting saved state, not just a successful network response. Include refresh/reopen where persistence is required.

Exercise applicable negative cases: missing/invalid input, empty data, denied permission, unavailable dependency and repeated submission. Confirm useful error/recovery behavior and absence of unintended side effects. For applicable desktop and mobile sizes, inspect the actual rendered candidate for clipping, overflow, readable copy, reachable controls, keyboard/focus behavior and the intended interaction. Native-only or desktop-only exclusions need the approved reason. Record viewport/device, steps, expected/observed results and screenshots or tool output.

A build or unit test pass alone cannot pass the user path or layout criteria. An unavailable browser/device remains unverified. Re-run the affected path and rendering checks after a revision; leave unrelated optional checks explicitly out of scope.
