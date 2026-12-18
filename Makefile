PY ?= python3

.PHONY: test eval report digest check
test:
	$(PY) -m unittest discover -s tests -t .
eval:            ## 500 seeded week pairs per scenario (~5 min); prints the table, writes results/eval.json
	$(PY) -m signalgate eval --pairs 500 | tee results/eval_log.txt
report:          ## rebuild the example weeks and site/index.html from results/
	$(PY) -m signalgate showcase && $(PY) -m signalgate report
digest:          ## run the gate on the sample export, as it would run on a real one
	$(PY) -m signalgate digest --export results/sample_export.csv --week-a 2026-11-30 --week-b 2026-12-07 --watch brand_0108
check: test report digest
