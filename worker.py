import asyncio
import os
import logging
import random
import urllib.parse
import json
import threading
from identory import IdentoryWrapper
from playwright.async_api import async_playwright
from dotenv import load_dotenv


logging.basicConfig(
    level=logging.INFO,
    format="\n%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)


class TMWorker:
    def __init__(self, profile_id, email, password, proxy_url=None):
        self.logger = logging.getLogger(f"TMWorker {profile_id}")
        self.profile_id = profile_id
        self.identory = IdentoryWrapper(
            os.getenv("IDENTORY_API_KEY"),
            auto_launch=True
        )
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.proxy_url = proxy_url
        with open("proxies.txt", "r") as f:
            proxies_txt = f.readlines()
        proxies_str = [proxy.strip() for proxy in proxies_txt]
        self.proxy_list = [f"http://{proxy.split(':')[2]}:{proxy.split(':')[3]}@{proxy.split(':')[0]}:{proxy.split(':')[1]}" for proxy in proxies_str]
        if self.proxy_url is None:
            self.proxy_url = random.choice(self.proxy_list)
        self.proxy = urllib.parse.urlparse(self.proxy_url) if self.proxy_url else None
        self.banned_proxies = []
        self.email = email
        self.password = password


    async def run(self, url):
        self.logger.info(f"Running using email {self.email} and proxy {self.proxy.hostname}:{self.proxy.port}")
        max_retries = 3
        last_error = None

        for attempt in range(1, max_retries + 1):
            try:
                await self.close()
                start_browser = await self.start_browser()
                if not start_browser["success"]:
                    last_error = start_browser["error"]
                    await self.close()
                    continue
            
                open_page = await self.open_page(url)
                if not open_page["success"]:
                    last_error = open_page["error"]
                    await self.close()
                    continue
                    
                login_page = await self.login_page()
                if not login_page["success"]:
                    last_error = login_page["error"]
                    await self.close()
                    continue
                    
                check_login_status = await self.check_login_status()
                if not check_login_status["success"]:
                    if check_login_status["error"] == "Browser fingerprint detected":
                        await self.close()
                        return check_login_status
                    last_error = check_login_status["error"]
                    await self.close()
                    continue
                    
                confirm_browser_good = await self.confirm_browser_good()
                if not confirm_browser_good["success"]:
                    last_error = confirm_browser_good["error"]
                    await self.close()
                    continue
                
                # await asyncio.sleep(2)
                await self.close()
                self.logger.info(f"Run completed in attempt {attempt}")
                return {
                    'success': True,
                    'error': False
                }
            except Exception as e:
                last_error = e
                self.logger.error(f"failed: {e}")
            

        self.logger.error(f"Failed after {max_retries} attempts. Last error: {last_error}")
        return {
            'success': False,
            'error': f"Failed after {max_retries} attempts. Last error: {last_error}"
        }

    async def start_browser(self):
        self.logger.info("Launching headless Identory browser")
        try:
            if self.proxy:
                self.identory.update_profile(
                    self.profile_id,
                    uponStartup="DO_NOTHING",
                    proxyHost=self.proxy.hostname,
                    proxyPort=self.proxy.port,
                    proxyUsername=self.proxy.username,
                    proxyPassword=self.proxy.password,
                    proxyType=f"{self.proxy.scheme}://",
                    useProxy=2,
                    customUserAgent=False
                )

            result = self.identory.start_profile(
                self.profile_id,
                headless=False,
                browserOptions={
                    "args": [
                        "--no-sandbox",
                        "--disable-setuid-sandbox",
                        "--start-maximized",
                        "--window-size=1920,1080"
                    ]
                }
            )

            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.connect_over_cdp(
                result["browserWSEndpoint"]
            )

            self.context = self.browser.contexts[0] if self.browser.contexts else await self.browser.new_context()
            self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()

            # Close any extra pages
            for p in self.context.pages[1:]:
                await p.close()

            # Clear all cookies on the context
            await self.context.clear_cookies()

            self.logger.info("Browser launched.")
            return {
                'success': True,
                'error': None
            }
        except Exception as e:
            self.logger.error(f"Error starting browser: {e}")
            return {
                'success': False,
                'error': f"Error starting browser: {e}"
            }

    async def open_page(self, url):
        self.logger.info("Opening page...")
        try:
            await self.page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=180000
            )
            await asyncio.sleep(5)
            self.logger.info("Page opened.")
            return {
                'success': True,
                'error': None
            }
        except Exception as e:
            self.logger.error(f"Error opening page: {e}")
            return {
                'success': False,
                'error': f"Error opening page: {e}"
            }
    
    async def login_page(self):
        self.logger.info("Logging in...")
        try:
            try:
                await self.page.wait_for_selector(
                    'input[name="email"]',
                    timeout=120000
                )
            except Exception as e:
                self.logger.info("Can't load login page")
                return {"success": False, "error": e}

            await self.random_delay(2, 4)
            email_input = await self.page.query_selector('input[name="email"]')
            await email_input.focus()
            await self.human_like_typing(self.email)
            await self.random_delay(1, 3)

            await self.page.wait_for_selector(
                'button[name="sign-in"]',
                timeout=15000
            )
            continue_btn = await self.page.query_selector('button[name="sign-in"]')
            await continue_btn.click()

            await self.page.wait_for_selector(
                'input[name="password"]',
                timeout=15000
            )
            await self.random_delay(1, 3)
            password_input = await self.page.query_selector('input[name="password"]')
            await password_input.focus()
            await self.human_like_typing(self.password)

            await self.random_delay(1, 3)
            signin_btn = await self.page.query_selector('button[name="sign-in"]')
            await signin_btn.click()

            return {
                'success': True,
                'error': None
            }
        except Exception as e:
            self.logger.error(f"Error opening page: {e}")
            return {
                'success': False,
                'error': f"Error opening page: {e}"
            }
        
    async def check_login_status(self):
        self.logger.info("Checking login status...")
        try:
            try:
                await self.page.wait_for_selector(
                    'section[class="action"]',
                    timeout=15000
                )
                action_text = await self.page.query_selector('section[class="action"]')
                action_text_text = await action_text.text_content()
                if "paused" in action_text_text.lower():
                    self.logger.info("Browser fingerprint detected")
                    await self.save_fp("blocked")
                    self.save_browser_profile()
                    return {
                        'success': False,
                        'error': "Browser fingerprint detected"
                    }
            except Exception as e:
                self.logger.info("Can't find the css selector for browser action")
                pass
            
            try:
                await self.page.wait_for_selector(
                    'button[type="button"]',
                    timeout=15000
                )
                not_now_btn = await self.page.query_selector('button[type="button"]')
                await not_now_btn.click()
            except Exception as e:
                pass
            
            try:
                await self.page.wait_for_selector(
                    'div[class="c1"]',
                    timeout=1500
                )
                text_cont = await self.page.query_selector('div[class="c1"]')
                text_cont = await text_cont.text_content()
                if "we couldn't load your content" in text_cont.lower():
                    self.logger.info("Login status confirmed!!!")
                    return {
                        'success': True,
                        'error': None
                    }
            except Exception as e:
                pass
            
            self.logger.info("Login status confirmed")
            return {
                'success': True,
                'error': None
            }
        except Exception as e:
            self.logger.error(f"Error: {e}")
            return {
                'success': False,
                'error': f"Error checking login status: {e}"
            }
    
    async def confirm_browser_good(self):
        self.logger.info("Checking the broswer is good...")
        try:
            await self.random_delay(5, 10)
            try:
                await self.page.wait_for_selector(
                    'h1',
                    timeout=18000
                )
            except Exception as e:
                try:
                    await self.open_page("http://ticketmaster.com/member")
                    await self.page.wait_for_selector(
                        'h1',
                        timeout=18000
                    )
                except Exception as e:
                    return {
                        'success': False,
                        'error': f"Error: {e}"
                    }
                
            text_cont = await self.page.wait_for_selector('h1')
            text_cont = await text_cont.text_content()
            if text_cont.lower().strip() == "my profile":
                self.logger.info("Browser is good")
                await self.save_fp("clean")
                self.save_browser_profile()
                return {
                    'success': True,
                    'error': None
                }
            else:
                self.logger.info("couldn't find target text")
                await self.save_fp("flagged")
                self.save_browser_profile()
                return {
                    'success': False,
                    'error': "couldn't find target text"
                }

        except Exception as e:
            self.logger.error(f"Error: {e}")
            await self.save_fp("flagged")
            self.save_browser_profile()
            return {
                'success': False,
                'error': f"Error confirming browser: {e}"
            }
    
    async def close(self):
        self.logger.info("Closing browser...")
        try:
            if self.browser:
                await self.browser.close()
                self.browser = None
                self.context = None
                self.page = None
            if self.playwright:
                await self.playwright.stop()
                self.playwright = None
            self.identory.stop_profile(self.profile_id)
            self.logger.info("Browser closed.")
            return {
                "success": True,
                "error": None
            }
        except Exception as e:
            self.logger.error(f"Error closing browser: {e}")
            return {
                "success": False,
                "error": f"Error closing browser: {e}"
            }
    
    async def _build_fp(self, profile_details: dict, security_level: str) -> dict:
        """Build fingerprint record from Identory profile details."""
        os_name = "Windows 11" if profile_details["platformVersion"] == "NT 10.0.2" else "Windows 10"

        directx_type = profile_details['direct3dVersion'].split('Direct')[-1].strip().split(' ')[0].strip()
        webgl_renderer = (
            f"ANGLE ({profile_details['videoCard']['renderer']} "
            f"{profile_details['videoCardDeviceId']} "
            f"{profile_details['direct3dVersion']}, {directx_type})"
        )

        custom_web_gpu_vendor = profile_details['customWebGPUVendor']
        custom_web_gpu_architecture = profile_details['customWebGPUArchitecture']

        gpu_vendor, gpu_arch = self.parse_webgpu(webgl_renderer)
        
        user_agent = await self.page.evaluate("() => navigator.userAgent")

        return {
            "profile_id": self.profile_id,
            "security_level": security_level,
            "ip": profile_details["currentIp"],
            "proxy": {
                "proxyType": profile_details.get("proxyType"),
                "proxyHost": profile_details.get("proxyHost"),
                "proxyPort": profile_details.get("proxyPort"),
                "proxyUsername": profile_details.get("proxyUsername"),
                "proxyPassword": profile_details.get("proxyPassword")
            },
            "os": {
                "name": os_name,
                "version": profile_details["platformVersion"]
            },
            "browser": {
                "name": "Chrome",
                "version": profile_details["chromeVersion"]
            },
            "user_agent": profile_details["userAgent"] if profile_details["userAgent"] != "" else user_agent,
            "timezone": profile_details["timezone"],
            "languages": profile_details["languages"][:2],
            "geolocation": {
                "latitude": profile_details["latitude"],
                "longitude": profile_details["longitude"]
            },
            "webrtc": {
                "mode": profile_details["webRTCVariant"].capitalize(),
                "ip": profile_details["currentIp"]
            },
            "screen": {
                "width": int(profile_details["screenSize"].split("x")[0]),
                "height": int(profile_details["screenSize"].split("x")[-1])
            },
            "architecture": profile_details["architecture"],
            "webgl": {
                "vendor": profile_details["videoCard"]["vendor"],
                "renderer": webgl_renderer
            },
            "webgpu": {
                "vendor": custom_web_gpu_vendor if custom_web_gpu_vendor != "" else gpu_vendor,
                "generation": custom_web_gpu_architecture if custom_web_gpu_architecture != "" else gpu_arch
            },
            "hardware_concurrency": profile_details["hardwareConcurrency"],
            "device_memory_gb": profile_details["deviceMemory"],
            "storage": {
                "total_gb": profile_details["storage"],
                "used_percent": profile_details["storageUsage"]
            },
            "media_devices": {
                "audio_inputs": profile_details["audioInputs"],
                "audio_outputs": profile_details["audioOutputs"],
                "video_inputs": profile_details["videoInputs"],
                "masked": True
            },
            "plugins": "Masked",
            "battery": "Masked",
            "noise": "WebGL",
            "fonts": {
                "status": "Masked",
                "count": 197
            }
        }

    def _write_fp(self, fingerprint: dict, folder: str) -> None:
        os.makedirs(folder, exist_ok=True)
        filepath = os.path.join(folder, f"{fingerprint['profile_id']}.json")
        with open(filepath, "w") as f:
            json.dump(fingerprint, f, indent=4)
    
    def save_browser_profile(self):
        profile = self.identory.get_profile(self.profile_id)
        os.makedirs("browser_profiles", exist_ok=True)
        filepath = os.path.join("browser_profiles", f"{profile['id']}.json")
        with open(filepath, "w") as f:
            json.dump(profile, f, indent=4)

    async def save_fp(self, security_level: str):
        """Save fingerprint to the appropriate security level folder."""
        self.logger.info(f"Saving {security_level} fingerprint...")
        try:
            profile_details = self.identory.get_profile(self.profile_id)
            fingerprint = await self._build_fp(profile_details, security_level)
            self._write_fp(fingerprint, f"fingerprints/{security_level}")
            self.logger.info(f"{security_level.capitalize()} fingerprint saved.")
            return {"success": True, "error": None}
        except Exception as e:
            self.logger.error(f"Error saving {security_level} fingerprint: {e}")
            return {"success": False, "error": f"Error saving {security_level} fingerprint: {e}"}

    def parse_webgpu(self, renderer: str):
        vendor = None
        architecture = None
        r = renderer.lower()

        # ── INTEL ──────────────────────────────────────────────
        if "intel" in r:
            vendor = "intel"
            intel_map = [
                # Gen 12.7 - Alchemist (Arc dGPU)
                (["arc a7", "arc a5", "arc a3", "arc alchemist",
                "a380", "a770", "a750"], "gen-12.7"),
                # Gen 12+ - Meteor Lake / Arrow Lake iGPU
                (["arc(tm) graphics", "intel(r) graphics"], "gen-12.5"),
                # Gen 12 - Xe / Tiger Lake / Alder Lake / Raptor Lake
                (["iris xe", "iris(r) xe",
                "uhd graphics 770", "uhd graphics 750", "uhd graphics 730",
                "uhd 7", "uhd graphics 7"], "gen-12"),
                # Gen 11 - Ice Lake
                (["iris plus g7", "iris plus g4", "iris plus 9",
                "iris(r) plus graphics", "iris plus graphics"], "gen-11"),
                # Gen 9.5 - Kaby Lake / Coffee Lake / UHD 6xx
                (["uhd 630", "uhd 620", "uhd 610",
                "uhd graphics 6",
                "hd graphics 640", "hd graphics 630", "hd graphics 620",
                "hd graphics 617", "hd graphics 615", "hd graphics 610"], "gen-9.5"),
                # Gen 9 - Skylake / HD 5xx
                (["hd graphics 530", "hd graphics 520", "hd graphics 515",
                "hd graphics 510", "hd 5"], "gen-9"),
                # Gen 8 - Broadwell
                (["hd graphics 6000", "hd graphics 5600", "hd graphics 5500",
                "hd graphics 5300", "iris pro 6200", "hd 4"], "gen-8"),
                # Gen 7.5 - Haswell
                (["hd graphics 4600", "hd graphics 4400", "hd graphics 4200",
                "iris pro 5200", "iris 5100"], "gen-7.5"),
                # Gen 7 - Ivy Bridge
                (["hd graphics 4000", "hd graphics 2500"], "gen-7"),
                # Gen 6 - Sandy Bridge
                (["hd graphics 3000", "hd graphics 2000"], "gen-6"),
            ]
            for keywords, arch in intel_map:
                if any(k in r for k in keywords):
                    architecture = arch
                    break

        # ── NVIDIA ─────────────────────────────────────────────
        elif "nvidia" in r or "geforce" in r or "quadro" in r or "tesla" in r:
            vendor = "nvidia"
            nvidia_map = [
                # Blackwell - RTX 50xx
                (["rtx 5090", "rtx 5080", "rtx 5070", "rtx 5060", "rtx 5050",
                "blackwell"], "blackwell"),
                # Ada Lovelace - RTX 40xx / Quadro Ada
                (["rtx 4090", "rtx 4080", "rtx 4070", "rtx 4060", "rtx 4050",
                "rtx 4000 ada", "rtx 4500 ada", "rtx 5000 ada",
                "ada lovelace"], "ada-lovelace"),
                # Ampere - RTX 30xx / Quadro A-series / RTX A-series
                (["rtx 3090", "rtx 3080", "rtx 3070", "rtx 3060", "rtx 3050",
                "rtx a6000", "rtx a5000", "rtx a4000", "rtx a3000", "rtx a2000",
                "rtx a1000", "rtx a500",
                "quadro a", "ampere"], "ampere"),
                # Turing - RTX 20xx / GTX 16xx / Quadro RTX
                (["rtx 2080", "rtx 2070", "rtx 2060", "rtx 2050",
                "gtx 1660", "gtx 1650", "gtx 1630",
                "quadro rtx 3000", "quadro rtx 4000", "quadro rtx 5000",
                "quadro rtx 6000", "quadro rtx 8000",
                "turing"], "turing"),
                # Volta - Titan V / Quadro GV100
                (["titan v", "quadro gv100", "volta"], "volta"),
                # Pascal - GTX 10xx / Titan X Pascal / Quadro P-series
                (["gtx 1080", "gtx 1070", "gtx 1060", "gtx 1050", "gtx 1030",
                "titan xp", "titan x (pascal)",
                "quadro p6000", "quadro p5000", "quadro p4000",
                "quadro p2000", "quadro p1000", "quadro p620", "quadro p400",
                "pascal"], "pascal"),
                # Maxwell - GTX 9xx / 750 / Titan X / Quadro M-series
                (["gtx 980", "gtx 970", "gtx 960", "gtx 950",
                "gtx 750", "titan x",
                "quadro m6000", "quadro m5000", "quadro m4000",
                "quadro m2000", "quadro m1000", "quadro m620", "quadro m400",
                "maxwell"], "maxwell"),
                # Kepler - GTX 7xx / 6xx / Titan / Quadro K-series
                (["gtx 780", "gtx 770", "gtx 760", "gtx 740", "gtx 730", "gtx 720", "gtx 710",
                "gtx 680", "gtx 670", "gtx 660", "gtx 650", "gtx 640", "gtx 630",
                "gtx titan",
                "quadro k6000", "quadro k5000", "quadro k4000",
                "quadro k2000", "quadro k1000", "quadro k620", "quadro k420",
                "kepler"], "kepler"),
                # Fermi - GTX 5xx / 4xx / Quadro 4000-6000
                (["gtx 590", "gtx 580", "gtx 570", "gtx 560", "gtx 550", "gtx 520",
                "gtx 480", "gtx 470", "gtx 460",
                "quadro 6000", "quadro 5000", "quadro 4000",
                "fermi"], "fermi"),
                # Tesla - GTX 2xx / 8xxx / 9xxx
                (["gtx 295", "gtx 285", "gtx 280", "gtx 275", "gtx 260",
                "8800", "9800", "tesla"], "tesla"),
            ]
            for keywords, arch in nvidia_map:
                if any(k in r for k in keywords):
                    architecture = arch
                    break

        # ── AMD ────────────────────────────────────────────────
        elif "amd" in r or "radeon" in r or "ati" in r:
            vendor = "amd"
            amd_map = [
                # RDNA 4 - RX 9xxx
                (["rx 9070", "rx 9060", "rx 9050", "rdna 4"], "rdna-4"),
                # RDNA 3.5 - Ryzen AI 300 iGPU
                (["radeon 890m", "radeon 880m", "radeon 870m", "rdna 3.5"], "rdna-3.5"),
                # RDNA 3 - RX 7xxx / Ryzen 7040 iGPU
                (["rx 7900", "rx 7800", "rx 7700", "rx 7600", "rx 7500",
                "radeon 780m", "radeon 760m", "radeon 740m",
                "rdna 3"], "rdna-3"),
                # RDNA 2 - RX 6xxx / Ryzen 5000-6000 iGPU
                (["rx 6950", "rx 6900", "rx 6800", "rx 6700", "rx 6600",
                "rx 6500", "rx 6400",
                "radeon rx vega 11", "radeon rx vega 8", "radeon rx vega 6",
                "radeon(tm) graphics", "radeon(tm) rx vega",
                "radeon 680m", "rdna 2"], "rdna-2"),
                # RDNA 1 - RX 5xxx
                (["rx 5700", "rx 5600", "rx 5500", "rx 5300", "rx 5500m",
                "rdna"], "rdna-1"),
                # Vega / GCN 5 - RX Vega / Radeon VII / Pro Vega
                (["vega 64", "vega 56", "vega 20", "vega 10",
                "radeon vii", "pro vega", "vega"], "gcn-5"),
                # Polaris / GCN 4 - RX 4xx / 5xx / Pro 500
                (["rx 590", "rx 580", "rx 570", "rx 560", "rx 550",
                "rx 480", "rx 470", "rx 460",
                "pro 580", "pro 560", "pro 555",
                "polaris"], "gcn-4"),
                # Fiji / Tonga / GCN 3 - R9 Fury / Nano / 390 / 380 / 300 series
                (["fury x", "fury", "fiji",
                "r9 390", "r9 385", "r9 380", "r9 370", "r9 360",
                "r9 300 series", "r9 nano",
                "r9 285", "tonga"], "gcn-3"),
                # Hawaii / GCN 2 - R9 290 / 295
                (["r9 290", "r9 295", "hawaii"], "gcn-2"),
                # Pitcairn / Tahiti / Oland / GCN 1 - R9 280 / R7 260 / R7 300 / HD 7xxx
                (["r9 280", "r9 270", "r7 260", "r7 250",
                "r7 300 series", "r7 360", "r7 350", "r7 340",
                "r5 300 series", "r5 330", "r5 340",
                "hd 7970", "hd 7950", "hd 7870", "hd 7850",
                "hd 7790", "hd 7770", "hd 7750",
                "tahiti", "pitcairn", "oland", "cape verde"], "gcn-1"),
                # VLIW4 - HD 6xxx (Northern Islands)
                (["hd 6990", "hd 6970", "hd 6950", "hd 6870", "hd 6850",
                "hd 6790", "hd 6770", "hd 6750", "hd 6670",
                "cayman", "barts", "turks", "caicos"], "vliw4"),
                # VLIW5 - HD 5xxx (Evergreen)
                (["hd 5970", "hd 5870", "hd 5850", "hd 5830", "hd 5770",
                "hd 5750", "hd 5670", "hd 5570",
                "cypress", "juniper", "redwood", "cedar"], "vliw5"),
            ]
            for keywords, arch in amd_map:
                if any(k in r for k in keywords):
                    architecture = arch
                    break

        return vendor, architecture
    
    
    async def human_like_typing(self, text: str):
        await self.page.keyboard.down('Control')
        await self.page.keyboard.press('A')
        await self.page.keyboard.up('Control')
        await self.page.keyboard.press('Backspace')
        for char in text:
            await self.page.keyboard.type(char)
            await asyncio.sleep(random.uniform(0.05, 0.15))

    async def random_delay(self, min_delay, max_delay):
        delay = random.uniform(min_delay, max_delay)
        await asyncio.sleep(delay)



def run_worker(profile_id, email, password, proxy_url):
    url = os.getenv("TARGET_URL")
    worker = TMWorker(profile_id, email, password, proxy_url)
    asyncio.run(worker.run(url))
