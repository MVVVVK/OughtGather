# Reading and publication audit

## Daily editions

The publication gate captures one Beijing timestamp. Its date is used for the EPUB file and title and the same timestamp is used for the encrypted backup's archive identity, even if the run crosses midnight. Each new generation receives a new EPUB UUID. Retrying the encrypted backup sends the original bytes and archive identity, including for older backups made before this change.

WebDAV keeps verified `latest.epub`, `latest.previous.epub`, and timestamp-and-SHA archives. A dated `OughtGather_YYYY-MM-DD.epub` in the WebDAV root provides an easy download. Both archives and dated copies default to three Beijing calendar days including today; `WEBDAV_RETENTION_DAYS` overrides this (1–3650). Cleanup runs only after the newest edition has been delivered and verified; historical or idempotent retries do not initiate cleanup. A run crossing midnight uses the captured publication day for its identity and the current Beijing day for the retention cutoff.

Cleanup only considers direct children with strict valid names; it verifies archive hashes and deletes a dated copy only if it matches a verified retained archive. Unmatched or corrupt files are preserved and a cleanup warning is recorded; files without provable ownership can therefore remain past retention. A failure to clean up is reported without undoing a successful delivery. `latest.epub`, `latest.previous.epub`, encrypted backups, dedup history and AI memory are outside cleanup.

Before changing a dated copy, the uploader compares it with retained archives. A verified older copy can be updated to the newest verified edition for that day; an older retry cannot roll it back. An unmatched structurally valid EPUB is reported as `daily_unknown`, and a structurally invalid EPUB as `daily_corrupt`; both are preserved and delivery fails without cleanup. A valid EPUB may still be damaged in ways structural checks do not prove, so `daily_unknown` does not assert that it is healthy. Resolve it manually after backing it up and verifying the correct edition. On failure, the encrypted backup remains available for retry.

## AI editor

Reports from runs 46077015116, 46196958881, and 46318119164 show `invalid_model_output` at `topic_grouping`: two completed responses each failed local validation, exhausting the existing retry. The successful comparison 45905187829 also had a local validation failure but its second grouping response passed; audit and selection then completed. The reports do not include the rejected fields or response body; job logs do not identify the failed validation rule. Consequently the precise cause cannot be established from retained evidence, and neither an API balance problem nor a network failure is supported. The AI editor is shadow-only here and runs after delivery. No model, selection, budget or retry change is proposed; a future investigation needs privacy-preserving validation diagnostics, followed by human review, without logging article text or secrets.

## Scheduling

GitHub's native cron and the Cloudflare Worker both target 06:30 Beijing; the Worker also checks at 07:00. The shared concurrency group and verified daily marker suppress duplicate delivery after a successful publication, but do not make the triggers a single scheduler. Four successful days are encouraging but insufficient alone to establish long-term reliability. Keep GitHub schedule as a fallback for now; consider removing it only after a longer monitored period and an agreed alert/recovery process. No scheduling configuration is changed in this PR.

## Rollback and acceptance

Revert this PR and redeploy the previous main revision if needed. Existing archives, daily copies, encrypted backups and dedup records should be retained; reverting does not delete them. Verify both sample EPUBs on Ocean 6 Pro and KOReader, including external-link navigation, before accepting. The example domains and article text are fictional, and the EPUBs do not contain production articles.
