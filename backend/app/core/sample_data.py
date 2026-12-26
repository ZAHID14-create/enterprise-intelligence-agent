"""Seed script for the internal read-only enterprise analytics SQLite database.

Contains structured enterprise procurement, vendor compliance, contract pricing,
and SLA performance records used by the read-only SQL tool for internal analysis.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SEED_SCHEMA = """
CREATE TABLE IF NOT EXISTS fintech_vendors (
    vendor_id INTEGER PRIMARY KEY,
    vendor_name TEXT NOT NULL UNIQUE,
    headquarters TEXT NOT NULL,
    primary_region TEXT NOT NULL,
    category TEXT NOT NULL,
    founded_year INTEGER,
    api_products TEXT NOT NULL,
    enterprise_tier_available INTEGER NOT NULL,
    sdk_languages TEXT NOT NULL,
    sandbox_available INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS vendor_pricing_tiers (
    pricing_id INTEGER PRIMARY KEY,
    vendor_id INTEGER NOT NULL,
    tier_name TEXT NOT NULL,
    pricing_model TEXT NOT NULL,
    base_monthly_eur REAL,
    per_txn_percent REAL,
    per_txn_fixed_eur REAL,
    minimum_commitment_eur REAL,
    notes TEXT,
    effective_date TEXT NOT NULL,
    FOREIGN KEY (vendor_id) REFERENCES fintech_vendors(vendor_id)
);

CREATE TABLE IF NOT EXISTS security_certifications (
    cert_id INTEGER PRIMARY KEY,
    vendor_id INTEGER NOT NULL,
    certification TEXT NOT NULL,
    scope TEXT NOT NULL,
    status TEXT NOT NULL,
    last_verified_date TEXT NOT NULL,
    FOREIGN KEY (vendor_id) REFERENCES fintech_vendors(vendor_id)
);

CREATE TABLE IF NOT EXISTS internal_contracts (
    contract_id INTEGER PRIMARY KEY,
    vendor_id INTEGER NOT NULL,
    business_unit TEXT NOT NULL,
    annual_spend_eur REAL NOT NULL,
    uptime_sla_percent REAL NOT NULL,
    actual_uptime_percent REAL NOT NULL,
    open_risk_flags INTEGER NOT NULL,
    renewal_date TEXT NOT NULL,
    review_status TEXT NOT NULL,
    FOREIGN KEY (vendor_id) REFERENCES fintech_vendors(vendor_id)
);

CREATE TABLE IF NOT EXISTS regulatory_coverage (
    reg_id INTEGER PRIMARY KEY,
    vendor_id INTEGER NOT NULL,
    framework TEXT NOT NULL,
    jurisdiction TEXT NOT NULL,
    coverage_status TEXT NOT NULL,
    audit_note TEXT,
    FOREIGN KEY (vendor_id) REFERENCES fintech_vendors(vendor_id)
);
"""


def seed_enterprise_database(db_path: str) -> None:
    """Create and seed enterprise_data.db idempotently."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SEED_SCHEMA)
        existing = conn.execute("SELECT COUNT(*) FROM fintech_vendors").fetchone()[0]
        if existing > 0:
            return

        vendors = [
            (1, "Adyen", "Amsterdam, Netherlands", "EU/Global", "Payment Acquiring & Embedded Finance", 2006,
             "Checkout API, Issuing, Platforms, Capital, Payouts", 1, "Python, Node.js, Java, Go, .NET, PHP", 1),
            (2, "Tink", "Stockholm, Sweden", "Europe", "Open Banking & Account Aggregation", 2012,
             "Transactions, Income Check, Risk Insights, Payment Initiation, Account Check", 1, "REST, OpenAPI, Python, Node.js, Java", 1),
            (3, "TrueLayer", "London, United Kingdom", "UK & EEA", "Open Banking & Instant Payments", 2016,
             "Payments API, Data API, Signup+, PayDirect, Mandates", 1, "REST, Webhooks, Node.js, Python, Go, Java, .NET", 1),
            (4, "Stripe Europe", "Dublin, Ireland", "EU/Global", "Payments Infrastructure & Billing", 2010,
             "Payments, Connect, Billing, Radar, Treasury, Identity", 1, "Python, Node.js, Java, Go, Ruby, .NET, PHP", 1),
            (5, "Yapily", "London, United Kingdom", "UK & EU", "Enterprise Open Banking Infrastructure", 2017,
             "Account Information, Payment Initiation, Variable Recurring Payments, Bulk Payments", 1, "REST, OpenAPI, Java, Node.js, Python", 1),
        ]
        conn.executemany(
            "INSERT INTO fintech_vendors VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", vendors
        )

        pricing = [
            (1, 1, "Interchange++ Enterprise", "interchange_plus_plus", 0, 0.60, 0.11, 25000,
             "Internal procurement benchmark; volume discounts apply above 10M EUR annual GMV", "2025-10-01"),
            (2, 2, "Growth API Bundle", "tiered_monthly_plus_usage", 3500, 0.00, 0.18, 42000,
             "Bundled AIS/PIS calls for pilot BU; overage billed per unique account refresh", "2025-09-15"),
            (3, 2, "Enterprise Custom", "annual_commit_tiered", 8500, 0.00, 0.12, 102000,
             "Includes dedicated TAM, SLA credits, and custom bank connectivity requests", "2025-09-15"),
            (4, 3, "Scale Payments", "per_transaction_tiered", 2000, 0.20, 0.05, 36000,
             "Pay-by-bank EEA/UK internal pilot estimate; capped fee options on high-value settlements", "2025-11-01"),
            (5, 4, "Standard EU Cards", "blended_per_transaction", 0, 1.50, 0.25, 0,
             "Standard published EEA card rate reference; custom IC++ available at enterprise scale", "2025-10-20"),
            (6, 5, "Enterprise Direct", "annual_platform_plus_volume", 6000, 0.00, 0.09, 72000,
             "No consumer-facing brand overlay; enterprise whitelabel open banking connectivity", "2025-08-30"),
        ]
        conn.executemany(
            "INSERT INTO vendor_pricing_tiers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", pricing
        )

        certs = [
            (1, 1, "PCI DSS Level 1", "Card payment processing", "Active", "2025-09-10"),
            (2, 1, "ISO/IEC 27001", "Global ISMS", "Active", "2025-08-22"),
            (3, 1, "SOC 2 Type II", "Security & Availability", "Active", "2025-07-15"),
            (4, 2, "ISO/IEC 27001", "Open Banking Platform", "Active", "2025-09-01"),
            (5, 2, "SOC 2 Type II", "Security & Confidentiality", "Active", "2025-06-30"),
            (6, 3, "ISO/IEC 27001", "Payments & Data APIs", "Active", "2025-10-05"),
            (7, 3, "SOC 2 Type II", "Security & Availability", "Active", "2025-08-18"),
            (8, 4, "PCI DSS Level 1", "Payments Infrastructure", "Active", "2025-10-01"),
            (9, 4, "ISO/IEC 27001", "Cloud Infrastructure & APIs", "Active", "2025-09-12"),
            (10, 5, "ISO/IEC 27001", "Open Banking Gateway", "Active", "2025-07-25"),
        ]
        conn.executemany(
            "INSERT INTO security_certifications VALUES (?, ?, ?, ?, ?, ?)", certs
        )

        contracts = [
            (1, 1, "EU Retail Checkout", 420000, 99.99, 99.994, 0, "2027-03-31", "Preferred"),
            (2, 2, "Commercial Lending Risk", 145000, 99.90, 99.93, 1, "2026-12-31", "Under Review"),
            (3, 3, "UK/EU Instant Top-Ups", 98000, 99.95, 99.96, 1, "2027-01-15", "Pilot Active"),
            (4, 4, "SaaS Subscription Billing", 310000, 99.99, 99.995, 0, "2027-06-30", "Approved"),
            (5, 5, "Treasury Cash Visibility", 76000, 99.90, 99.88, 2, "2026-11-30", "Renewal Hold"),
        ]
        conn.executemany(
            "INSERT INTO internal_contracts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", contracts
        )

        regulatory = [
            (1, 1, "PSD2 / SCA", "EEA", "Compliant", "Full banking license in EU and acquiring coverage"),
            (2, 1, "GDPR", "EEA/UK", "Compliant", "EU data residency controls documented in DPA"),
            (3, 1, "DORA Readiness", "EU", "In Progress", "Vendor ICT third-party risk addendum under legal review"),
            (4, 2, "PSD2 (AISP/PISP)", "EEA", "Compliant", "Licensed under Swedish FSA (Finansinspektionen)"),
            (5, 2, "GDPR", "EEA/UK", "Compliant", "Consent lifecycle logging integrated"),
            (6, 3, "PSD2 / UK Open Banking", "EEA/UK", "Compliant", "Dual EU (Central Bank of Ireland) and UK (FCA) authorization"),
            (7, 3, "DORA Readiness", "EU", "Under Review", "Security questionnaire requested for Q4 vendor audit"),
            (8, 4, "PSD2 / SCA", "EEA", "Compliant", "Authorized e-money institution in Ireland"),
            (9, 4, "GDPR", "EEA/UK", "Compliant", "Standard Contractual Clauses and EU processing options"),
            (10, 5, "PSD2 (AISP/PISP)", "EEA/UK", "Compliant", "Direct API enterprise coverage across major EU banks"),
        ]
        conn.executemany(
            "INSERT INTO regulatory_coverage VALUES (?, ?, ?, ?, ?, ?)", regulatory
        )
        conn.commit()
    finally:
        conn.close()
