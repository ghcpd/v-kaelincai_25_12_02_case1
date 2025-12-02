@echo off
REM Run the test suite, capture output to results
python -m pytest -q --maxfail=1 | tee results/results_post.txt
echo Completed tests
