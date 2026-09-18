#!/usr/bin/env bash
# Day 20: final score, cost per PR, and tonight's batch.
set -e
python eval/run_golden.py --reviewer cli
python eval/cost_report.py
python eval/nightly_batch.py
