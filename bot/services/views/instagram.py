import os
import asyncio
import re
from typing import Optional
from .base import ViewFetcher, ViewResult, ViewNotFound, ViewUnavailable, SCRAPER_SEMAPHORE

class InstagramViewFetcher(ViewFetcher):
    def __init__(self):
        # Path to the instagram-views node module script
        self.script_path = os.path.abspath(
            os.path.join(os.path.dirname(__file__), '../../../instagram-views/test.js')
        )
        self.cwd = os.path.dirname(self.script_path)

    async def fetch(self, url: str, previous_views: Optional[int] = None) -> ViewResult:
        if not os.path.exists(self.script_path):
            raise ViewUnavailable("Instagram scraper script not found.")

        try:
            # Enforce single Chromium concurrency to keep memory well under 512MB
            async with SCRAPER_SEMAPHORE:
                process = await asyncio.create_subprocess_exec(
                    "node", "test.js", url,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=self.cwd
                )
                try:
                    stdout, stderr = await process.communicate()
                except (asyncio.CancelledError, asyncio.TimeoutError):
                    try:
                        process.kill()
                    except Exception:
                        pass
                    raise
                finally:
                    if process.returncode is None:
                        try:
                            process.kill()
                        except Exception:
                            pass
            
            if process.returncode != 0:
                raise ViewUnavailable(f"Scraper failed: {stderr.decode()}")
                
            output = stdout.decode()
            
            # Look for the views line outputted by test.js
            # e.g., "Views         : 12345"
            match = re.search(r'Views\s*:\s*([\d,]+)', output)
            if match:
                views_str = match.group(1).replace(',', '')
                return ViewResult(views=int(views_str), source='instagram')
            
            # Handle specific known error cases in the script
            if "No reels retrieved" in output or "Views         : N/A" in output:
                raise ViewNotFound("Reel not found or views are hidden")
                
            raise ViewUnavailable("Could not parse views from Instagram scraper output")
            
        except Exception as e:
            if isinstance(e, (ViewNotFound, ViewUnavailable)):
                raise
            raise ViewUnavailable(f"Error executing scraper process: {e}")
