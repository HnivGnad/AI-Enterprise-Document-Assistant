# Enterprise synthetic corpus v1

The dataset contains 216 fictional English document bodies, balanced across six categories.
The original text was written for this project and is released as CC0-1.0.
The source file records 72 families, with three separately worded examples per family.
Each generated row records the original-fictional provenance, family, language, dataset
version, label ID, license, and SHA-256 of the text. The entire corpus is synthetic.
No third-party text, real organizations, personal records, or source URLs are included.

Rebuild the raw manifest with `uv run --locked python -m ml.datasets.corpus`.
The module prints the source hash, counts, exact duplication, missing text, and length
distribution. The source and label order are versioned together.

| ID | Label | Primary intent |
|---|---|---|
| 0 | Human Resources | Employment, performance, benefits, or workforce development |
| 1 | Finance | Accounting, payment, funding, or financial reporting |
| 2 | Information Technology | Operation, engineering, or support of technical systems |
| 3 | Legal & Compliance | Legal rights, regulatory obligations, investigations, or compliance approvals |
| 4 | Operations | Production, physical inventory, logistics, or field service delivery |
| 5 | General Administration | Office coordination, facilities, meetings, and correspondence |

Use the action and accountable function to resolve overlaps. Expense reimbursement belongs
to Finance, benefits enrollment to Human Resources, commercial shipment dispatch to
Operations, export authorization to Legal & Compliance, and office itinerary booking to
General Administration. A personnel grievance routes to Human Resources when the action is
employee relations. A regulatory investigation routes to Legal & Compliance when the action
is formal evidence handling or external reporting.

The author assigned labels at the family level using this guide. Independent annotation and
agreement measurements are unavailable. The texts are short, single-purpose vignettes with
clean language and balanced classes. They omit scanning noise, long mixed-purpose documents,
real organizational vocabulary, and natural class frequencies. Metrics on these examples
describe this corpus only.

## Partitions and leakage audit

The frozen manifest assigns whole families per label using a SHA-256 ordering
seeded with 42. The train, validation and test sets contain 144, 36 and 36
documents, respectively (24, 6 and 6 per label). Each document is one sample.
Assignments precede any tokenization or chunking. The manifest records the
label map and text hashes and can be verified with
`uv run --locked python -m ml.datasets.splits`.

The audit checked 11,664 cross-split pairs for identical normalized token
sequences and near duplicates using case-folded word Jaccard at a 0.50 cutoff.
The maximum observed similarity was 0.35. This measure detects lexical
similarity and can miss closely related paraphrases.
