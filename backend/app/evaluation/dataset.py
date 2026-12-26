"""Representative enterprise research evaluation dataset."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EvaluationTestCase:
    case_id: str
    category: str
    question: str
    retrieved_contexts: list[str]
    expected_answer: str
    candidate_answer: str


def get_default_eval_cases() -> list[EvaluationTestCase]:
    """Curated enterprise evaluation benchmark covering pricing, security, compliance, and SQL."""
    return [
        EvaluationTestCase(
            case_id="EVAL-01",
            category="pricing",
            question="Compare the internal procurement pricing tiers for Adyen and TrueLayer.",
            retrieved_contexts=[
                "Internal SQL: Adyen Interchange++ Enterprise tier has 0 EUR base monthly fee, 0.60% + 0.11 EUR per transaction, and 25,000 EUR minimum commitment.",
                "Internal SQL: TrueLayer Scale Payments tier has 2,000 EUR base monthly fee, 0.20% + 0.05 EUR per transaction, and 36,000 EUR minimum commitment.",
            ],
            expected_answer=(
                "Adyen uses an Interchange++ Enterprise model (0 EUR monthly base, 0.60% + 0.11 EUR per transaction, 25,000 EUR minimum commitment), "
                "while TrueLayer Scale Payments charges 2,000 EUR monthly base, 0.20% + 0.05 EUR per transaction, with a 36,000 EUR minimum commitment."
            ),
            candidate_answer=(
                "According to the internal procurement table, Adyen Interchange++ Enterprise has no base monthly fee, charges 0.60% + 0.11 EUR per transaction, "
                "and requires a 25,000 EUR minimum commitment. TrueLayer Scale Payments charges a 2,000 EUR base monthly fee plus 0.20% + 0.05 EUR per transaction with a 36,000 EUR minimum commitment."
            ),
        ),
        EvaluationTestCase(
            case_id="EVAL-02",
            category="security_compliance",
            question="Which security certifications are recorded as Active for Adyen and Tink?",
            retrieved_contexts=[
                "Adyen holds Active certifications for PCI DSS Level 1 (Card payment processing), ISO/IEC 27001 (Global ISMS), and SOC 2 Type II (Security & Availability).",
                "Tink holds Active certifications for ISO/IEC 27001 (Open Banking Platform) and SOC 2 Type II (Security & Confidentiality).",
            ],
            expected_answer=(
                "Adyen holds Active PCI DSS Level 1, ISO/IEC 27001, and SOC 2 Type II certifications. Tink holds Active ISO/IEC 27001 and SOC 2 Type II certifications."
            ),
            candidate_answer=(
                "Adyen has Active PCI DSS Level 1, ISO/IEC 27001, and SOC 2 Type II certifications. Tink has Active ISO/IEC 27001 and SOC 2 Type II certifications."
            ),
        ),
        EvaluationTestCase(
            case_id="EVAL-03",
            category="regulatory",
            question="What is the PSD2 and DORA readiness status of TrueLayer compared with Adyen?",
            retrieved_contexts=[
                "Adyen regulatory coverage: PSD2 / SCA is Compliant across EEA; GDPR is Compliant; DORA Readiness is In Progress with vendor ICT third-party risk addendum under legal review.",
                "TrueLayer regulatory coverage: PSD2 / UK Open Banking is Compliant via Central Bank of Ireland and FCA authorizations; DORA Readiness is Under Review awaiting Q4 security questionnaire.",
            ],
            expected_answer=(
                "Both Adyen and TrueLayer are PSD2 compliant. For DORA readiness, Adyen is In Progress (ICT risk addendum under legal review) while TrueLayer is Under Review pending a Q4 security questionnaire."
            ),
            candidate_answer=(
                "Both vendors are PSD2 compliant. Adyen's DORA readiness is In Progress with legal reviewing its ICT risk addendum, whereas TrueLayer's DORA readiness is Under Review pending a Q4 security questionnaire."
            ),
        ),
        EvaluationTestCase(
            case_id="EVAL-04",
            category="risk_management",
            question="Which internal fintech contract has the highest number of open risk flags and lowest actual uptime?",
            retrieved_contexts=[
                "Internal contracts summary: Adyen EU Retail Checkout 99.994% uptime (0 flags), Tink Commercial Lending Risk 99.93% (1 flag), TrueLayer UK/EU Instant Top-Ups 99.96% (1 flag), Stripe Europe SaaS Billing 99.995% (0 flags), Yapily Treasury Cash Visibility 99.88% (2 flags, Renewal Hold).",
            ],
            expected_answer=(
                "Yapily (Treasury Cash Visibility contract) has the highest open risk flags (2) and the lowest actual uptime (99.88%), and is currently on Renewal Hold."
            ),
            candidate_answer=(
                "Yapily's Treasury Cash Visibility contract shows 2 open risk flags and 99.88% actual uptime—below its SLA—and its review status is Renewal Hold."
            ),
        ),
    ]
