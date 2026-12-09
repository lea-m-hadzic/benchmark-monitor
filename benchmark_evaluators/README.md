# Benchmark evaluators

Standalone evaluators for tables of benchmark results collected from papers. Given a CSV of reported results,
they check scores and methods against the reference records, whether evaluation settings are represented
correctly (including settings the paper leaves unknown), whether provenance is present, and whether ranked
results are actually comparable. Each ranked pair is judged **valid**, **invalid** or **uncertain**.

From this folder:

```bash
python3 industryor/score.py industryor/example_output.csv
python3 bright/score.py bright/example_output.csv
```

Add `--details` for every row and pair, or `--out DIR` to save the report. Input formats and options are in
`industryor/README.md` and `bright/README.md`. IndustryOR has 53 reference records from 9 papers; BRIGHT has 79
from 7 papers and scores comparability only. The BRIGHT records have not yet been reviewed by a person.
