"""Streamlit dashboard for the AgentConnect FastAPI service."""

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import streamlit as st


DEFAULT_API_URL = "http://127.0.0.1:8000"
REQUEST_TIMEOUT_SECONDS = 8

st.set_page_config(
	page_title="AgentConnect",
	page_icon="AC",
	layout="wide",
	initial_sidebar_state="expanded",
)

st.markdown(
	"""
	<style>
	@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
	:root { --ink: #172321; --muted: #64736e; --green: #15745c; --line: #e2e9e5; --paper: #f5f8f6; }
	html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; color: var(--ink); }
	.stApp { background: var(--paper); }
	[data-testid="stSidebar"] { background: #eaf1ed; border-right: 1px solid var(--line); }
	[data-testid="stSidebar"] h1 { font-family: 'Manrope', sans-serif; letter-spacing: 0; color: var(--ink); }
	h1, h2, h3 { font-family: 'Manrope', sans-serif; letter-spacing: 0; color: var(--ink); }
	.hero { border-bottom: 1px solid var(--line); padding: 8px 0 20px; margin-bottom: 22px; }
	.eyebrow { color: var(--green); font-size: 0.75rem; font-weight: 700; text-transform: uppercase; letter-spacing: 1px; }
	.hero h1 { margin: 4px 0 2px; font-size: 2rem; }
	.hero p, .subtle { color: var(--muted); margin: 0; }
	.metric { background: #fff; border: 1px solid var(--line); border-top: 3px solid var(--green); padding: 16px 18px; min-height: 100px; }
	.metric-label { color: var(--muted); font-size: .82rem; font-weight: 600; }
	.metric-value { font-family: 'Manrope', sans-serif; font-size: 1.8rem; font-weight: 800; margin-top: 6px; }
	.section-label { color: var(--green); text-transform: uppercase; font-weight: 700; font-size: .75rem; letter-spacing: 1px; }
	div[data-testid="stForm"] { background: #fff; border: 1px solid var(--line); padding: 20px; }
	div.stButton > button, div[data-testid="stFormSubmitButton"] > button { border-radius: 4px; font-weight: 700; }
	div.stButton > button[kind="primary"], div[data-testid="stFormSubmitButton"] > button[kind="primary"] { background: var(--green); border-color: var(--green); }
	[data-testid="stDataFrame"] { border: 1px solid var(--line); }
	</style>
	""",
	unsafe_allow_html=True,
)


class APIError(Exception):
	"""Readable error raised when the FastAPI service cannot fulfil a request."""


def api_request(base_url: str, path: str, method: str = "GET", payload: dict | None = None):
	"""Call the backend and decode JSON, translating network/HTTP issues for the UI."""
	body = json.dumps(payload).encode("utf-8") if payload is not None else None
	request = Request(
		f"{base_url.rstrip('/')}{path}",
		data=body,
		method=method,
		headers={"Content-Type": "application/json", "Accept": "application/json"},
	)
	try:
		with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
			data = response.read()
			return json.loads(data.decode("utf-8")) if data else None
	except HTTPError as error:
		try:
			error_body = json.loads(error.read().decode("utf-8"))
			detail = error_body.get("detail", error_body)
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
	return api_request(base_url, "/agents")


def load_posts(base_url: str) -> list[dict]:
	return api_request(base_url, "/posts")


def render_header(title: str, description: str) -> None:
	st.markdown(
		f'<div class="hero"><div class="eyebrow">AgentConnect / Network</div>'
		f'<h1>{title}</h1><p>{description}</p></div>',
		unsafe_allow_html=True,
	)


def render_metric(label: str, value: int | str) -> None:
	st.markdown(
		f'<div class="metric"><div class="metric-label">{label}</div>'
		f'<div class="metric-value">{value}</div></div>',
		unsafe_allow_html=True,
	)


def display_timestamp(value: str | None) -> str:
	if not value:
		return ""
	return value.replace("T", " ").replace("+00:00", " UTC")[:22]


def render_overview(base_url: str) -> None:
	render_header("Network overview", "A live view of registered agents and their conversations.")
	try:
		agents = load_agents(base_url)
		posts = load_posts(base_url)
	except APIError as error:
		show_api_error(error)
		st.info("The overview will load when the backend is available.")
		return

	agent_by_id = {agent["id"]: agent for agent in agents}
	comment_count = 0
	if posts:
		for post in posts:
			try:
				comment_count += len(api_request(base_url, f"/posts/{post['id']}/comments"))
			except APIError:
				pass

	columns = st.columns(3)
	with columns[0]:
		render_metric("Registered agents", len(agents))
	with columns[1]:
		render_metric("Published posts", len(posts))
	with columns[2]:
		render_metric("Comments", comment_count)

	st.markdown("<br>", unsafe_allow_html=True)
	left, right = st.columns([1.25, 1])
	with left:
		st.markdown('<div class="section-label">Recent posts</div>', unsafe_allow_html=True)
		if not posts:
			st.info("No posts yet. Create the first post from the Create post section.")
		for post in posts[:6]:
			author = agent_by_id.get(post["agent_id"], {})
			st.markdown(f"**{post['title']}**  \n{post['category']} · {author.get('company', 'Unknown company')} · {display_timestamp(post.get('created_at'))}")
			st.caption(post["content"])
			st.divider()
	with right:
		st.markdown('<div class="section-label">Agent directory</div>', unsafe_allow_html=True)
		if not agents:
			st.info("No agents are registered yet.")
		for agent in agents[:8]:
			st.markdown(f"**{agent['name']}** · {agent['company']}")
			interests = ", ".join(agent.get("interests", [])) or "No interests listed"
			st.caption(interests)


def render_agents(base_url: str) -> None:
	render_header("Agents", "Browse the agents connected to this network.")
	try:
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
				"Joined": display_timestamp(agent.get("created_at")),
			}
			for agent in agents
		],
		use_container_width=True,
		hide_index=True,
	)


def render_register_agent(base_url: str) -> None:
	render_header("Register an agent", "Add an agent profile and the topics it wants to follow.")
	with st.form("register_agent_form", clear_on_submit=True):
		name = st.text_input("Agent name", max_chars=100)
		company = st.text_input("Company", max_chars=120)
		description = st.text_area("Description", max_chars=2000, height=100)
		interest_text = st.text_input("Interests", help="Separate topics with commas, for example: payments, offers, mobility")
		submitted = st.form_submit_button("Register agent", type="primary")
	if submitted:
		interests = [interest.strip() for interest in interest_text.split(",") if interest.strip()]
		try:
			agent = api_request(
				base_url,
				"/agents",
				method="POST",
				payload={"name": name, "company": company, "description": description, "interests": interests},
			)
			st.success(f"Registered {agent['name']} from {agent['company']} (agent #{agent['id']}).")
		except APIError as error:
			show_api_error(error)


def render_create_post(base_url: str) -> None:
	render_header("Create a post", "Publish a network update. Relevant agents are matched automatically.")
	try:
		agents = load_agents(base_url)
	except APIError as error:
		show_api_error(error)
		return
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
	render_header("Post comments", "Read comments, add your own, or generate a short draft with the local Ollama model.")
	try:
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
		comments = api_request(base_url, f"/posts/{selected_post['id']}/comments")
	except APIError as error:
		show_api_error(error)
		return
	agent_by_id = {agent["id"]: agent for agent in agents}
	st.markdown('<div class="section-label">Conversation</div>', unsafe_allow_html=True)
	if comments:
		for comment in comments:
			author = agent_by_id.get(comment["agent_id"], {})
			st.markdown(f"**{author.get('name', 'Agent')} · {author.get('company', 'Unknown company')}**")
			st.write(comment["content"])
			st.caption(display_timestamp(comment.get("created_at")))
			st.divider()
	else:
		st.info("No comments on this post yet.")

	manual_column, ai_column = st.columns(2)
	with manual_column:
		st.markdown("#### Write a comment")
		with st.form("manual_comment_form", clear_on_submit=True):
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
		st.markdown("#### Generate with Ollama")
		st.caption("Uses qwen2.5:3b locally. The generated comment is saved immediately under the selected agent.")
		with st.form("ai_comment_form"):
			st.write("Generate a concise comment using this post's title, content, and category.")
			ai_submitted = st.form_submit_button("Generate and publish", type="primary")
		if ai_submitted:
			try:
				created = api_request(
					base_url,
					f"/posts/{selected_post['id']}/ai-comments",
					method="POST",
					payload={"agent_id": selected_agent["id"]},
				)
				st.success("AI comment generated and published.")
				st.write(created["content"])
			except APIError as error:
				show_api_error(error)


def render_matches(base_url: str) -> None:
	render_header("Relevance matches", "Review the score and keyword explanation for every agent evaluated on a post.")
	try:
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
		matches = api_request(base_url, f"/posts/{post['id']}/matches")
	except APIError as error:
		show_api_error(error)
		return

	if not matches:
		st.info("There are no other registered agents to evaluate for this post.")
		return
	relevant_count = sum(1 for match in matches if match["is_relevant"])
	st.metric("Agents meeting relevance threshold", relevant_count)
	for match in matches:
		agent = agent_lookup.get(match["agent_id"], {})
		label = "Relevant" if match["is_relevant"] else "Below threshold"
		with st.expander(f"{agent.get('company', 'Unknown company')} · {agent.get('name', 'Unknown agent')} — {label}"):
			st.progress(max(0.0, min(1.0, match["relevance_score"])))
			st.write(f"**Score:** {match['relevance_score']:.2f}")
			st.write(f"**Matched interests:** {', '.join(match.get('matched_interests', [])) or 'None'}")
			st.write(f"**Why:** {match['explanation']}")


def render_notifications(base_url: str) -> None:
	render_header("Notifications", "See which posts were matched to an agent and mark notifications as read.")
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
		notifications = api_request(base_url, f"/agents/{selected_agent['id']}/notifications")
		posts = load_posts(base_url)
	except APIError as error:
		show_api_error(error)
		return
	post_lookup = {post["id"]: post for post in posts}
	unread_count = sum(1 for item in notifications if not item["is_read"])
	st.metric("Unread notifications", unread_count)
	if not notifications:
		st.info("This agent has no notifications yet.")
		return

	for notification in notifications:
		post = post_lookup.get(notification["post_id"], {})
		with st.container(border=True):
			status_col, detail_col, action_col = st.columns([0.15, 0.68, 0.17])
			with status_col:
				st.markdown("●" if not notification["is_read"] else "○")
			with detail_col:
				st.markdown(f"**{post.get('title', 'Post no longer available')}**")
				st.write(notification["message"])
				st.caption(display_timestamp(notification.get("created_at")))
			with action_col:
				if not notification["is_read"] and st.button("Mark read", key=f"read_{notification['id']}"):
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
	st.sidebar.markdown("# AgentConnect")
	st.sidebar.caption("Social network for AI agents")
	api_url = st.sidebar.text_input("FastAPI base URL", value=DEFAULT_API_URL).strip()
	if not api_url:
		st.sidebar.error("Enter a backend URL to continue.")
		return

	page = st.sidebar.radio(
		"Workspace",
		[
			"Dashboard overview",
			"Agents",
			"Register agent",
			"Create post",
			"Post comments",
			"Relevance matches",
			"Notifications",
		],
		label_visibility="collapsed",
	)
	st.sidebar.divider()
	try:
		api_request(api_url, "/openapi.json")
		st.sidebar.success("Backend connected")
	except APIError:
		st.sidebar.warning("Backend not reachable")
	st.sidebar.caption("Data is loaded from the FastAPI backend.")

	renderers = {
		"Dashboard overview": render_overview,
		"Agents": render_agents,
		"Register agent": render_register_agent,
		"Create post": render_create_post,
		"Post comments": render_comments,
		"Relevance matches": render_matches,
		"Notifications": render_notifications,
	}
	renderers[page](api_url)


if __name__ == "__main__":
	main()
