# TM Identory FP

A fingerprint viability tester for Ticketmaster using Identory anti-detect browsers and Playwright. Runs multiple browser profiles in parallel, attempts login, classifies each profile as good or bad based on detection outcome, and saves the fingerprint data for analysis.

---

## How It Works

1. Loads Identory profiles (creates them if not enough exist)
2. Assigns each profile a credential pair from `login_credentials.csv` and a proxy from `proxies.txt`
3. Launches each profile in a separate process
4. Navigates to the target URL and attempts login
5. Detects outcome — bot detection flag or successful login
6. Saves the fingerprint snapshot to `fingerprints/good/` or `fingerprints/bad/`
7. After all workers finish, collates individual files into `good_records.json` and `bad_records.json`

---

## Project Structure

```
tm_identory_fp/
├── manager.py              # Entry point — launches batched workers, runs collation
├── worker.py               # TMWorker class — browser automation + FP capture
├── profiles.py             # Identory profile management + credential/proxy assignment
├── login_credentials.csv   # Email/password pairs (email, password columns)
├── proxies.txt             # Proxy list (host:port:user:pass per line)
├── .env                    # Environment variables
└── fingerprints/
    ├── good/               # Per-profile FP files for successful logins (temp)
    ├── bad/                # Per-profile FP files for detected profiles (temp)
    ├── good_records.json   # Collated good fingerprints
    └── bad_records.json    # Collated bad fingerprints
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

Edit the constants at the top of `manager.py`:

| Variable | Default | Description |
|---|---|---|
| `MIN_PROFILES` | `0` | Start index of profiles to use |
| `MAX_PROFILES` | `3` | Max number of profiles to run |
| `BATCH_SIZE` | `5` | Profiles launched per batch |
| `BATCH_DELAY` | `10` | Seconds between batches |

---

## Running

```bash
python manager.py
```

---

## Fingerprint Record Structure

Each saved record contains:

```json
{
  "profile_id": "...",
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
- Profiles are created automatically if fewer than `MAX_PROFILES` exist in Identory
- Credentials cycle round-robin if profiles outnumber credential pairs
- Individual fingerprint files are deleted after collation; only the `_records.json` files are kept
