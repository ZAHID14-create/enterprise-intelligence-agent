# Internal Vendor Architecture & Security Review: European Fintech APIs

**Document Classification:** Internal — Procurement & Architecture Board  
**Review Date:** October 2025  
**Scope:** Adyen, Tink, TrueLayer, Stripe Europe, Yapily

## 1. Executive Summary

This internal memo summarizes architectural fit, security posture, and integration readiness for five candidate European fintech API providers supporting retail checkout, instant account-to-account (A2A) payments, and commercial lending risk assessments.

## 2. Adyen — Acquiring & Issuing

Adyen provides a unified global acquiring and embedded issuing platform headquartered in Amsterdam. Our EU Retail Checkout unit processes card payments over Adyen's Checkout API with an observed uptime of 99.994% against a 99.99% SLA. Security posture includes active PCI DSS Level 1, ISO/IEC 27001, and SOC 2 Type II certifications. Integration supports Python, Node.js, Java, Go, .NET, and PHP SDKs with webhook signature verification via HMAC-SHA256. Key open item: DORA ICT third-party risk addendum is currently under legal review.

## 3. Tink — Open Banking Aggregation

Tink (Stockholm) powers our Commercial Lending Risk pilot using Transactions, Income Check, and Risk Insights APIs. Observed uptime is 99.93% versus a 99.90% SLA. Tink holds active ISO/IEC 27001 and SOC 2 Type II certifications and operates under Swedish FSA PSD2 authorization (AISP/PISP). Enterprise integration exposes REST/OpenAPI specs with OAuth 2.0 consent lifecycle tracking. One open risk flag tracks refresh-latency variance on smaller regional banks.

## 4. TrueLayer — Instant Open Banking Payments

TrueLayer (London) is piloting UK/EEA instant account top-ups via the Payments API and PayDirect. It maintains dual authorization (FCA in the UK and Central Bank of Ireland in the EU) and holds active ISO/IEC 27001 and SOC 2 Type II certifications. Observed uptime is 99.96% versus a 99.95% SLA. Enterprise integration includes signed webhooks, idempotency keys, and official SDKs in Node.js, Python, Go, Java, and .NET. DORA readiness questionnaire is pending Q4 vendor audit review.

## 5. Yapily — Open Banking Gateway Risk Note

Our Treasury Cash Visibility contract with Yapily has been placed on **Renewal Hold** following two open risk flags: actual uptime averaged 99.88% (below the 99.90% SLA), and SOC 2 Type II documentation was not yet provided in the 2025 evidence pack (ISO/IEC 27001 is active).
