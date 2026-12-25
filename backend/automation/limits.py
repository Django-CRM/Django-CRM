"""Fixed limits on rules and their runs. The same on every install."""

MAX_CONDITIONS = 20
MAX_ACTIONS = 10
MAX_VALIDATION_RULES = 50
MAX_SCORING_RULES = 30
MAX_POINTS = 100
MAX_RECORDS_PER_ACTION = 100
MAX_DEPTH = 3
RUNS_PER_HOUR = 1000
RUN_RETENTION_DAYS = 30
MAX_ANSWER = 500
# How long a rule may wait before acting.
MAX_WAIT_HOURS = 90 * 24
# How far before or after a date a rule may act.
MAX_DATE_DAYS = 365
# Rules on a date or a schedule act from this hour of the org's day.
DATE_HOUR = 8
# Waiting runs one org does in one pass, so a backlog leaves room for the rest.
WAITS_PER_PASS = 100
# Records an org's scheduled rules look at in one pass, for the same reason.
LOOKS_PER_PASS = 500
# How long one button stays quiet on one record after a click.
BUTTON_PAUSE_SECONDS = 5
