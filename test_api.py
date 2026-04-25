
import urllib.request
import json

tenant_id = '876ac752-871f-42a6-b2c4-5c7367636cae'
login_url = 'http://localhost:8000/api/v1/auth/login'
req = urllib.request.Request(login_url, data=json.dumps({'email': 'afiliado@resqauto.com', 'password': 'Afiliado123!'}).encode('utf-8'), headers={'X-Tenant-ID': tenant_id, 'Content-Type': 'application/json'})
res = urllib.request.urlopen(req)
token = json.loads(res.read())['access_token']
print('Login OK')

metrics_url = 'http://localhost:8000/api/v1/afiliados/metricas-rendimiento?days=30'
req2 = urllib.request.Request(metrics_url, headers={'X-Tenant-ID': tenant_id, 'Authorization': f'Bearer {token}'})
try:
    res2 = urllib.request.urlopen(req2)
    print('Metrics:', res2.status)
except Exception as e:
    print('Error:', e)

