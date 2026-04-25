
from sqlalchemy import Column, Integer, String, case, literal_column
col = Column('estado', String)
print('Test 1')
try:
    c = case((col == 'resuelto', 1), else_=0)
    print('OK:', c)
except Exception as e:
    print('Error 1:', e)

print('Test 2')
try:
    c = case(*[(col == 'resuelto', 1)], else_=0)
    print('OK:', c)
except Exception as e:
    print('Error 2:', e)

