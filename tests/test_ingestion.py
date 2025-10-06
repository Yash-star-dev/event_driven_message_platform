import json

def test_ingest_users_json(client, admin_auth_header):
    payload = {
        "users": [
            {"phone_number": "+19995550101", "first_name": "Alice", "attributes": {"country": "US"}},
            {"phone_number": "+19995550102", "first_name": "Bob", "attributes": {"country": "IN"}},
            {"phone_number": "+19995550101", "first_name": "AliceDup", "attributes": {"tier": "gold"}},
        ]
    }
    res = client.post('/api/v1/ingest/users', json=payload, headers=admin_auth_header)
    assert res.status_code == 200, res.json
    report = res.json["report"]
    # first occurrence creates, duplicate updates
    assert report["created"] >= 2
    assert report["updated"] >= 1
    assert report["invalid"] == 0
    
    # verify we can list users (requires auth)
    res2 = client.get('/api/v1/users?page=1&per_page=10', headers=admin_auth_header)
    assert res2.status_code == 200
    assert res2.json["total"] >= 2
