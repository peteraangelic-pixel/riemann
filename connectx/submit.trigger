Auto-submit trigger: push of this file runs .github/workflows/kaggle-connectx.yml
(2026-12-21, first Arena auto-submit attempt for ConnectX)
Auto-submit trigger update: added submit-log commit-back (Pokemon pattern) so failures are readable from the repo.
Retry: contents:write permission so submit log can be committed back; auth probe added before submit.
Retry: resilient submit step - probes cannot abort, all stderr captured to submit.log.
