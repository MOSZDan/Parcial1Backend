#!/usr/bin/env python
"""Test CU-25 metrics endpoint"""
import subprocess
import json
import sys

token = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI4NzZhYzc1Mi04NzFmLTQyYTYtYjJjNC01YzdlNjM2Y2FlIiwic2NvcGVzIjoiYWZpbGlhZG8iLCJleHAiOjk5OTk5OTk5OTksInRlbmFudF9pZCI6Ijg3NmFjNzUyLTg3MWYtNDJhNi1iMmM0LTVjN2U2MzZjYWUifQ.VU3hQAqvzcXfNXG5PsC_dZYLDkqgGVJGKnPgJ0w-k0I'
url = 'http://127.0.0.1:8001/api/v1/afiliados/metricas-rendimiento?days=30'

# Use curl in subprocess since Windows curl is Invoke-WebRequest alias
cmd = [
    'curl', '-s',
    '-X', 'GET',
    url,
    '-H', f'Authorization: Bearer {token}',
    '-H', 'x-tenant-id: 876ac752-871f-42a6-b2c4-5c7e6363cae'
]

print("Testing CU-25 metrics endpoint...")
print(f"URL: {url}")
print()

try:
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    print(f"Status Code: {result.returncode}")
    print(f"Response:\n{result.stdout}")
    if result.stderr:
        print(f"Stderr:\n{result.stderr}")
    
    # Try to parse as JSON
    try:
        data = json.loads(result.stdout)
        print("\nParsed JSON:")
        print(json.dumps(data, indent=2))
    except json.JSONDecodeError:
        print("(Not valid JSON)")
        
except Exception as e:
    print(f"Error: {e}", file=sys.stderr)
    sys.exit(1)
