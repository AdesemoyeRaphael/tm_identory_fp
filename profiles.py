import os
import random
import json
import pandas as pd
from identory import IdentoryWrapper
from dotenv import load_dotenv
load_dotenv()


def create_profiles(total_profiles=1):
    identory = IdentoryWrapper(os.getenv("IDENTORY_API_KEY"), auto_launch=False)
    created_profiles = []
    profiles = identory.get_profiles()
    profile_name = None
    if len(profiles) > 0:
        profile = profiles[-1]
        profile_name = profile['name']
        if profile_name is None:
            profile_number = 0
        else:
            profile_number = int(profile_name.split(" ")[-1])
    else:
        profile_number = 0
    for i in range(total_profiles):
        profile_number += 1
        profile_name = f"Profile {profile_number}"
        print(f"Creating profile: {profile_name}")
        new_profile = identory.create_profile(profile_name)
        created_profiles.append(new_profile['name'])
        print(f"Created profile: {new_profile['name']}")
    print(f"Created {len(created_profiles)} profiles")
    return created_profiles


def get_profiles(max_profiles=1):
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

    identory = IdentoryWrapper(
        os.getenv("IDENTORY_API_KEY"),
        auto_launch=False
    )
    identory_profiles = identory.get_profiles()
    if identory_profiles == [] or len(identory_profiles) < max_profiles:
        print("Not enough profiles, creating more...")
        number_of_profiles_to_create = max_profiles - len(identory_profiles)
        create_profiles(number_of_profiles_to_create)
        identory_profiles = identory.get_profiles()
    identory_profiles = identory_profiles[:max_profiles]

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