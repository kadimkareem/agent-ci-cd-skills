"""Find GitHub Actions workflow skills in the GitSkills dataset."""

from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.parquet as pq

# Folder that holds the raw/ and processed/ data
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def step1_read_raw_datasets():
    """Step 1: read all raw GitSkills parquet files as one dataset."""
    # Only the skill files (part-*.parquet); repos.parquet in the same folder is the repository table
    return ds.dataset(
        sorted((DATA_DIR / "raw").glob("part-*.parquet")), format="parquet"
    )


def step2_search_for_valid_skills(batch):
    """Step 2: check each skill in a batch against every search and return, for each skill, the names of all searches that find it (an empty list if none does)."""
    names = ["description", "body", "workflow_path", "file_name", "command", "failed_log_command"]
    # Run every search on the whole batch; an empty field counts as no match
    results = [
        search(batch).fill_null(False).to_pylist()
        for search in [
            search_by_description,
            search_by_body,
            search_by_workflow_path,
            search_by_file_name,
            search_by_command,
            search_by_failed_log_command,
        ]
    ]
    # For each skill, list the names of the searches that found it
    return pa.array(
        [[name for name, hit in zip(names, hits) if hit] for hits in zip(*results)],
        pa.list_(pa.string()),
    )


def search_by_description(batch):
    """Mark the skills whose description names GitHub Actions."""
    description_keywords = [
        r"\bgithub[\s_-]+actions?\b",
        r"\bgithub[\s_-]+workflows?\b",
        r"\bactions[\s_-]+workflows?\b",
    ]
    return pc.match_substring_regex(
        batch["description"], "|".join(description_keywords), ignore_case=True
    )


def search_by_body(batch):
    """Mark the skills whose body uses GitHub Actions syntax, actions, or variables."""
    body_keywords = [
        r"\bworkflow_(?:dispatch|call|run)\b",
        r"\bactions/(?:checkout|setup-[a-z0-9-]+|upload-artifact|download-artifact|cache)\b",
        r"\b(?:GITHUB_ACTIONS|GITHUB_WORKFLOW|GITHUB_WORKSPACE|GITHUB_OUTPUT)\b",
        r"\bgithub[\s_-]+actions?\b",
        # Workflow YAML keys at the start of a line, case-sensitive (m-i), so prose such as "On: Monday" does not match;
        # steps: is left out because Tekton, Argo, and other YAML formats use it too
        r"(?m-i:^\s*jobs:\s*$|^on:|^\s*runs-on:|^\s*-?\s*uses:\s*\S+@)",
    ]
    return pc.match_substring_regex(
        batch["content"], "|".join(body_keywords), ignore_case=True
    )


def search_by_workflow_path(batch):
    """Mark the skills whose description or body mentions the .github/workflows/ folder."""
    workflow_path = ".github/workflows/"
    # Look for the path in the description or the body; or_kleene counts an empty field as no match
    return pc.or_kleene(
        pc.match_substring(batch["description"], workflow_path, ignore_case=True),
        pc.match_substring(batch["content"], workflow_path, ignore_case=True),
    )


def search_by_file_name(batch):
    """Mark the skills whose folder name refers to GitHub Actions or CI/CD."""
    filenames = [
        r"github[\s_-]*actions?",
        r"github[\s_-]*workflows?",
        r"\bgha\b",
        r"ci-cd",
        # ci or cd as a whole word, so folders such as fix-ci, ci-triage, and ci also match
        r"\bci\b",
        r"\bcd\b",
    ]
    return pc.match_substring_regex(
        batch["path"], "|".join(filenames), ignore_case=True
    )


def search_by_command(batch):
    """Mark the skills whose description or body uses gh CLI commands for workflows and runs."""
    # Every gh run and gh workflow subcommand in the gh manual, so no real command is missed
    commands = r"\bgh\s+(?:run\s+(?:list|view|watch|rerun|download|cancel|delete)|workflow\s+(?:list|view|run|enable|disable))\b"
    # Look for a command in the description or the body; or_kleene counts an empty field as no match
    return pc.or_kleene(
        pc.match_substring_regex(batch["description"], commands, ignore_case=True),
        pc.match_substring_regex(batch["content"], commands, ignore_case=True),
    )


def search_by_failed_log_command(batch):
    """Mark the skills whose description or body reads failed run logs with gh run view --log-failed."""
    # gh run view, then --log-failed later on the same line (run id or other flags may sit between them)
    command = r"\bgh\s+run\s+view\b[^\n]*--log-failed\b"
    # Look in the description or the body; or_kleene counts an empty field as no match
    return pc.or_kleene(
        pc.match_substring_regex(batch["description"], command, ignore_case=True),
        pc.match_substring_regex(batch["content"], command, ignore_case=True),
    )


def main():
    parquets = step1_read_raw_datasets()
    found = []
    # Read the skills one batch at a time, so the whole dataset is never in memory
    for batch in parquets.to_batches():
        identified_by = step2_search_for_valid_skills(batch)
        # Keep only the skills at least one search found, with the names of those searches
        found.append(
            batch.append_column("identified_by", identified_by).filter(
                pc.greater(pc.list_value_length(identified_by), 0)
            )
        )
    # Save the extraction results to a new parquet file
    pq.write_table(
        pa.Table.from_batches(found),
        DATA_DIR / "processed" / "eligible_workflow_skills.parquet",
    )


if __name__ == "__main__":
    main()
