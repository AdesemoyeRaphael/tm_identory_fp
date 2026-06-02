# TM Identory FP

A fingerprint viability tester for Ticketmaster using Identory anti-detect browsers and Playwright. Runs multiple browser profiles in parallel, attempts login, classifies each profile by security level based on detection outcome, and saves the fingerprint data for analysis.

---

## How It Works

1. Clears existing fingerprint records and browser profiles for a fresh run
2. Loads all credentials from `login_credentials.csv` once at startup
3. For each batch: creates fresh Identory profiles, assigns credentials via global round-robin, and assigns proxies
4. Launches each batch as separate processes
5. Each worker navigates to the target URL and attempts login
6. Detects outcome and classifies the fingerprint as `clean`, `flagged`, or `blocked`
7. Saves the full raw Identory profile JSON to `browser_profiles/`
8. Saves the fingerprint snapshot to the matching security level folder under `fingerprints/`
9. After each batch completes, individual files are collated into `{level}_records.json`
10. A final collation pass and total count log runs after all batches finish

---

## Security Levels

| Level | Description |
|---|---|
| `clean` | Login succeeded — h1 confirmed as "My Profile", no detection |
| `flagged` | Login succeeded but landed on unexpected page — partial or soft detection |
| `blocked` | TM's bot detection explicitly flagged the fingerprint ("paused" action section) |

---

## Project Structure

```
tm_identory_fp/
├── manager.py              # Entry point — launches batched workers, runs collation
├── worker.py               # TMWorker class — browser automation + FP capture
├── profiles.py             # Identory profile creation + credential/proxy assignment
├── login_credentials.csv   # Email/password pairs (email, password columns)
├── proxies.txt             # Proxy list (host:port:user:pass per line)
├── .env                    # Environment variables
├── browser_profiles/
│   └── {profile_id}.json   # Full raw Identory profile JSON saved per worker
└── fingerprints/
    ├── clean/              # Per-profile FP files for successful logins (temp)
    ├── flagged/            # Per-profile FP files for soft detections (temp)
    ├── blocked/            # Per-profile FP files for hard detections (temp)
    ├── clean_records.json  # Collated clean fingerprints
    ├── flagged_records.json# Collated flagged fingerprints
    └── blocked_records.json# Collated blocked fingerprints
```

---

## Setup

### Requirements

- Python 3.11+
- Identory desktop app installed and running
- Identory Python SDK (`identory`)
- Playwright

```bash
pip install -r requirements.txt
playwright install chromium
```

### Environment Variables

Create a `.env` file:

```env
IDENTORY_API_KEY=your_identory_api_key
TARGET_URL=https://ticketmaster.com/member

# Profile range
MIN_PROFILES=0
MAX_PROFILES=3

# Batching
BATCH_SIZE=5
BATCH_DELAY=10

# Profile config
OS_TYPE=Win32
OS_VERSION=NT 10.0.2
CHROME_VERSION=148.0.7778.168
ONE_TIME_PROFILE=True
```

### Input Files

**`login_credentials.csv`**
```csv
email,password
user1@example.com,pass1
user2@example.com,pass2
```

**`proxies.txt`**
```
host:port:username:password
host:port:username:password
```

---

## Configuration

All configuration is handled via `.env`:

| Variable | Default | Description |
|---|---|---|
| `MIN_PROFILES` | `0` | Start index of profiles to use |
| `MAX_PROFILES` | `3` | Total number of profiles to create and run |
| `BATCH_SIZE` | `5` | Profiles created and launched per batch |
| `BATCH_DELAY` | `10` | Seconds to wait after a batch completes before starting the next |
| `OS_TYPE` | `Win32` | Platform passed to Identory profile creation |
| `OS_VERSION` | `NT 10.0.2` | Platform version (NT 10.0.2 = Windows 11) |
| `CHROME_VERSION` | `148.0.7778.168` | Chrome version for the browser profile |
| `ONE_TIME_PROFILE` | `True` | Whether profiles are deleted after use |

---

## Running

```bash
python manager.py
```

---

## Credential Round-Robin

Credentials are loaded once from `login_credentials.csv` at startup and distributed across all batches using a global offset — so each worker across every batch gets a unique credential slot that cycles round-robin without resetting between batches.

For example with 3 credentials and `BATCH_SIZE=2`:
```
Batch 1 → credential 0, credential 1
Batch 2 → credential 2, credential 0
Batch 3 → credential 1, credential 2
```

---

## Output Files

### `browser_profiles/{profile_id}.json`
The full raw Identory profile object saved after each worker run. Contains all profile settings including proxy config, fingerprint overrides, WebGL/WebGPU values, screen size, fonts, and more. Cleared automatically at the start of each run.

### `fingerprints/{level}_records.json`
Collated arrays of extracted fingerprint snapshots grouped by security level — `clean_records.json`, `flagged_records.json`, and `blocked_records.json`. Cleared automatically at the start of each run so each run produces a fresh dataset.

---

## Fingerprint Record Structure

Each saved record contains:

```json
{
  "profile_id": "...",
  "security_level": "clean",
  "ip": "...",
  "proxy": { },
  "os": { "name": "Windows 11", "version": "NT 10.0.2" },
  "browser": { "name": "Chrome", "version": "148.0.7778.168" },
  "user_agent": "...",
  "timezone": "America/Chicago",
  "languages": ["en-US", "en"],
  "geolocation": { "latitude": 37.751, "longitude": -97.822 },
  "webrtc": { "mode": "Auto", "ip": "..." },
  "screen": { "width": 2560, "height": 1080 },
  "architecture": "x86",
  "webgl": { "vendor": "...", "renderer": "..." },
  "webgpu": { "vendor": "intel", "generation": "gen-9" },
  "hardware_concurrency": 6,
  "device_memory_gb": 4,
  "storage": { "total_gb": 1024, "used_percent": 65 },
  "media_devices": { "audio_inputs": 1, "audio_outputs": 1, "video_inputs": 1, "masked": true },
  "plugins": "Masked",
  "battery": "Masked",
  "fonts": { "status": "Masked", "count": 197 }
}
```

---

## Notes

- Identory must be running locally before launching the manager
- Profiles are created batch by batch — only the current batch's profiles are created before it runs
- Both `fingerprints/` records and `browser_profiles/` are cleared at startup on every run
- Credentials cycle round-robin globally across all batches without resetting
- Collation runs after each batch and again at the end as a final sweep
- Individual fingerprint files are deleted after collation; only the `_records.json` files are kept
- Record counts per security level are logged after each batch so you can track progress toward your target
