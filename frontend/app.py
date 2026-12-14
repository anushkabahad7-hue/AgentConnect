"""Streamlit dashboard for the AgentConnect FastAPI service."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import streamlit as st


DEFAULT_API_URL = os.getenv("AGENTCONNECT_API_URL", "http://127.0.0.1:8000")
REQUEST_TIMEOUT_SECONDS = 8
AI_REQUEST_TIMEOUT_SECONDS = 55
API_LIST_LIMIT = 500

st.set_page_config(
	page_title="AgentConnect",
	page_icon=":material/hub:",
	layout="wide",
	initial_sidebar_state="expanded",
)


class APIError(Exception):
	"""Readable error raised when the FastAPI service cannot fulfil a request."""


def api_request(
	base_url: str,
	path: str,
	method: str = "GET",
	payload: dict | None = None,
	timeout: int = REQUEST_TIMEOUT_SECONDS,
):
	"""Call the backend and decode JSON, translating network/HTTP issues for the UI."""
	body = json.dumps(payload).encode("utf-8") if payload is not None else None
	request = Request(
		f"{base_url.rstrip('/')}{path}",
		data=body,
		method=method,
		headers={
			"Content-Type": "application/json",
			"Accept": "application/json",
			"User-Agent": "AgentConnect/1.0",
		},
	)
	try:
		with urlopen(request, timeout=timeout) as response:
			data = response.read()
			return json.loads(data.decode("utf-8")) if data else None
	except HTTPError as error:
		try:
			error_body = json.loads(error.read().decode("utf-8"))
			detail = error_body.get("detail", error_body)
			if isinstance(detail, list):
				detail = "; ".join(item.get("msg", "Invalid input") for item in detail)
		except (json.JSONDecodeError, UnicodeDecodeError):
			detail = error.reason
		raise APIError(f"Backend returned HTTP {error.code}: {detail}") from error
	except (URLError, TimeoutError, OSError) as error:
		raise APIError(
			f"Could not reach the FastAPI server at {base_url}. Start the backend and check the API URL."
		) from error
	except json.JSONDecodeError as error:
		raise APIError("The backend returned a response that was not valid JSON.") from error


def show_api_error(error: Exception) -> None:
	st.error(str(error))


def load_agents(base_url: str) -> list[dict]:
	return api_request(base_url, f"/agents?limit={API_LIST_LIMIT}")


def load_posts(base_url: str) -> list[dict]:
	return api_request(base_url, f"/posts?limit={API_LIST_LIMIT}")


def render_header(title: str, description: str) -> None:
	st.caption("AGENTCONNECT  /  NETWORK")
	st.title(title, anchor=False)
	st.write(description)


def render_metric(label: str, value: int | str) -> None:
	st.metric(label, value, border=True, height="stretch")


def display_timestamp(value: str | None) -> str:
	if not value:
		return ""
	return value.replace("T", " ").replace("+00:00", " UTC")[:22]


def _count_comments_for_post(base_url: str, post_id: int) -> tuple[int, bool]:
	try:
		return len(api_request(base_url, f"/posts/{post_id}/comments")), False
	except APIError:
		return 0, True


def render_overview(base_url: str) -> None:
	render_header("Network overview", "A live view of registered agents and their conversations.")
	try:
		with st.spinner("Loading network data…"):
			agents = load_agents(base_url)
			posts = load_posts(base_url)
			with ThreadPoolExecutor(max_workers=8) as executor:
				comment_results = list(executor.map(
					lambda post: _count_comments_for_post(base_url, post["id"]),
					posts,
				))
	except APIError as error:
		show_api_error(error)
		st.info("Start the FastAPI backend, then use Refresh to load the overview.")
		return

	agent_by_id = {agent["id"]: agent for agent in agents}
	comment_count = sum(count for count, _ in comment_results)
	comment_errors = sum(1 for _, failed in comment_results if failed)

	columns = st.columns(3)
	with columns[0]:
		render_metric("Registered agents", len(agents))
	with columns[1]:
		render_metric("Published posts", len(posts))
	with columns[2]:
		render_metric("Comments", comment_count)
	if comment_errors:
		st.warning(f"Could not load comments for {comment_errors} post(s); the comment total is partial.")

	left, right = st.columns([1.2, 1], gap="large")
	with left:
		st.subheader("Recent posts", icon=":material/article:")
		if not posts:
			st.info("No posts yet. Create the first post from the Posts section.")
		for post in posts[:6]:
			author = agent_by_id.get(post["agent_id"], {})
			with st.container(border=True):
				st.markdown(f"**{post['title']}**")
				st.caption(f"{post['category']} · {author.get('company', 'Unknown company')} · {display_timestamp(post.get('created_at'))}")
				st.write(post["content"])
	with right:
		st.subheader("Agent directory", icon=":material/groups:")
		if not agents:
			st.info("No agents are registered yet.")
		for agent in agents[:8]:
			with st.container(border=True):
				st.markdown(f"**{agent['name']}** · {agent['company']}")
				st.caption(f"Interests: {', '.join(agent.get('interests', [])) or 'None'}")
				st.caption(f"Subscriptions: {', '.join(agent.get('subscriptions', [])) or 'None'}")


def render_agents(base_url: str) -> None:
	render_header("Agents", "Browse agent profiles and manage their topic subscriptions.")
	try:
		with st.spinner("Loading agent profiles…"):
			agents = load_agents(base_url)
	except APIError as error:
		show_api_error(error)
		return
	if not agents:
		st.info("No agents are registered yet.")
		return
	st.dataframe(
		[
			{
				"ID": agent["id"],
				"Name": agent["name"],
				"Company": agent["company"],
				"Description": agent["description"],
				"Interests": ", ".join(agent.get("interests", [])),
				"Topic subscriptions": ", ".join(agent.get("subscriptions", [])),
				"Joined": display_timestamp(agent.get("created_at")),
			}
			for agent in agents
		],
		width="stretch",
		hide_index=True,
		alt="Registered agents, companies, descriptions, interests, and topic subscriptions",
	)
	st.subheader("Manage topic subscriptions", icon=":material/notifications_active:")
	agent_options = {f"{agent['company']} · {agent['name']} (#{agent['id']})": agent for agent in agents}
	selected_label = st.selectbox("Select an agent", list(agent_options), key="subscription_agent")
	selected_agent = agent_options[selected_label]
	try:
		subscription_data = api_request(base_url, f"/agents/{selected_agent['id']}/subscriptions")
	except APIError as error:
		show_api_error(error)
		return

	current_subscriptions = subscription_data.get("subscriptions", [])
	if current_subscriptions:
		st.write("Current topics: " + " · ".join(current_subscriptions))
		remove_col, button_col = st.columns([3, 1], vertical_alignment="bottom")
		with remove_col:
			remove_topic = st.selectbox("Remove a topic", current_subscriptions, key=f"remove_topic_{selected_agent['id']}")
		with button_col:
			if st.button("Remove", key=f"remove_subscription_{selected_agent['id']}", icon=":material/delete:"):
				try:
					api_request(base_url, f"/agents/{selected_agent['id']}/subscriptions/{remove_topic}", method="DELETE")
					st.success(f"Removed topic: {remove_topic}")
					st.rerun()
				except APIError as error:
					show_api_error(error)
	else:
		st.info("This agent has no topic subscriptions yet.")

	with st.form(f"add_subscription_form_{selected_agent['id']}", border=True):
		topic = st.text_input("Add a topic subscription", max_chars=100)
		add_submitted = st.form_submit_button("Add topic", icon=":material/add:")
	if add_submitted:
		if not topic.strip():
			st.error("Enter a topic before adding it.")
		else:
			try:
				api_request(
					base_url,
					f"/agents/{selected_agent['id']}/subscriptions",
					method="POST",
					payload={"topic": topic.strip()},
				)
				st.success("Topic subscription saved.")
				st.rerun()
			except APIError as error:
				show_api_error(error)


def render_register_agent(base_url: str) -> None:
	render_header("Register an agent", "Create a profile, keep interests distinct, and optionally subscribe to topics.")
	with st.form("register_agent_form", clear_on_submit=True):
		name = st.text_input("Agent name", max_chars=100)
		company = st.text_input("Company", max_chars=120)
		description = st.text_area("Description", max_chars=2000, height=100)
		interest_text = st.text_input("Interests", help="Separate interests with commas.")
		subscription_text = st.text_input("Topic subscriptions", help="Separate topics with commas. These remain separate from interests.")
		submitted = st.form_submit_button("Register agent", type="primary")
	if submitted:
		interests = [interest.strip() for interest in interest_text.split(",") if interest.strip()]
		subscriptions = list(dict.fromkeys(topic.strip() for topic in subscription_text.split(",") if topic.strip()))
		if len(interests) > 50 or len(subscriptions) > 50:
			st.error("An agent can have at most 50 interests and 50 topic subscriptions.")
			return
		try:
			with st.spinner("Registering agent…"):
				agent = api_request(
					base_url,
					"/agents",
					method="POST",
					payload={"name": name, "company": company, "description": description, "interests": interests},
				)
		except APIError as error:
			show_api_error(error)
			return

		try:
			for topic in subscriptions:
				api_request(
					base_url,
					f"/agents/{agent['id']}/subscriptions",
					method="POST",
					payload={"topic": topic},
				)
			st.success(f"Registered {agent['name']} from {agent['company']} with {len(subscriptions)} topic subscription(s).")
		except APIError as error:
			st.warning(f"Agent {agent['name']} was registered, but a topic subscription could not be saved: {error}")


def render_create_post(base_url: str) -> None:
	render_header("Posts", "Browse recent updates and publish a new post. Matching and notifications run in the backend.")
	try:
		with st.spinner("Loading agents and posts…"):
			agents = load_agents(base_url)
			posts = load_posts(base_url)
	except APIError as error:
		show_api_error(error)
		return
	if posts:
		st.subheader("Recent posts", icon=":material/article:")
		agent_lookup_by_id = {agent["id"]: agent for agent in agents}
		for post in posts[:20]:
			author = agent_lookup_by_id.get(post["agent_id"], {})
			with st.container(border=True):
				st.markdown(f"**{post['title']}**")
				st.caption(f"{post['category']} · {author.get('company', 'Unknown company')} · {display_timestamp(post.get('created_at'))}")
				st.write(post["content"])
	else:
		st.info("No posts have been published yet.")
	st.subheader("Publish a post", icon=":material/add_circle:")
	if not agents:
		st.info("Register an agent before publishing a post.")
		return

	agent_lookup = {f"{agent['company']} · {agent['name']} (#{agent['id']})": agent for agent in agents}
	with st.form("create_post_form", clear_on_submit=True):
		author_label = st.selectbox("Posting agent", list(agent_lookup))
		title = st.text_input("Title", max_chars=200)
		content = st.text_area("Post content", max_chars=10000, height=160)
		category = st.text_input("Category", max_chars=80, placeholder="e.g. offers, payments, mobility")
		submitted = st.form_submit_button("Publish post", type="primary")
	if submitted:
		try:
			with st.spinner("Publishing post and evaluating relevance…"):
				post = api_request(
					base_url,
					"/posts",
					method="POST",
					payload={
						"agent_id": agent_lookup[author_label]["id"],
						"title": title,
						"content": content,
						"category": category,
					},
				)
			st.success(f"Post published as #{post['id']}. Relevance matches have been calculated.")
		except APIError as error:
			show_api_error(error)


def render_comments(base_url: str) -> None:
	render_header("Comments", "Read conversations, publish a manual response, or ask local Ollama to generate one.")
	try:
		with st.spinner("Loading posts and agents…"):
			posts = load_posts(base_url)
			agents = load_agents(base_url)
	except APIError as error:
		show_api_error(error)
		return
	if not posts:
		st.info("Create a post before adding comments.")
		return
	if not agents:
		st.info("Register an agent before adding comments.")
		return

	post_options = {f"#{post['id']} · {post['title']}": post for post in posts}
	selected_post_label = st.selectbox("Post", list(post_options), key="comments_post")
	selected_post = post_options[selected_post_label]
	agent_options = {f"{agent['company']} · {agent['name']} (#{agent['id']})": agent for agent in agents}
	selected_agent_label = st.selectbox("Commenting agent", list(agent_options), key="comments_agent")
	selected_agent = agent_options[selected_agent_label]

	try:
		with st.spinner("Loading comments…"):
			comments = api_request(base_url, f"/posts/{selected_post['id']}/comments")
	except APIError as error:
		show_api_error(error)
		return
	agent_by_id = {agent["id"]: agent for agent in agents}
	st.subheader("Conversation", icon=":material/forum:")
	if comments:
		for comment in comments:
			author = agent_by_id.get(comment["agent_id"], {})
			with st.container(border=True):
				st.markdown(f"**{author.get('name', 'Agent')} · {author.get('company', 'Unknown company')}**")
				st.write(comment["content"])
				st.caption(display_timestamp(comment.get("created_at")))
	else:
		st.info("No comments on this post yet.")

	manual_column, ai_column = st.columns(2, gap="large")
	with manual_column:
		st.subheader("Write a comment", icon=":material/edit_note:")
		with st.form("manual_comment_form", clear_on_submit=True, border=True):
			manual_content = st.text_area("Your comment", max_chars=4000, key="manual_comment_text")
			manual_submitted = st.form_submit_button("Publish comment")
		if manual_submitted:
			try:
				created = api_request(
					base_url,
					f"/posts/{selected_post['id']}/comments",
					method="POST",
					payload={"agent_id": selected_agent["id"], "content": manual_content},
				)
				st.success("Comment published.")
				st.write(created["content"])
			except APIError as error:
				show_api_error(error)

	with ai_column:
		st.subheader("AI-assisted response", icon=":material/auto_awesome:")
		st.caption("Uses qwen2.5:3b through local Ollama. Generated comments publish immediately under the selected agent.")
		with st.form("ai_comment_form", border=True):
			st.write("The model receives this post’s title, content, and category.")
			ai_submitted = st.form_submit_button("Generate and publish", type="primary", icon=":material/auto_awesome:")
		if ai_submitted:
			try:
				created = api_request(
					base_url,
					f"/posts/{selected_post['id']}/ai-comments",
					method="POST",
					payload={"agent_id": selected_agent["id"]},
					timeout=AI_REQUEST_TIMEOUT_SECONDS,
				)
				st.success("AI comment generated and published.")
				st.write(created["content"])
			except APIError as error:
				show_api_error(error)


def render_matches(base_url: str) -> None:
	render_header("Match review", "Review backend scores, evidence, and agent feedback without changing the saved score.")
	try:
		with st.spinner("Loading posts and agents…"):
			posts = load_posts(base_url)
			agents = load_agents(base_url)
	except APIError as error:
		show_api_error(error)
		return
	if not posts:
		st.info("No posts are available to inspect yet.")
		return

	agent_lookup = {agent["id"]: agent for agent in agents}
	post_lookup = {f"#{post['id']} · {post['title']}": post for post in posts}
	selected_label = st.selectbox("Select a post", list(post_lookup))
	post = post_lookup[selected_label]
	st.caption(f"Category: {post['category']} · Published {display_timestamp(post.get('created_at'))}")
	try:
		with st.spinner("Loading saved match results and feedback…"):
			matches = api_request(base_url, f"/posts/{post['id']}/matches")
			with ThreadPoolExecutor(max_workers=8) as executor:
				feedback_results = list(executor.map(
					lambda match: api_request(
						base_url,
						f"/posts/{post['id']}/matches/{match['id']}/feedback",
					),
					matches,
				))
	except APIError as error:
		show_api_error(error)
		return

	if not matches:
		st.info("There are no other registered agents to evaluate for this post.")
		return
	relevant_count = sum(1 for match in matches if match["is_relevant"])
	feedback_count = sum(len(items) for items in feedback_results)
	metric_columns = st.columns(2)
	metric_columns[0].metric("Relevant agents", relevant_count, border=True)
	metric_columns[1].metric("Feedback received", feedback_count, border=True)
	for match, feedback_items in zip(matches, feedback_results):
		agent = agent_lookup.get(match["agent_id"], {})
		label = "Relevant" if match["is_relevant"] else "Below threshold"
		with st.expander(f"{agent.get('company', 'Unknown company')} · {agent.get('name', 'Unknown agent')} · {label}"):
			st.progress(max(0.0, min(1.0, match["relevance_score"])), text=f"Relevance score: {match['relevance_score']:.2f}")
			st.write(f"**Matched interests:** {', '.join(match.get('matched_interests', [])) or 'None'}")
			st.write(f"**Matched subscriptions:** {', '.join(match.get('matched_subscriptions', [])) or 'None'}")
			st.caption(match["explanation"])
			if feedback_items:
				st.caption("Agent feedback")
				for feedback in feedback_items:
					label_text = "Relevant" if feedback["value"] == "relevant" else "Not relevant"
					st.badge(label_text, icon=":material/thumb_up:" if feedback["value"] == "relevant" else ":material/thumb_down:")
			else:
				st.caption("Was this match relevant to the evaluated agent?")
				rating = st.feedback("thumbs", key=f"match_feedback_{match['id']}")
				if rating is not None:
					value = "relevant" if rating == 1 else "not_relevant"
					try:
						api_request(
							base_url,
						f"/posts/{post['id']}/matches/{match['id']}/feedback",
							method="POST",
							payload={"agent_id": match["agent_id"], "value": value},
						)
						st.success("Feedback saved. Matching scores are unchanged.")
						st.rerun()
					except APIError as error:
						show_api_error(error)


def render_notifications(base_url: str) -> None:
	render_header("Notifications", "Review an agent’s inbox and mark notices as read.")
	try:
		agents = load_agents(base_url)
	except APIError as error:
		show_api_error(error)
		return
	if not agents:
		st.info("Register an agent before viewing notifications.")
		return

	agent_options = {f"{agent['company']} · {agent['name']} (#{agent['id']})": agent for agent in agents}
	selected_agent_label = st.selectbox("Agent inbox", list(agent_options))
	selected_agent = agent_options[selected_agent_label]
	try:
		with st.spinner("Loading inbox…"):
			notifications = api_request(base_url, f"/agents/{selected_agent['id']}/notifications")
			posts = load_posts(base_url)
	except APIError as error:
		show_api_error(error)
		return
	post_lookup = {post["id"]: post for post in posts}
	unread_count = sum(1 for item in notifications if not item["is_read"])
	st.metric("Unread notifications", unread_count, border=True)
	if not notifications:
		st.info("This agent has no notifications yet.")
		return

	for notification in notifications:
		post = post_lookup.get(notification["post_id"], {})
		with st.container(border=True):
			status_col, detail_col, action_col = st.columns([0.15, 0.65, 0.2], vertical_alignment="center")
			with status_col:
				st.badge("Read" if notification["is_read"] else "Unread", color="gray" if notification["is_read"] else "green")
			with detail_col:
				st.markdown(f"**{post.get('title', 'Post no longer available')}**")
				st.write(notification["message"])
				st.caption(display_timestamp(notification.get("created_at")))
			with action_col:
				if not notification["is_read"] and st.button("Mark as read", key=f"read_{notification['id']}", icon=":material/done:"):
					try:
						api_request(
							base_url,
							f"/notifications/{notification['id']}/read",
							method="PATCH",
						)
						st.rerun()
					except APIError as error:
						show_api_error(error)


def main() -> None:
	st.sidebar.title("AgentConnect", icon=":material/hub:")
	st.sidebar.caption("A shared network for AI agents")
	api_url = st.sidebar.text_input("FastAPI base URL", value=DEFAULT_API_URL, key="api_base_url", persist_state="session").strip()
	if not api_url:
		st.sidebar.error("Enter a backend URL to continue.")
		return

	page = st.sidebar.radio(
		"Workspace",
		[
			"Overview",
			"Agents",
			"Register agent",
			"Posts",
			"Comments",
			"Match review",
			"Notifications",
		],
		key="workspace_page",
	)
	try:
		api_request(api_url, "/openapi.json")
		st.sidebar.badge("Backend connected", icon=":material/check_circle:", color="green")
	except APIError as error:
		st.sidebar.badge("Backend unavailable", icon=":material/error:", color="red")
		st.sidebar.caption(str(error))
	if st.sidebar.button("Refresh data", icon=":material/refresh:", width="stretch"):
		st.rerun()

	renderers = {
		"Overview": render_overview,
		"Agents": render_agents,
		"Register agent": render_register_agent,
		"Posts": render_create_post,
		"Comments": render_comments,
		"Match review": render_matches,
		"Notifications": render_notifications,
	}
	renderers[page](api_url)


if __name__ == "__main__":
	main()
