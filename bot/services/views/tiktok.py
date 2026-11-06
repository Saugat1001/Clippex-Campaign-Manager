import os
import asyncio
import re
from typing import Optional
from .base import ViewFetcher, ViewResult, ViewNotFound, ViewUnavailable, SCRAPER_SEMAPHORE

class TikTokViewFetcher(ViewFetcher):
    def __init__(self):
        # Path to the tiktok-scraper node module script
        self.script_path = os.path.abspath(
            os.path.join(os.path.dirname(__file__), '../../../tiktok-scraper/test.js')
        )
        self.cwd = os.path.dirname(self.script_path)

    async def fetch(self, url: str, previous_views: Optional[int] = None) -> ViewResult:
        if not os.path.exists(self.script_path):
            raise ViewUnavailable("TikTok scraper script not found.")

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
            
            # Check for explicitly reported failure status
            if "STATUS        : FAILED" in output:
                # Try to extract the error reason if possible
                error_match = re.search(r'ERROR\s*:\s*(.*)', output)
                err_msg = error_match.group(1) if error_match else "Unknown error"
                if "not found" in err_msg.lower() or "deleted" in err_msg.lower():
                    raise ViewNotFound(f"Video not found: {err_msg}")
                raise ViewUnavailable(f"Scraper returned failure: {err_msg}")

            # Extract Views: 12345
            match = re.search(r'Views\s*:\s*([\d,]+)', output)
            if match:
                views_str = match.group(1).replace(',', '')
                return ViewResult(views=int(views_str), source='tiktok')
            
            if "Views         : N/A" in output:
                raise ViewNotFound("Video not found or views are hidden")
                
            raise ViewUnavailable("Could not parse views from TikTok scraper output")
            
        except Exception as e:
            if isinstance(e, (ViewNotFound, ViewUnavailable)):
                raise
            raise ViewUnavailable(f"Error executing TikTok scraper process: {e}")
