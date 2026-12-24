# Daily updates

The maintainer’s PC checks RamyAura’s regular YouTube uploads using a **Codex scheduled task at 06:00 Europe/London**. The task continues the existing **RamyAI chat** and reports its result there; it does not create a new chat each day. The PC’s time zone is Europe/London, so the schedule follows UK daylight-saving changes. Codex may add a small scheduling delay. The PC must be awake and the Codex desktop app must be running; the task does not wake or power on the PC. Livestreams and Shorts are excluded. See the official scheduling documentation: https://learn.chatgpt.com/codex/automations

## What happens

1. Acquire a single-run lock, refresh a dedicated Git checkout and validate the published edition.
2. Compare channel video IDs with the published source catalogue. With no new uploads, finish without a transcription request or commit.
3. Freeze a resumable batch, save its original audio and a temporary playable video, and transcribe with the model configured in the processing archive’s `ramyaura-batch.toml`. Before changing models for future uploads, finish or reconcile any pending batch and check the configured per-minute price used by the spending ledger. Successful responses are reused. Requests with an uncertain outcome require inspection before another paid attempt.
4. Apply the spelling and context checks in [scripts/reading_rules.py](scripts/reading_rules.py) to the original GPT wording. For ambiguous champion names, look for both a gameplay cue and the champion’s name in the same upload. For “in this”, require specific stealth cues and preserve ordinary phrases such as “in this bush”. Flag unresolved candidates for review. Automatic additions retain the original wording and the label `automated_ingestion_not_editorially_reviewed`. Edits based on listening to a particular clip apply only to that occurrence.
5. Use the creator’s numbered game chapters when they start at zero, name an opponent in every game and each contain a full transcript passage. Otherwise a numbered list needs editorial classification. For uploads without numbered game chapters, the existing single-game rule requires an opponent and lane in the description. Recordings without an established opponent appear under their original title. Only passages wholly inside a game appear in its opponent filter.
6. Build the addition in a staging directory, preserving existing transcripts, glossary entries and editorial decisions. Replay every correction, check review spans, compare the wording and review flags of each Markdown passage with the corpus, and validate hashes, links, counts and publication privacy. Run the same tests and Pages build as GitHub before changing the publication checkout. The reader tests check that every catalogued game names its opponent and links to a passage inside that game. A failure leaves the saved transcripts available for the next attempt.
7. Inspect the staged file set and diff, make an **unsigned commit**, push without force, and verify the remote revision. The runner then discards that run’s staging copy and reports the number of new videos and the published total. A failed push keeps its staging copy and can resume without transcribing again. Concurrent changes stop publication for inspection rather than being overwritten.
8. After verified publication, delete the completed uploads’ local video payloads, including video download attempts and partial copies. Each executing run also catches up video cleanup for earlier successful publications, even if there are no new uploads. Unpublished uploads retain their video files for recovery. Discovery-only runs do not delete files.

Original audio, transcripts, API responses, captions, extracted images, source metadata, video checksums and the spending ledger are retained. The local `data/automation/video-cleanup.json` journal records deletion intent and completion so cleanup can resume safely after an interruption. Historical audits describe the files checked at publication time; after cleanup, a fresh full media audit or local video playback requires downloading the video again. Text validation and normal daily updates do not require the deleted videos. Audio and text still consume some additional space over time; the free-space reserve continues to apply.

The workflow keeps the original **$30 cumulative transcription ceiling**, including earlier runs, and a **20 GiB free-space reserve**. It does not buy credit or enable top-ups. Exhaustion stops paid work and triggers a notification; continuing requires an explicit budget decision. Codex runs through the maintainer’s existing ChatGPT sign-in; its orchestration is not configured to use the transcription API key. The Python runner’s local search, validation and publication do not make model calls.

If OpenAI rejects transcription because credits or API quota are exhausted, the failure alert explicitly tells the maintainer to check the API balance and project spending limit. Reaching the local cumulative spending cap produces a separate, explicit alert. Both use KDE Connect, retain saved progress and leave paid transcription stopped. A temporary rate limit is not described as exhausted credit. The last-run record includes whether KDE Connect accepted the alert; if the phone is unreachable, the failed notification is also logged.

New transcript timestamps identify the submitted audio chunks, which may cover several minutes or an entire small audio file. They are not sentence-level timings. The process does not automatically revise the gameplay glossary or turn historical advice into current-patch recommendations.

## Operation

This public repository is the text edition. The scheduled runner also requires the maintainer’s existing processing archive, installed Python environment, saved source/reference data and cost ledger. Credentials stay in that archive’s ignored configuration and the local Git credential setup; they are not published here. The archive is passed explicitly with `--archive`.

The processing archive passes `--cookies-from-browser firefox` explicitly on every yt-dlp invocation, including channel discovery, metadata, captions and media downloads. This reads the current local Firefox cookie store even though unrelated yt-dlp configuration is ignored; no reusable cookie export is saved in the archive or published. If YouTube still requires verification, open the affected video in the usual Firefox profile and check its sign-in/playback state before retrying. Failure alerts direct the maintainer back to the existing RamyAura Codex chat: the background script does not start a separate conversation. See the [yt-dlp cookie instructions](https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp).

```sh
# Discover and estimate only; no paid requests or publication.
python scripts/daily_update.py --archive /path/to/processing-archive

# Execute a resumable update within the existing cumulative budget.
python scripts/daily_update.py --archive /path/to/processing-archive --execute

# Inspect the most recent outcome in the processing archive.
cat /path/to/processing-archive/data/automation/last-run.json
```

In Codex, open **Scheduled** to inspect or pause **RamyAura daily update**, and open the existing **RamyAI chat** to see each run’s report. Every scheduled run reports its check time and outcome there, including checks that find no new uploads. Successful additions and errors also use KDE Connect; checks with no new uploads do not send a phone notification. Insufficient-credit alerts direct the maintainer to this same chat. If a problem requires human verification or a budget decision, the task stops the dependent work and alerts the phone.

The local scheduled-task configuration is `automations/ramyaura-daily-update/automation.toml` under the maintainer’s Codex home directory. It uses `kind = "heartbeat"`, targets the existing RamyAI thread and repeats with `FREQ=DAILY;BYHOUR=6;BYMINUTE=0;BYSECOND=0`. The old `ramyaura-daily.timer` is disabled to avoid duplicate automatic runs. Its service and saved journal remain available for historical inspection, but the Codex task invokes the Python runner directly.

The processing archive’s `data/automation/last-run.json` records the last runner outcome, `active.json` records unfinished work, and `repository/` is the dedicated publication checkout. A separate lock prevents overlapping invocations. Inspect these records and the same-chat report if the phone is unreachable. A manual invocation of the executing command above uses the same checkpoints, spending checks and cleanup logic as a scheduled run.

A separate personal checkout is not modified by the scheduled job. Pull from GitHub there when you want the newly published files. Do not remove the cost ledger or source checkpoints to resolve an error; that would lose the information needed for safe cache reuse and spending enforcement.
