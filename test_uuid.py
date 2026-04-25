import base64, json
from uuid import UUID

print('Testing tenant ID validation:')
print()

u_short = '876ac752-871f-42a6-b2c4-5c7e636cae'
clean = u_short.replace('-', '')
print(f'Test UUID: {u_short}')
print(f'Length (no hyphens): {len(clean)} chars')

print()
print('From JWT token:')
token = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI4NzZhYzc1Mi04NzFmLTQyYTYtYjJjNC01YzdlNjM2Y2FlIiwic2NvcGVzIjoiYWZpbGlhZG8iLCJleHAiOjk5OTk5OTk5OTksInRlbmFudF9pZCI6Ijg3NmFjNzUyLTg3MWYtNDJhNi1iMmM0LTVjN2U2MzZjYWUifQ.VU3hQAqvzcXfNXG5PsC_dZYLDkqgGVJGKnPgJ0w-k0I'
parts = token.split('.')
payload = parts[1] + '=' * (4 - len(parts[1]) % 4)
decoded = json.loads(base64.urlsafe_b64decode(payload))
tenant_from_jwt = decoded['tenant_id']
print(f'tenant_id from JWT: {tenant_from_jwt}')
print(f'Length (no hyphens): {len(tenant_from_jwt.replace("-", ""))} chars')

print()
print('Validation:')
try:
    UUID(tenant_from_jwt)
    print(f'✓ Valid UUID: {tenant_from_jwt}')
except ValueError as e:
    print(f'✗ Invalid UUID - {e}')
