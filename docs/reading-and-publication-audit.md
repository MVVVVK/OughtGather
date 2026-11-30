# Reading and publication audit

## Daily editions

The publication gate captures one Beijing timestamp. Its date is used for the EPUB file and title and the same timestamp is used for the encrypted backup's archive identity, even if the run crosses midnight. Each new generation receives a new EPUB UUID. Retrying the encrypted backup sends the original bytes and archive identity, including for older backups made before this change.

WebDAV continues to keep verified `latest.epub`, `latest.previous.epub`, and timestamp-and-SHA archives. A verified `OughtGather_YYYY-MM-DD.epub` copy in the WebDAV root provides an easy download; these daily copies are not removed by archive retention and require manual removal when no longer needed. Existing archives remain readable. A same-day forced republication replaces the daily copy with the newest verified archive when the existing daily copy can be matched to a retained archive. An older retry never rolls back `latest` or a known newer daily copy. If the archive corresponding to an existing daily copy has already been cleaned, it is preserved rather than guessing its order. A historical retry can restore a missing daily copy from the newest retained archive for that date. Archive cleanup retains its existing date-based policy and exempts the edition being retried. The daily copy has the same staging and read-back verification as other WebDAV files; an error leaves the encrypted backup for retry.

## AI editor

Reports from runs 46077015116, 46196958881, and 46318119164 show `invalid_model_output` at `topic_grouping`: two completed responses each failed local validation, exhausting the existing retry. The successful comparison 45905187829 also had a local validation failure but its second grouping response passed; audit and selection then completed. The reports do not include the rejected fields or response body; job logs do not identify the failed validation rule. Consequently the precise cause cannot be established from retained evidence, and neither an API balance problem nor a network failure is supported. The AI editor is shadow-only here and runs after delivery. No model, selection, budget or retry change is proposed; a future investigation needs privacy-preserving validation diagnostics, followed by human review, without logging article text or secrets.

## Scheduling

GitHub's native cron and the Cloudflare Worker both target 06:30 Beijing; the Worker also checks at 07:00. The shared concurrency group and verified daily marker suppress duplicate delivery after a successful publication, but do not make the triggers a single scheduler. Four successful days are encouraging but insufficient alone to establish long-term reliability. Keep GitHub schedule as a fallback for now; consider removing it only after a longer monitored period and an agreed alert/recovery process. No scheduling configuration is changed in this PR.

## Rollback and acceptance

Revert this PR and redeploy the previous main revision if needed. Existing archives, daily copies, encrypted backups and dedup records should be retained; reverting does not delete them. Verify both sample EPUBs on Ocean 6 Pro and KOReader, including external-link navigation, before accepting. The example domains and article text are fictional, and the EPUBs do not contain production articles.
