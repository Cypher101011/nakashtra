#!/bin/bash
# Run all Level-8 tests from project root
cd /
python -m pytest nakshatra/tests/ -v --tb=short 2>&1 | tee test_results.log
