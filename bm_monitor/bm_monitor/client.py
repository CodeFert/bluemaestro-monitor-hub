import logging
import requests
from tenacity import retry, wait_exponential_jitter, stop_after_attempt, retry_if_exception_type
from typing import Dict, Any, List, Optional
from requests.exceptions import RequestException

logger = logging.getLogger(__name__)

class BMClient:
    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url.rstrip("/")
        # TODO: map these endpoints to the real docs
        # These are placeholders according to instructions
        self.ENDPOINT_DEVICES = f"{self.base_url}/devices"
        self.ENDPOINT_READINGS = f"{self.base_url}/readings"
        
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json"
        })

    @retry(
        wait=wait_exponential_jitter(initial=1, max=60),
        stop=stop_after_attempt(5),
        retry=retry_if_exception_type(RequestException),
        reraise=True
    )
    def _get(self, url: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Make a GET request with retries for transient errors."""
        logger.debug(f"GET {url} with params {params}")
        resp = self.session.get(url, params=params, timeout=10)
        
        if resp.status_code == 429:
            logger.warning("Rate limit exceeded (429)")
            resp.raise_for_status()
            
        if resp.status_code >= 500:
            logger.warning(f"Server error ({resp.status_code})")
            resp.raise_for_status()
            
        if not resp.ok:
            logger.error(f"API Error ({resp.status_code}): {resp.text}")
            resp.raise_for_status()

        return resp.json()

    def get_devices(self) -> List[Dict[str, Any]]:
        """Fetch all devices."""
        try:
            data = self._get(self.ENDPOINT_DEVICES)
            # Assuming the response has a list under 'data' or similar. Adjust as needed.
            # TODO: adjust parsing based on actual response payload.
            return data.get("data", []) if isinstance(data, dict) else data
        except RequestException as e:
            logger.error(f"Failed to fetch devices: {e}")
            return []

    def get_readings(self, device_id: str, since: Optional[str] = None) -> List[Dict[str, Any]]:
        """Fetch readings for a specific device, optionally since a given timestamp."""
        params = {"device_id": device_id}
        if since:
            params["since"] = since
            
        all_readings = []
        page = 1
        
        try:
            while True:
                params["page"] = page
                data = self._get(self.ENDPOINT_READINGS, params=params)
                
                # TODO: adjust parsing based on actual response payload.
                readings = data.get("data", []) if isinstance(data, dict) else data
                if not readings:
                    break
                    
                all_readings.extend(readings)
                
                # TODO: Check pagination metadata
                has_more = data.get("meta", {}).get("has_more", False) if isinstance(data, dict) else False
                if not has_more:
                    break
                    
                page += 1
                
            return all_readings
        except RequestException as e:
            logger.error(f"Failed to fetch readings for device {device_id}: {e}")
            return all_readings
