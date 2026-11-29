from test_workflows import register_and_login


def test_execution_retry_and_cancel_hide_other_tenants_records(client, monkeypatch):
    owner_token = register_and_login(client, "execution-owner@example.com")
    other_token = register_and_login(client, "execution-other@example.com")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}

    workflow = client.post("/api/workflows", json={"name": "Owner workflow"}, headers=owner_headers)
    workflow_id = workflow.json()["data"]["id"]
    webhook_key = workflow.json()["data"]["webhookKey"]

    monkeypatch.setattr("app.worker.tasks.process_log_task.delay", lambda _log_id: None)
    accepted = client.post(f"/api/webhook/{webhook_key}", json={"text": "hello"})
    execution_id = accepted.json()["data"]["jobId"]

    assert client.post(f"/api/executions/{execution_id}/retry", headers=other_headers).status_code == 404
    assert client.post(f"/api/executions/{execution_id}/cancel", headers=other_headers).status_code == 404

    visible = client.get(f"/api/executions/{execution_id}", headers=owner_headers)
    assert visible.status_code == 200
    assert visible.json()["data"]["workflowId"] == workflow_id
