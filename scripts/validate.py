"""Validate the public transcript edition without network or model calls."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import html
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

from concept_search import CHANNEL_ID, validate as validate_concepts


ROOT = Path(__file__).resolve().parents[1]
SITE_FILES = {
    "site/index.html", "site/page.html", "site/glossary.html", "site/study.html", "site/transcript.html",
    "site/style.css", "site/library.js", "site/reader.js", "site/search.js", "site/glossary.js",
    "site/mark.svg", ".github/workflows/pages.yml",
}
SITE_IMAGES = {"site/scout.webp", "site/portraits.webp"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def records(name):
    return [json.loads(line) for line in (ROOT / "data" / name).read_text().splitlines()]


def private_fields(value, location):
    forbidden = {"request_id", "api_key", "access_token", "refresh_token", "password", "cookies", "cookie", "archive_paths_relative_to_project", "verbatim_user_text", "manifest_path"}
    if isinstance(value, dict):
        require(not forbidden.intersection(value), f"Private metadata field at {location}")
        if "path" in value:
            require(value["path"] == "data/visual-captions.jsonl", f"Unpublished path at {location}")
        for key, item in value.items():
            private_fields(item, location + "." + key)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            private_fields(item, location + f"[{i}]")


def check_transcript(document, passages):
    """The GitHub reader and Pages search must show the same corrected words."""
    sections = document.split('<a id="p-')[1:]
    require(len(sections) == len(passages), "Transcript passage count differs from data")
    for section, row in zip(sections, passages):
        key, _, body = section.partition('"></a>')
        require(key == row['chunk_key'], f"Missing or misplaced transcript anchor for {row['chunk_key']}")
        lines = body.splitlines()
        quoted = [line[2:] for line in lines if line.startswith('> ')]
        escaped = [re.sub(r"([\\`*\[\]_])", r"\\\1", html.escape(part, quote=False))
                   for part in row['text'].strip().splitlines()]
        require(quoted == escaped, f"Transcript wording differs from corpus at {key}")
        flagged = sum(line.startswith('**Unresolved wording:**') for line in lines)
        require(flagged == bool(row['terminology_uncertainties']), f"Transcript review flag mismatch at {key}")


def check_uncertainties(row):
    text = row["text_original"]
    previous = 0
    for flag in sorted(row["terminology_uncertainties"], key=lambda f: f["start"]):
        start, end = flag["start"], flag["end"]
        require(previous <= start < end <= len(text) and text[start:end] == flag["api"],
                f"Invalid review span at {row['chunk_key']}")
        require(all(start >= e["end"] or end <= e["start"] for e in row["terminology_corrections"]),
                f"Resolved and unresolved spans overlap at {row['chunk_key']}")
        previous = end


def main(update_manifest=False):
    manifest = json.loads((ROOT / "manifest.json").read_text())
    sources = records("sources.jsonl")
    rows = records("corpus.jsonl")
    captions = records("visual-captions.jsonl")
    checks = records("visual-caption-checks.jsonl")
    by_id = {row["video_id"]: row for row in sources}
    by_key = {row["chunk_key"]: row for row in rows}
    require(len(by_id) == len(sources), "Duplicate video IDs")
    require(len(by_key) == len(rows), "Duplicate passage IDs")
    counts = Counter(row["video_id"] for row in rows)
    spoken = {video_id: [] for video_id in by_id}
    for row in rows:
        require(row["video_id"] in by_id, "Orphan passage")
        if row["text"].strip():
            spoken[row["video_id"]].append(row)
    observed = dict(
        videos=len(sources), passage_records=len(rows),
        nonempty_spoken_passages=sum(bool(row["text"].strip()) for row in rows),
        videos_with_spoken_text=len({row["video_id"] for row in rows if row["text"].strip()}),
        audio_hours=round(sum(row["decoded_duration_seconds"] for row in sources) / 3600, 8),
        terminology_corrections=sum(len(row["terminology_corrections"]) for row in rows),
        corrected_passages=sum(bool(row["terminology_corrections"]) for row in rows),
        known_unresolved_terminology_candidates=sum(len(row["terminology_uncertainties"]) for row in rows),
        visual_caption_groups=len(captions), assistant_visual_checks=len(checks),
        matchup_encounters=sum(len(row["encounters"]) for row in sources),
        opponents=len({e["champion_id"] for row in sources for e in row["encounters"]}),
    )
    require(observed == manifest["counts"], "Manifest counts differ from data")
    for source in sources:
        video_id = source["video_id"]
        require(re.fullmatch(r"[\w-]{11}", video_id), "Invalid video ID")
        require(source["url"] == f"https://www.youtube.com/watch?v={video_id}", "Unexpected source URL")
        require(source["channel_id"] == CHANNEL_ID, "Publication sources must belong to RamyAura")
        require(counts[video_id] == source["passage_count"], f"Missing passages for {video_id}")
        require(source["recording_patch"] is None and source["current_patch_applicability"] == "unvalidated", "Unreviewed patch promotion")
        path = ROOT / source["transcript_path"]
        require(path == ROOT / "transcripts" / (video_id + ".md") and path.is_file(), "Missing readable transcript")
        check_transcript(path.read_text(), spoken[video_id])
        for encounter in source["encounters"]:
            require(0 <= encounter["start"] < encounter["end"] <= source["decoded_duration_seconds"] + 0.01, f"Invalid encounter interval: {video_id}")
            for key in encounter["evidence_keys"]:
                require(key in by_key and by_key[key]["video_id"] == video_id, "Missing matchup evidence")
        private_fields(source, "source." + video_id)
    for row in rows:
        require(row["schema_version"] == 2, "Unexpected passage schema version")
        require(set(row) <= set(['annotations', 'chunk_key', 'current_patch_applicability', 'end_seconds', 'model', 'provenance', 'quality_flags', 'recording_patch', 'review_notes', 'review_status', 'schema_version', 'source_audio_sha256', 'source_chunk_key', 'source_url', 'start_seconds', 'terminology_corrections', 'terminology_uncertainties', 'text', 'text_char_range', 'text_original', 'text_original_sha256', 'text_sha256', 'text_status', 'timing_method', 'video_id', 'visual_reference']), "Unexpected public passage field")
        require(set(row["provenance"]) <= {"api", "visual"}, "Unexpected transcription provenance")
        key = row["chunk_key"]
        require(row["recording_patch"] is None and row["current_patch_applicability"] == "unvalidated", "Unreviewed patch promotion")
        require(bool(row["review_status"]) and bool(row["quality_flags"]), "Missing review metadata")
        require(0 <= row["start_seconds"] < row["end_seconds"] <= by_id[row["video_id"]]["decoded_duration_seconds"] + 0.02, f"Invalid passage bounds: {key}")
        require(row["source_audio_sha256"] == by_id[row["video_id"]]["audio_sha256"], "Audio identity mismatch")
        require(sha(row["text"].encode()) == row["text_sha256"], "Reading text hash mismatch")
        require(sha(row["text_original"].encode()) == row["text_original_sha256"], "Original text hash mismatch")
        value = row["text_original"]
        check_uncertainties(row)
        previous = 0
        for edit in sorted(row["terminology_corrections"], key=lambda edit: edit["start"]):
            require(previous <= edit["start"] < edit["end"] <= len(value), "Overlapping or invalid correction offsets")
            require(value[edit["start"]:edit["end"]] == edit["original"], "Correction source mismatch")
            start, end = edit["start"], edit["end"]
            replacement = edit["replacement"]
            require(replacement and not (
                (value[start - 1:start].isalnum() and not value[start].isalnum() and replacement[0].isalnum()) or
                (value[end:end + 1].isalnum() and not value[end - 1].isalnum() and replacement[-1].isalnum())
            ), f"Correction joins separate words at {key}")
            previous = edit["end"]
        for edit in sorted(row["terminology_corrections"], key=lambda edit: edit["start"], reverse=True):
            value = value[:edit["start"]] + edit["replacement"] + value[edit["end"]:]
        require(value == row["text"], "Corrections do not reproduce reading")
        private_fields(row, "passage." + key)
    for row in captions + checks:
        require(row["video_id"] in by_id, "Orphan visual record")
        private_fields(row, "visual")
    concepts = json.loads((ROOT / "data/concepts.json").read_text())
    concept_annotations = records("concept-annotations.jsonl")
    validate_concepts(concepts, concept_annotations, by_key, by_id, (ROOT / "GLOSSARY.md").read_text())
    private_fields(concepts, "concepts")
    private_fields(concept_annotations, "concept_annotations")
    files = sorted(path for path in ROOT.rglob("*") if path.is_file() and ".git" not in path.relative_to(ROOT).parts and "__pycache__" not in path.parts)
    # Local editor state is outside the edition. Fail closed in an export or if staged.
    if (ROOT / ".serena").exists() and (ROOT / ".git").is_dir():
        tracked = subprocess.run(["git", "ls-files", "--", ".serena"], cwd=ROOT, capture_output=True, check=True)
        require(not tracked.stdout, "Local editor state must not be published")
        files = [path for path in files if path.relative_to(ROOT).parts[0] != ".serena"]
    actual = {}
    patterns = [r"\bsk-[A-Za-z0-9_-]{20,}", r"\bgh[pousr]_[A-Za-z0-9]{25,}", r"\bgithub_pat_[A-Za-z0-9_]{25,}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"/(?:home|Users)/[A-Za-z0-9_.-]+/", r"\breq_[A-Za-z0-9]{12,}", r"\bproj_[A-Za-z0-9]{12,}", r"\b(?:pi4\.)?home\.arpa\b", r"\b(?:192\.168|10\.\d+)\.\d+\.\d+\b"]
    for path in files:
        relative = path.relative_to(ROOT).as_posix()
        require(not path.is_symlink(), f"Symlink in publication: {relative}")
        require(path.suffix in {".md", ".jsonl", ".json", ".py"} or relative == ".gitignore" or relative in SITE_FILES or relative in SITE_IMAGES, f"Unexpected publication file: {relative}")
        data = path.read_bytes()
        require(len(data) < 50 * 1024 * 1024, f"Oversized file: {relative}")
        if relative in SITE_IMAGES:
            # Permit only the two static, metadata-free WebP assets. Keep scanning for private strings.
            require(data[:4] == b"RIFF" and int.from_bytes(data[4:8], "little") + 8 == len(data) and
                    data[8:16] == b"WEBPVP8 " and data[23:26] == b"\x9d\x01\x2a" and
                    int.from_bytes(data[16:20], "little") + 20 == len(data), f"Unexpected WebP contents in {relative}")
            content = data.decode("latin-1")
        else:
            content = data.decode("utf-8")
        for number, pattern in enumerate(patterns):
            require(not re.search(pattern, content), f"Private data pattern {number} in {relative}; matched value withheld")
        if relative != "manifest.json":
            actual[relative] = {"sha256": sha(data), "bytes": len(data)}
        if path.suffix == ".md":
            for href in re.findall(r"\]\(([^)]+)\)", content):
                if urlsplit(href).scheme:
                    continue
                filename, _, anchor = href.partition("#")
                target = (path.parent / unquote(filename)).resolve() if filename else path
                require(target.is_relative_to(ROOT), "Link escapes repository")
                require(target.is_file(), f"Broken relative link in {relative}")
                if anchor:
                    require(f'id="{anchor}"' in target.read_text(), f"Broken anchor in {relative}")
    if update_manifest:
        manifest["files"] = actual
        (ROOT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    else:
        require(actual == manifest["files"], "Published files differ from manifest")
    if (ROOT / ".git").is_dir():
        roots = subprocess.run(["git", "rev-list", "--max-parents=0", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
        require(len(roots) == 1, "Expected one root commit")
        tree = subprocess.run(["git", "ls-tree", "-r", roots[0]], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        require(not tree.strip(), "The first commit must be empty")
    print(json.dumps({"status": "passed", "files": len(actual) + 1, "counts": observed}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update-manifest", action="store_true")
    main(parser.parse_args().update_manifest)
