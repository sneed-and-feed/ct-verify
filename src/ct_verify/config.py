"""Configuration and constants for ct-verify."""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
RAW_PROTO_DIR = RAW_DIR / "proto"
RAW_RESULTS_DIR = RAW_DIR / "results"
RAW_EDGE_DIR = RAW_DIR / "edge"
DB_DIR = DATA_DIR / "db"
DUCKDB_PATH = DB_DIR / "ct_verify.duckdb"
WITNESS_DIR = ROOT_DIR / "witnesses"
VERDICTS_DIR = ROOT_DIR / "verdicts"
SCHEMAS_DIR = ROOT_DIR / "schemas"
DOCS_DIR = ROOT_DIR / "docs"

# Official skill wrapper scripts (enforced polite rate limits)
SKILLS_ROOT = Path("/opt/antigravity/plugins/scientific-literature/skills")
CT_SCRIPT = SKILLS_ROOT / "clinical_trials_database/scripts/clinical_trials_api.py"
PUBMED_SCRIPT = SKILLS_ROOT / "pubmed_database/scripts/pubmed_api.py"
EUROPEPMC_SCRIPT = SKILLS_ROOT / "literature_search_europepmc/scripts/europepmc_api.py"
ARXIV_SCRIPT = SKILLS_ROOT / "literature_search_arxiv/scripts/search_arxiv.py"

CT_BASE_URL = "https://clinicaltrials.gov/api/v2"
CT_QPS = 1.0

# Protocol-only fields for Pass A (all ~617K studies)
PROTO_FIELDS = ",".join([
    "HasResults",
    "NCTId",
    "NCTIdAlias",
    "BriefTitle",
    "Organization",
    "OverallStatus",
    "LastKnownStatus",
    "StartDateStruct",
    "PrimaryCompletionDateStruct",
    "CompletionDateStruct",
    "StudyFirstSubmitDate",
    "StudyFirstSubmitQCDate",
    "StudyFirstPostDateStruct",
    "ResultsFirstSubmitDate",
    "ResultsFirstSubmitQCDate",
    "ResultsFirstPostDateStruct",
    "DispFirstSubmitDate",
    "DispFirstPostDateStruct",
    "LastUpdatePostDateStruct",
    "LeadSponsor",
    "ResponsibleParty",
    "ConditionsModule",
    "StudyType",
    "Phase",
    "EnrollmentInfo",
    "Sex",
    "MinimumAge",
    "MaximumAge",
    "HealthyVolunteers",
    "StdAge",
    "SecondaryIdInfo",
    "ReferencesModule",
    "DesignModule",
])

# Full verification fields for Pass B (all ~81.5K hasResults=true studies)
# Drops bulky free-text descriptions/locations while keeping full ResultsSection
RESULTS_FIELDS = ",".join([
    "HasResults",
    "NCTId",
    "IdentificationModule",
    "StatusModule",
    "SponsorCollaboratorsModule",
    "ConditionsModule",
    "DesignModule",
    "ArmsInterventionsModule",
    "OutcomesModule",
    "EligibilityModule",
    "ReferencesModule",
    "DerivedSection",
    "ResultsSection",
])

PROTO_PAGE_SIZE = 1000
RESULTS_PAGE_SIZE = 200
