import os
import random
import pandas as pd
from identory import IdentoryWrapper
from dotenv import load_dotenv
load_dotenv()


def create_profiles(total_profiles=1, platform="Win32", platform_version="NT 10.0", chrome_version="148.0.7778.168", one_time_profile=True):
    identory = IdentoryWrapper(os.getenv("IDENTORY_API_KEY"), auto_launch=True)
    created_profiles = []
    profile_name = None
    profile_number = 0
    for attempt in range(5):
        try:
            profiles = identory.get_profiles()
            print(f"Got {len(profiles)} profiles")
            break
        except Exception as e:
            print(f"Error getting profiles: {e}")
    else:
        raise Exception("Failed to get profiles after 5 attempts")
    for i in range(total_profiles):
        profile_number += 1
        profile_name = f"Profile {profile_number}"
        print(f"Creating profile: {profile_name}")
        new_profile = identory.create_profile(
            profile_name,
            uponStartup="DO_NOTHING",
            platform=platform,
            platformVersion=platform_version,
            chromeVersion=chrome_version,
            oneTimeProfile=one_time_profile
        )
        created_profiles.append(new_profile)
        print(f"Created profile: {new_profile['name']}")
    print(f"Created {len(created_profiles)} profiles")
    return created_profiles


def get_profiles(max_profiles=1, platform="Win32", platform_version="NT 10.0", chrome_version="148.0.7778.168", one_time_profile=True):
    # Load proxies
    with open("proxies.txt", "r") as f:
        proxies_txt = f.readlines()

    proxies_str = [proxy.strip() for proxy in proxies_txt]

    proxy_pool = [f"http://{proxy.split(':')[2]}:{proxy.split(':')[3]}@{proxy.split(':')[0]}:{proxy.split(':')[1]}" for proxy in proxies_str]
    used_proxies = []

    def get_proxy():
        nonlocal proxy_pool, used_proxies
        if not proxy_pool:
            proxy_pool, used_proxies = used_proxies, []
        proxy = random.choice(proxy_pool)
        proxy_pool.remove(proxy)
        used_proxies.append(proxy)
        return proxy

    df = pd.read_csv("login_credentials.csv")
    emails = df["email"].tolist()
    passwords = df["password"].tolist()

    profiles_created = create_profiles(max_profiles, platform, platform_version, chrome_version, one_time_profile)
    identory_profiles = profiles_created

    profiles = []

    for i, profile in enumerate(identory_profiles):
        idx = i % len(emails)  # cycle back to 0 when i exceeds email count
        profiles.append({
            "profile_id": profile["id"],
            "proxy": get_proxy(),
            "email": emails[idx],
            "password": passwords[idx]
        })

    return profiles

# p = create_profiles(100)
# print(p)
