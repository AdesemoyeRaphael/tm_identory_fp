import shutil
import time
import logging
import os
import json
import ast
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
    "profile_number": MAX_PROFILES,
    "platform": os.getenv("OS_TYPE"),
    "platform_version": os.getenv("OS_VERSION"),
    "chrome_version": os.getenv("CHROME_VERSION"),
    "one_time_profile": ast.literal_eval(os.getenv("ONE_TIME_PROFILE"))
}


def worker_wrapper(profile_id, email, password, proxy):
    run_worker(profile_id, email, password, proxy)

def collate_fp_records(base_dir: str = "fingerprints") -> None:
    for folder_name in ["good", "bad"]:
        folder = os.path.join(base_dir, folder_name)

        # Load existing collated records if available
        out_path = os.path.join(base_dir, f"{folder_name}_records.json")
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

        logger.info(f"[{folder_name}] {len(records)} records saved to {out_path}")

        # Cleanup individual files and folder
        for filename in os.listdir(folder):
            if filename.endswith(".json"):
                os.remove(os.path.join(folder, filename))
        shutil.rmtree(folder)

        logger.info(f"[{folder_name}] individual files cleaned up")


if __name__ == "__main__":
    profiles = get_profiles(get_profiles_args['profile_number'], get_profiles_args['platform'], get_profiles_args['platform_version'], get_profiles_args['chrome_version'], get_profiles_args['one_time_profile'])
    profiles = profiles[MIN_PROFILES:MAX_PROFILES]

    profiles = [
        p for p in profiles
        if p["email"] is not None and p["password"] is not None
    ]

    total   = len(profiles)
    batches = [profiles[i:i + BATCH_SIZE] for i in range(0, total, BATCH_SIZE)]

    logger.info(f"Launching {total} workers in {len(batches)} batches "
                f"(batch size={BATCH_SIZE}, delay={BATCH_DELAY}s)")

    all_processes = []

    for batch_num, batch in enumerate(batches, start=1):
        logger.info(f"Batch {batch_num}/{len(batches)} — starting {len(batch)} workers")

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
        logger.info(f"Batch {batch_num}/{len(batches)} complete.")

        # Wait between batches (skip delay after the last one)
        if batch_num < len(batches):
            logger.info(f"Waiting {BATCH_DELAY}s before next batch...")
            time.sleep(BATCH_DELAY)

    logger.info("All batches done.")
    collate_fp_records()
