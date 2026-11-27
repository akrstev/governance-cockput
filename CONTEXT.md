# Data Governance Monitoring

A cockpit giving a central Data Governor a 360° view of the health of the data mesh estate as
recorded in Collibra.

## Language

**Data Governor**:
The central person responsible for governance quality across the whole estate. The cockpit's user.

**Data Product**:
A Collibra asset representing a product in the data mesh. Exposes one or more Product Ports.

**Owner**:
The Collibra "Owner" responsibility on a Data Product, naming who is accountable for it. Every
Finding is attributed to the Owner of the Data Product it concerns, even when the Finding is
about one of its ports, metrics or contracts.
_Avoid_: Data Product Owner (not the role name used in Collibra)

**Product Port**:
A Collibra asset through which exactly one Data Product (its exposing product) offers data to
consumers. Another Data Product that consumes it records the port as one of its inputs. "Input"
is a role a port plays for a consuming product, not a different kind of port.
_Avoid_: output port, input port as separate asset types

**Input**:
A Product Port of another Data Product that a Data Product consumes. The consuming product is
downstream of the port's exposing product.
_Avoid_: source (ambiguous with source-aligned products and source systems)

**DQ Metric**:
A Collibra data quality metric asset linked directly to a Product Port. Only the direct
Product Port → DQ Metric link counts; metrics reachable only via technical assets do not.

**Status**:
The Collibra lifecycle status of an asset: Development, Test, Pre-Production, Production, or a
decommissioning status. For a DQ Metric, its Status indicates the environment it was produced in.

**Live Status**:
Test, Pre-Production or Production. Excludes Development and all decommissioning statuses.
_Avoid_: "not in development" (ambiguous about decommissioned assets)

**Unmonitored Port**:
A Product Port with a Live Status that has no DQ Metric linked to it. The port's own Status
decides this, not its Data Product's.

**Status Mismatch**:
A Product Port in Production linked to at least one DQ Metric whose Status is anything other
than Production (e.g. Test, Development, or a decommissioning status). Ports in other statuses
are not checked.

**Governance Check**:
One named rule the cockpit evaluates across the estate (e.g. Unmonitored Port, Status Mismatch,
Contract Misalignment, Description Audit). Run on demand, not on a schedule.

**Finding**:
One violation of one Governance Check by one asset (or, for the Distinctness Check, one pair of
assets) in one run. Every Governance Check reports in
this same shape, so the cockpit can count, filter and compare them uniformly. A Contract
Misalignment yields one Finding per mismatched field or port, not one per contract.
_Avoid_: issue, error, alert

**Severity**:
Every Finding is a Fail (a rule is clearly broken) or a Warning (a description has at least one
criterion Partly met and none Not met). Only the Description Audit produces Warnings.

**Dummy Reader**:
A person who has never seen the data and knows nothing about it. A description is good only if a
Dummy Reader understands it from the text alone.
_Avoid_: "dummy" meaning a placeholder or template

**Contract Misalignment**:
A Governance Check flagging a Data Contract whose manifest purpose or limitations differ from the
contract's Description or Limitation in Collibra, or from the Description of a Product Port it
governs, or whose manifest cannot be read.

**Lookalike Pair**:
Two assets a Dummy Reader could confuse: Data Product ↔ Data Product, Product Port ↔ Product
Port of different products, or Product Port ↔ Data Product. Detected by similar names and
descriptions, by one being an Input of the other, or by both sharing an Input.
Assets of any Status are considered.

**Distinctness Check**:
A Governance Check that flags a Lookalike Pair whose descriptions do not make clear how the two
differ and which one to choose. Similarity alone is not a Finding; unexplained similarity is.
Sharing Inputs is normal and is not a Finding on its own. A Distinctness Finding concerns a pair,
so it is shown under both Data Products involved and attributed to both Owners.

**Description Audit**:
An AI-evaluated Governance Check that judges whether a Data Product's or Product Port's
description is understandable to a Dummy Reader, against a fixed set of criteria. For a Data
Product: what it does and what need it serves; who it is for; free of unexplained acronyms and
jargon; says more than the title, with no placeholder or template text; does not contradict the
product's own metadata (its category, and the number and names of its ports). For a Product Port: what
data it exposes and at what granularity; its scope (time, geography, entities); format or access
method and refresh frequency; how it differs from the product's other ports. Produces a verdict
per criterion with a short explanation of what is missing. It does not rewrite descriptions.
Applies to every Data Product and Product Port regardless of Status. An empty description fails
without evaluation. Each criterion is Met, Partly met or Not met; a description passes when no
criterion is Not met, and Partly met is a warning. A product with a single port meets the
"differs from other ports" criterion by default. A verdict is reused until the description text,
the criteria or the model change.
