# Testing and evaluation plan

This protocol covers Weeks 13-14 of the approved project plan. All automated
fixtures are synthetic and contain no organizational or personal data.

## Automated quality measures

Run the backend unit suite:

~~~powershell
docker run --rm -e PYTHONPATH=/app -v "${PWD}\fastapi-backend\tests:/app/tests:ro" supportcopilot-backend pytest -q
~~~

Run the labeled offline evaluation:

~~~powershell
docker run --rm -e PYTHONPATH=/app -v "${PWD}\fastapi-backend\evaluation:/app/evaluation:ro" supportcopilot-backend python evaluation/run_evaluation.py
~~~

The evaluator reports:

- parser precision and recall at the input-line level;
- pairwise incident-correlation precision and recall;
- severity and primary-code classification accuracy;
- median, p95, and maximum offline pipeline latency.

Acceptance targets for the labeled prototype corpus are at least 0.95 parser
precision/recall, 0.90 correlation precision/recall, and 0.90 classification
accuracy.

## Security and failure cases

Automated tests cover invalid UTF-8, malformed input, known and unknown
patterns, five-minute correlation boundaries, ignored informational events,
critical severity handling, and script-like text treated strictly as data.

The live API checklist additionally verifies:

1. empty upload returns HTTP 400;
2. unsupported extension returns HTTP 400;
3. oversized upload returns HTTP 413;
4. valid file with no supported events returns HTTP 422;
5. database unavailability produces a controlled server error and no partial
   success response;
6. the UI renders log text as text and never executes it.

## Usability study

Recruit three to five volunteer reviewers who are not evaluating confidential
production incidents. Give each reviewer the same synthetic investigation and
ask them to complete these tasks:

1. identify the incident severity;
2. locate the confirmed evidence;
3. explain the probable cause;
4. choose the recommended next action;
5. export the report and submit feedback.

Record task completion, completion time, rating from 1 to 5, and one free-text
comment. Report participant count and aggregate results only. Do not invent
responses or identify participants.

## End-to-end latency

Measure upload-to-result latency with synthetic logs at approximately 10 KB,
100 KB, and 1 MB. Run each size five times after one warm-up request and report
median and p95 latency. Keep ServiceNow availability and the AI provider fixed
for every run, since either dependency changes the observed result.
