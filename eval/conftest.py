"""pytest settings for the evaluation toolkit.

`eval/runs/` holds run data (git-ignored) and may contain frozen code copies used to resume a run;
their test files must never be collected next to the real ones.
"""
collect_ignore_glob = ["runs/*"]
