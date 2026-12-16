# Replication Package

How Do Agent Skills Support CI/CD in GitHub Actions? An Empirical Study of GitSkills.

## Contents

```text
data-collection/
  scripts/extract-gha-skills.py      search GitSkills with the five searches (Q1-Q5)
  search-queries.csv                 every search pattern, with real examples
  search-queries-validation-sample.csv   50 files used to validate the searches
  data-collection-analysis.ipynb     filters, funnel counts, and the screening sample
  screening.csv                      screened skills: decision, criterion, and quote
  screening-tool/                    small web page used to screen the skills
rq1/  rq1-analysis.ipynb, rq1-taxonomy.csv              RQ1 tasks (taxonomy)
rq2/  rq2-analysis.ipynb, rq2-build-failure-diagnosis.csv   RQ2 diagnosis evidence
rq3/  rq3-analysis.ipynb, rq3-workflow-change.csv       RQ3 verification checks
      rq3-suplement.ipynb, rq3-suplement*.csv            RQ3 targeted supplement
```

Each skill is identified by its repository, path, and content hash (`file_sha`).

## Requirements

Python 3 with:

```bash
pip install pandas pyarrow langdetect jupyter
```

## Dataset

1. Download GitSkills from Hugging Face: [https://huggingface.co/datasets/mvaccargiu/gitskills](https://huggingface.co/datasets/mvaccargiu/gitskills)
   (archived version: [https://doi.org/10.5281/zenodo.21875637](https://doi.org/10.5281/zenodo.21875637)).
2. Put all `part-*.parquet` files and `repos.parquet` in `data-collection/data/raw/`.

## Steps

1. Search the dataset (writes `data-collection/data/processed/eligible_workflow_skills.parquet`):

   ```bash
   python data-collection/scripts/extract-gha-skills.py
   ```
2. Run `data-collection/data-collection-analysis.ipynb` to apply the filters.
3. (Optional) Open the screening tool to view the decisions:

   ```bash
   python data-collection/screening-tool/server.py
   ```
   then go to [http://127.0.0.1:8765](http://127.0.0.1:8765).
4. Run the notebooks of each research question, in order:
   `rq1/rq1-analysis.ipynb`, `rq2/rq2-analysis.ipynb`, `rq3/rq3-suplement.ipynb`, `rq3/rq3-analysis.ipynb`.
   They read the labelled CSV files in the same folder and produce the counts and tables of the paper.
