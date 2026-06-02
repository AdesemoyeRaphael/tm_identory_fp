import shutil
import time
import logging
import os
import json
import ast
import math
import pandas as pd
from multiprocessing import Process
from worker import run_worker
from profiles import get_profiles

logging.basicConfig(
    level=logging.INFO,
    format="\n%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("Manager")

# ── How many profiles to load ── same as how many threads to launch
MIN_PROFILES = int(os.getenv("MIN_PROFILES"))
MAX_PROFILES = int(os.getenv("MAX_PROFILES"))

# ── Batching config ──
BATCH_SIZE  = int(os.getenv("BATCH_SIZE"))    # how many workers to launch at once
BATCH_DELAY = int(os.getenv("BATCH_DELAY"))   # seconds to wait before launching the next batch

get_profiles_args = {
    "platform": os.getenv("OS_TYPE"),
    "platform_version": os.getenv("OS_VERSION"),
    "chrome_version": os.getenv("CHROME_VERSION"),
    "one_time_profile": ast.literal_eval(os.getenv("ONE_TIME_PROFILE"))
}

SECURITY_LEVELS = ["clean", "flagged", "blocked"]


def worker_wrapper(profile_id, email, password, proxy):
    run_worker(profile_id, email, password, proxy)


def load_credentials():
    """Load credentials once from CSV and return as list of (email, password) tuples."""
    df = pd.read_csv("login_credentials.csv")
    emails = df["email"].tolist()
    passwords = df["password"].tolist()
    return list(zip(emails, passwords))


def clear_existing_records(base_dir: str = "fingerprints") -> None:
    """Delete collated record files at the start of a fresh run."""
    for level in SECURITY_LEVELS:
        out_path = os.path.join(base_dir, f"{level}_records.json")
        if os.path.exists(out_path):
            os.remove(out_path)
            logger.info(f"Cleared existing {out_path}")


def clear_browser_profiles(base_dir: str = "browser_profiles") -> None:
    if os.path.exists(base_dir):
        shutil.rmtree(base_dir)
        logger.info(f"Cleared existing {base_dir}")


def collate_fp_records(base_dir: str = "fingerprints") -> None:
    for level in SECURITY_LEVELS:
        folder = os.path.join(base_dir, level)

        # Load existing collated records if available
        out_path = os.path.join(base_dir, f"{level}_records.json")
        records = []
        if os.path.exists(out_path):
            with open(out_path, "r") as f:
                try:
                    records = json.load(f)
                except json.JSONDecodeError:
                    records = []

        if not os.path.exists(folder):
            continue

        # Index existing records by profile_id for O(1) lookup
        records_map = {r["profile_id"]: i for i, r in enumerate(records)}

        for filename in os.listdir(folder):
            if not filename.endswith(".json"):
                continue
            filepath = os.path.join(folder, filename)
            with open(filepath, "r") as f:
                try:
                    fp = json.load(f)
                except json.JSONDecodeError:
                    continue

            pid = fp.get("profile_id")
            if pid in records_map:
                records[records_map[pid]] = fp  # overwrite duplicate
            else:
                records_map[pid] = len(records)
                records.append(fp)

        # Save collated records
        with open(out_path, "w") as f:
            json.dump(records, f, indent=2)

        logger.info(f"[{level}] {len(records)} records saved to {out_path}")

        # Cleanup individual files and folder
        for filename in os.listdir(folder):
            if filename.endswith(".json"):
                os.remove(os.path.join(folder, filename))
        shutil.rmtree(folder)

        logger.info(f"[{level}] individual files cleaned up")


def log_totals(base_dir: str = "fingerprints") -> None:
    """Log current record counts across all security levels."""
    total = 0
    for level in SECURITY_LEVELS:
        out_path = os.path.join(base_dir, f"{level}_records.json")
        count = 0
        if os.path.exists(out_path):
            with open(out_path, "r") as f:
                try:
                    count = len(json.load(f))
                except json.JSONDecodeError:
                    pass
        logger.info(f"  [{level}] {count} records")
        total += count
    logger.info(f"  Total: {total} records")


if __name__ == "__main__":
    # Clear existing records and browser profiles for a fresh run
    clear_existing_records()
    clear_browser_profiles()

    # Load credentials once — shared across all batches
    credentials = load_credentials()
    credential_offset = 0

    total_batches = math.ceil((MAX_PROFILES - MIN_PROFILES) / BATCH_SIZE)
    profiles_remaining = MAX_PROFILES - MIN_PROFILES

    logger.info(f"Launching {profiles_remaining} workers in {total_batches} batches "
                f"(batch size={BATCH_SIZE}, delay={BATCH_DELAY}s)")

    all_processes = []

    for batch_num in range(1, total_batches + 1):
        # Calculate how many profiles to create for this batch
        batch_size = min(BATCH_SIZE, profiles_remaining)
        profiles_remaining -= batch_size

        # Slice credentials for this batch using global offset, cycling round-robin
        batch_credentials = [
            credentials[(credential_offset + i) % len(credentials)]
            for i in range(batch_size)
        ]
        credential_offset += batch_size

        logger.info(f"Batch {batch_num}/{total_batches} — creating {batch_size} profiles...")

        batch = get_profiles(
            batch_size,
            batch_credentials,
            get_profiles_args['platform'],
            get_profiles_args['platform_version'],
            get_profiles_args['chrome_version'],
            get_profiles_args['one_time_profile']
        )

        batch = [p for p in batch if p["email"] is not None and p["password"] is not None]

        logger.info(f"Batch {batch_num}/{total_batches} — starting {len(batch)} workers")

        batch_processes = []
        for item in batch:
            p = Process(
                target=worker_wrapper,
                args=(item["profile_id"], item["email"], item["password"], item["proxy"])
            )
            p.start()
            all_processes.append(p)
            batch_processes.append(p)
            time.sleep(2)
            logger.info(f"  Started profile {item['profile_id']}")

        # Wait for all workers in this batch to finish before starting next
        for p in batch_processes:
            p.join()

        collate_fp_records()
        logger.info(f"Batch {batch_num}/{total_batches} complete.")
        log_totals()

        # Wait between batches (skip delay after the last one)
        if batch_num < total_batches:
            logger.info(f"Waiting {BATCH_DELAY}s before next batch...")
            time.sleep(BATCH_DELAY)

    logger.info("All batches done.")
    collate_fp_records()
    log_totals()
