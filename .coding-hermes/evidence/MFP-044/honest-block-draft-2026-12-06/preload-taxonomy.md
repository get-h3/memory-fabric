# Project preload taxonomy

Every preload record must declare these fields: `kind`, `domain`, `source`,
`status`, `revision`, `effective_at`, `supersedes`, and `owner`. They describe,
respectively, the explicit classification, subject area, traceable source,
verification state, positive revision, effective timestamp, previous record
identifier, and responsible owner. Missing provenance or an unverifiable claim
must not be treated as verified.

The kind vocabulary is `prd`, `spec`, `decision`, `completed`, `lesson`,
`probe-result`, and `unclassified`. An unknown or absent kind is
`unclassified`; never infer a kind from prose. A completed board row can be
classified from its explicit board status only after its board identifier and
commit are verified.

The existing scoped-record protocol has a different closed kind enum. A
preload cannot label a wire record `completed` through that contract without a
compatible server capability; the preflight must refuse rather than silently
translate the classification and claim conformance. The plugin does not change
server storage or server verbs.
