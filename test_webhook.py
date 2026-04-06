import json
import urllib.request
import sys

def test_webhook(url):
    data = {
        "timestamp": "2026-02-28T12:00:00.000000",
        "sensor": "00:11:22:33:44:55",
        "temperature": 25.5,
        "humidity": 45.0,
        "battery": 100
    }
    
    try:
        req = urllib.request.Request(url, method="POST")
        req.add_header('Content-Type', 'application/json')
        jsondata = json.dumps(data)
        jsondataasbytes = jsondata.encode('utf-8')
        req.add_header('Content-Length', len(jsondataasbytes))
        
        print("Sending request...")
        
        # Bypass SSL verification which often fails on default macOS Python installs
        import ssl
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        
        response = urllib.request.urlopen(req, jsondataasbytes, timeout=10.0, context=ctx)
        body = response.read().decode('utf-8')
        print(f"Success! Status: {response.status}")
        print(f"Response: {body}")
        
    except urllib.error.HTTPError as e:
        print(f"HTTP Error: {e.code} - {e.reason}")
        print(f"Response: {e.read().decode('utf-8')}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python test_webhook.py <WEBHOOK_URL>")
        sys.exit(1)
    test_webhook(sys.argv[1])
