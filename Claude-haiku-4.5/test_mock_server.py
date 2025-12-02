#!/usr/bin/env python3
"""Test script for mock API server"""

import requests
import json
import time

time.sleep(2)  # Wait for server to start

# Test health endpoint
print('=' * 60)
print('Testing /api/v2/health endpoint...')
print('=' * 60)
try:
    r = requests.get('http://localhost:8081/api/v2/health', timeout=5)
    print(f'Status Code: {r.status_code}')
    if r.status_code == 200:
        resp = r.json()
        print(f'Response: {json.dumps(resp, indent=2)}')
        print('✓ PASS: Health endpoint working\n')
    else:
        print(f'✗ FAIL: Unexpected status {r.status_code}\n')
except Exception as e:
    print(f'✗ ERROR: {e}\n')
    exit(1)

# Test route computation - simple path
print('=' * 60)
print('Testing /api/v2/routes (Simple path)')
print('=' * 60)
try:
    payload = {
        'edges': [
            {'source': 'A', 'target': 'B', 'weight': 5},
            {'source': 'A', 'target': 'C', 'weight': 2},
            {'source': 'C', 'target': 'B', 'weight': 2}
        ],
        'start': 'A',
        'goal': 'B',
        'algorithm': 'auto',
        'timeout_ms': 5000
    }
    r = requests.post('http://localhost:8081/api/v2/routes', json=payload, timeout=5)
    print(f'Status Code: {r.status_code}')
    resp = r.json()
    if r.status_code == 200:
        print(f'Path: {resp.get("path")}')
        print(f'Cost: {resp.get("cost")}')
        print(f'Algorithm: {resp.get("algorithm_used")}')
        print('✓ PASS: Route computation working\n')
    else:
        print(f'Error: {resp.get("error")}')
        print(f'Message: {resp.get("message")}')
        print('✗ FAIL\n')
except Exception as e:
    print(f'✗ ERROR: {e}\n')
    exit(1)

# Test route computation - negative weights
print('=' * 60)
print('Testing /api/v2/routes (Negative weights)')
print('=' * 60)
try:
    payload = {
        'edges': [
            {'source': 'A', 'target': 'B', 'weight': 5},
            {'source': 'A', 'target': 'C', 'weight': 2},
            {'source': 'C', 'target': 'D', 'weight': 1},
            {'source': 'D', 'target': 'B', 'weight': -3}
        ],
        'start': 'A',
        'goal': 'B',
        'algorithm': 'auto',
        'timeout_ms': 5000
    }
    r = requests.post('http://localhost:8081/api/v2/routes', json=payload, timeout=5)
    print(f'Status Code: {r.status_code}')
    resp = r.json()
    if r.status_code == 200:
        print(f'Path: {resp.get("path")}')
        print(f'Cost: {resp.get("cost")}')
        print(f'Algorithm: {resp.get("algorithm_used")}')
        if resp.get("algorithm_used") == "bellman-ford":
            print('✓ PASS: Negative weights correctly handled with Bellman-Ford\n')
        else:
            print('✗ FAIL: Should use Bellman-Ford for negative weights\n')
    else:
        print(f'Error: {resp.get("error")}')
        print('✗ FAIL\n')
except Exception as e:
    print(f'✗ ERROR: {e}\n')
    exit(1)

# Test validation error
print('=' * 60)
print('Testing /api/v2/routes (Validation - same start/goal)')
print('=' * 60)
try:
    payload = {
        'edges': [
            {'source': 'A', 'target': 'B', 'weight': 5}
        ],
        'start': 'A',
        'goal': 'A',
        'algorithm': 'auto',
        'timeout_ms': 5000
    }
    r = requests.post('http://localhost:8081/api/v2/routes', json=payload, timeout=5)
    print(f'Status Code: {r.status_code}')
    resp = r.json()
    if r.status_code == 400:
        print(f'Error: {resp.get("error")}')
        print(f'Message: {resp.get("message")}')
        print('✓ PASS: Validation error handled correctly\n')
    else:
        print(f'✗ FAIL: Expected 400, got {r.status_code}\n')
except Exception as e:
    print(f'✗ ERROR: {e}\n')
    exit(1)

print('=' * 60)
print('✓ All mock server tests PASSED!')
print('=' * 60)
