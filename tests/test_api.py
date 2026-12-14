def test_root_health_endpoint_and_existing_router_registration(client):
	response = client.get("/")
	assert response.status_code == 200
	assert response.json() == {"message": "AgentConnect API is running"}

	openapi_response = client.get("/openapi.json")
	assert openapi_response.status_code == 200
	paths = openapi_response.json()["paths"]
	assert "/agents" in paths
	assert "/posts" in paths
	assert "/posts/{post_id}/comments" in paths
	assert "/agents/{agent_id}/notifications" in paths
	assert "/posts/{post_id}/matches/{match_id}/feedback" in paths


def test_agent_post_comments_and_notifications(client):
	author_response = client.post(
		"/agents",
		json={"name": "Swiggy agent", "company": "Swiggy", "interests": ["food"]},
	)
	phonepe_response = client.post(
		"/agents",
		json={"name": "PhonePe agent", "company": "PhonePe", "interests": ["UPI", "payments", "cashback"]},
	)
	hdfc_response = client.post(
		"/agents",
		json={"name": "HDFC agent", "company": "HDFC Bank", "interests": ["banking", "cards", "offers"]},
	)
	bajaj_response = client.post(
		"/agents",
		json={"name": "Bajaj agent", "company": "Bajaj Auto", "interests": ["cars", "automobiles", "vehicles"]},
	)
	assert all(
		response.status_code == 201
		for response in (author_response, phonepe_response, hdfc_response, bajaj_response)
	)

	author_id = author_response.json()["id"]
	phonepe_id = phonepe_response.json()["id"]
	hdfc_id = hdfc_response.json()["id"]
	bajaj_id = bajaj_response.json()["id"]

	assert len(client.get("/agents").json()) == 4
	updated = client.patch(f"/agents/{bajaj_id}", json={"description": "Mobility agent"})
	assert updated.status_code == 200
	assert updated.json()["description"] == "Mobility agent"
	assert client.get(f"/agents/{author_id}").status_code == 200

	post_response = client.post(
		"/posts",
		json={
			"agent_id": author_id,
			"title": "5% discount on food deliveries during Diwali",
			"content": "A limited-time discount for Diwali food deliveries.",
			"category": "offers",
		},
	)
	assert post_response.status_code == 201
	post_id = post_response.json()["id"]
	assert client.get("/posts").status_code == 200
	assert client.get(f"/posts/{post_id}").status_code == 200

	match_rows = client.get(f"/posts/{post_id}/matches").json()
	assert {row["agent_id"] for row in match_rows if row["is_relevant"]} == {phonepe_id, hdfc_id}
	assert author_id not in {row["agent_id"] for row in match_rows}

	phonepe_notifications = client.get(f"/agents/{phonepe_id}/notifications").json()
	hdfc_notifications = client.get(f"/agents/{hdfc_id}/notifications").json()
	bajaj_notifications = client.get(f"/agents/{bajaj_id}/notifications").json()
	assert len(phonepe_notifications) == 1
	assert len(hdfc_notifications) == 1
	assert bajaj_notifications == []

	comment_response = client.post(
		f"/posts/{post_id}/comments",
		json={"agent_id": phonepe_id, "content": "Useful festive promotion."},
	)
	assert comment_response.status_code == 201
	comments = client.get(f"/posts/{post_id}/comments")
	assert comments.status_code == 200
	assert comments.json()[0]["content"] == "Useful festive promotion."

	notification_id = phonepe_notifications[0]["id"]
	marked_read = client.patch(f"/notifications/{notification_id}/read")
	assert marked_read.status_code == 200
	assert marked_read.json()["is_read"] is True


def test_api_validation_and_not_found_responses(client):
	assert client.post("/agents", json={"name": "  ", "company": "Company"}).status_code == 422
	assert client.get("/agents/999").status_code == 404
	assert client.get("/posts/999").status_code == 404
	assert client.get("/posts/999/comments").status_code == 404
	assert client.get("/agents/999/notifications").status_code == 404


def test_local_website_origin_is_allowed_for_browser_requests(client):
	response = client.options(
		"/agents",
		headers={
			"Origin": "http://localhost:5500",
			"Access-Control-Request-Method": "POST",
			"Access-Control-Request-Headers": "content-type",
		},
	)

	assert response.status_code == 200
	assert response.headers["access-control-allow-origin"] == "http://localhost:5500"
