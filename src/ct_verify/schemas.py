"""Pydantic schemas for proof-carrying anomaly witnesses and docket entries."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

InvariantId = Literal[
    "INV-FLOW",
    "INV-BASE",
    "INV-AE",
    "INV-STAT",
    "INV-TEMP",
    "INV-DUP",
    "INV-SCHEMA",
    "INV-XREF-PUB",
]

SeverityTier = Literal["HARD_UNSAT", "STAT_CONTRADICTION", "SOFT_ANOMALY", "CLUSTER_SIGNAL", "XREF_MISMATCH"]

TriageStatus = Literal[
    "UNTRIAGED",
    "CONFIRMED_CORRUPTION",
    "LITERATURE_CONTAMINATION",
    "CONFIRMED_CONTRADICTION",
    "DOWNGRADED_PROTOCOL_EXPLAINED",
    "KNOWN_ERRATA",
    "KILLED_ARTIFACT",
]


class Witness(BaseModel):
    """Proof-carrying counterexample emitted by a formal invariant check."""

    witness_id: str
    invariant_id: InvariantId
    sub_rule: str
    severity_tier: SeverityTier
    severity_score: float = Field(ge=0.0, le=100.0)
    nct_id: str
    data_timestamp: str
    lead_sponsor: str | None = None
    phase: str | None = None
    enrollment_count: int | None = None
    overall_status: str | None = None
    results_first_post_date: str | None = None
    preconditions_verified: list[str] = Field(default_factory=list)
    json_paths: list[str] = Field(default_factory=list)
    observed_values: dict[str, Any] = Field(default_factory=dict)
    predicate_violated: str
    explanation: str
    magnitude: dict[str, Any] = Field(default_factory=dict)
    smtlib2_ref: str | None = None
    unsat_core: list[str] = Field(default_factory=list)
    linked_pmids_result: list[str] = Field(default_factory=list)
    related_nct_ids: list[str] = Field(default_factory=list)
    triage_status: TriageStatus = "UNTRIAGED"


class SponsorCluster(BaseModel):
    """Aggregated systematic ETL / coding anomaly cluster."""

    cluster_id: str
    invariant_id: InvariantId
    sub_rule: str
    group_key: str
    group_type: Literal["lead_sponsor", "responsible_party", "results_year", "fingerprint"]
    affected_nct_count: int
    total_tested_for_group: int | None = None
    failure_rate: float | None = None
    sample_nct_ids: list[str]
    total_enrollment: int = 0
    representative_witness_id: str
    notes: str = ""


class DocketEntry(BaseModel):
    """Ranked entry handed off from Wave 1 to the Wave 2 forensic swarm."""

    docket_id: str
    entry_type: Literal["single_witness", "cluster"]
    invariant_id: InvariantId
    sub_rule: str
    priority_score: float
    nct_ids: list[str]
    linked_pmids: list[str] = Field(default_factory=list)
    headline: str
    witness: Witness
    cluster: SponsorCluster | None = None
    red_team_questions: list[str] = Field(default_factory=list)


class LiteratureSource(BaseModel):
    """Verified external literature reference (PubMed, Europe PMC, arXiv, or web)."""

    source_type: Literal["pubmed", "europepmc", "arxiv", "clinicaltrials", "fda", "journal_web", "other"]
    identifier: str = Field(min_length=2, description="PMID, PMCID, arXiv ID, NCT ID, or DOI")
    url: str = Field(pattern=r"^https?://")
    title: str = Field(min_length=3)
    relevance: str = Field(min_length=5)


class ContaminationHit(BaseModel):
    """Downstream paper, review, guideline, or ML benchmark citing a corrupted/contradictory NCT record."""

    citing_source: LiteratureSource
    contaminated_claim: str = Field(min_length=10)
    impact_severity: Literal["high", "medium", "low"]


class Verdict(BaseModel):
    """Strict machine-validated Wave 2 forensic & red-team verdict schema."""

    docket_id: str = Field(pattern=r"^DK-\d{2}$")
    invariant_id: InvariantId
    sub_rule: str
    nct_ids: list[str] = Field(min_length=1)
    verdict: Literal[
        "CONFIRMED_CORRUPTION",
        "LITERATURE_CONTAMINATION",
        "CONFIRMED_CONTRADICTION",
        "DOWNGRADED_PROTOCOL_EXPLAINED",
        "KNOWN_ERRATA",
        "KILLED_ARTIFACT",
    ]
    confidence: Literal["high", "medium", "low"]
    investigator_worker: str = Field(min_length=2)
    red_team_worker: str = Field(min_length=2)
    verifier_worker: str | None = None
    verifier_status: Literal["PENDING", "APPROVED", "DISPUTED", "REVISED"] = "PENDING"
    live_api_checked_utc: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}T")
    live_api_urls: list[str] = Field(min_length=1)
    verbatim_evidence: list[str] = Field(min_length=1)
    smt_replayed: Literal["unsat_verified", "not_applicable", "failed"] = "not_applicable"
    red_team_falsification_attempts: list[str] = Field(min_length=1)
    contamination_hits: list[ContaminationHit] = Field(default_factory=list)
    literature_sources: list[LiteratureSource] = Field(default_factory=list)
    regression_test_needed: str | None = None
    summary: str = Field(min_length=20)

