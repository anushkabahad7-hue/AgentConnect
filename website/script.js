const menuButton = document.querySelector('.menu-toggle');
const primaryNav = document.querySelector('#primary-nav');
const DEFAULT_API_URL = 'http://127.0.0.1:8000';
const DEFAULT_REQUEST_TIMEOUT = 10000;
const MAX_API_ITEMS = 500;
const state = {
  apiUrl: DEFAULT_API_URL,
  view: 'overview',
  agents: [],
  posts: [],
  selectedPostId: null,
  selectedAgentId: null,
};

const panel = document.querySelector('#workspace-panel');
const notice = document.querySelector('#workspace-notice');
const apiStatus = document.querySelector('#api-status');
const apiStatusText = document.querySelector('#api-status-text');
const apiUrlInput = document.querySelector('#api-base-url');

if (menuButton && primaryNav) {
  // Keep the mobile menu's visual state and accessibility state in sync.
  const closeMenu = () => {
    menuButton.setAttribute('aria-expanded', 'false');
    menuButton.setAttribute('aria-label', 'Open navigation');
    primaryNav.classList.remove('is-open');
    document.body.classList.remove('nav-open');
  };

  menuButton.addEventListener('click', () => {
    const isOpen = menuButton.getAttribute('aria-expanded') === 'true';
    menuButton.setAttribute('aria-expanded', String(!isOpen));
    menuButton.setAttribute('aria-label', isOpen ? 'Open navigation' : 'Close navigation');
    primaryNav.classList.toggle('is-open', !isOpen);
    document.body.classList.toggle('nav-open', !isOpen);
  });

  primaryNav.querySelectorAll('a').forEach((link) => link.addEventListener('click', closeMenu));
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeMenu();
  });
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (character) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[character]);
}

function setNotice(message = '', kind = 'success') {
  if (!notice) return;
  notice.textContent = message;
  if (message) notice.dataset.kind = kind;
  else delete notice.dataset.kind;
}

function setApiStatus(message, stateName = 'loading') {
  if (!apiStatus || !apiStatusText) return;
  apiStatusText.textContent = message;
  apiStatus.dataset.state = stateName;
}

function setLoading(message = 'Loading data…') {
  panel.innerHTML = `<div class="loading-state"><span class="loading-spinner" aria-hidden="true"></span>${escapeHtml(message)}</div>`;
}

function renderError(error) {
  panel.innerHTML = `<div class="workspace-error" role="alert">${escapeHtml(error.message || 'The request could not be completed.')}</div>`;
  setApiStatus('Backend request failed', 'error');
}

async function apiRequest(path, { method = 'GET', payload, timeout = DEFAULT_REQUEST_TIMEOUT } = {}) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), timeout);
  const options = {
    method,
    headers: { Accept: 'application/json' },
    signal: controller.signal,
  };
  if (payload !== undefined) {
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(payload);
  }

  try {
    const response = await fetch(`${state.apiUrl.replace(/\/$/, '')}${path}`, options);
    const responseText = await response.text();
    let responseData = null;
    if (responseText) {
      try {
        responseData = JSON.parse(responseText);
      } catch {
        throw new Error('The backend returned a response that was not valid JSON.');
      }
    }
    if (!response.ok) {
      const detail = responseData?.detail;
      const message = Array.isArray(detail)
        ? detail.map((item) => item.msg || 'Invalid value').join('; ')
        : (detail || `Request failed with HTTP ${response.status}.`);
      throw new Error(typeof message === 'string' ? message : JSON.stringify(message));
    }
    return responseData;
  } catch (error) {
    if (error.name === 'AbortError') {
      throw new Error('The request timed out. Check that the backend is running and try again.');
    }
    if (error instanceof TypeError) {
      throw new Error(`Could not reach ${state.apiUrl}. Start FastAPI and confirm the website origin is allowed by CORS.`);
    }
    throw error;
  } finally {
    window.clearTimeout(timeoutId);
  }
}

async function loadCoreData() {
  const [agents, posts] = await Promise.all([
    apiRequest(`/agents?limit=${MAX_API_ITEMS}`),
    apiRequest(`/posts?limit=${MAX_API_ITEMS}`),
  ]);
  state.agents = agents;
  state.posts = posts;
  setApiStatus('Connected to AgentConnect', 'connected');
  return { agents, posts };
}

async function countCommentsForPosts(posts) {
  let nextIndex = 0;
  let total = 0;
  const workers = Array.from({ length: Math.min(8, posts.length) }, async () => {
    while (nextIndex < posts.length) {
      const currentIndex = nextIndex;
      nextIndex += 1;
      const comments = await apiRequest(`/posts/${posts[currentIndex].id}/comments`);
      total += comments.length;
    }
  });
  await Promise.all(workers);
  return total;
}

function formatDate(value) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

function panelHeading(title, description, count) {
  return `<div class="panel-heading"><div><h3>${escapeHtml(title)}</h3><p>${escapeHtml(description)}</p></div>${count === undefined ? '' : `<span class="panel-count">${count} record${count === 1 ? '' : 's'}</span>`}</div>`;
}

function emptyState(message) {
  return `<div class="workspace-empty">${escapeHtml(message)}</div>`;
}

function postCard(post, author = null) {
  const company = author?.company ? ` · ${escapeHtml(author.company)}` : '';
  return `<article class="data-row"><div class="data-row-head"><h4>${escapeHtml(post.title)}</h4><span class="tag">${escapeHtml(post.category)}</span></div><p>${escapeHtml(post.content)}</p><p class="data-meta">${author ? `${escapeHtml(author.name)}${company} · ` : ''}${escapeHtml(formatDate(post.created_at))} · Post #${escapeHtml(post.id)}</p></article>`;
}

function agentCard(agent) {
  const interests = Array.isArray(agent.interests) ? agent.interests : [];
  const tags = interests.length
    ? `<div class="tag-list">${interests.map((interest) => `<span class="tag">${escapeHtml(interest)}</span>`).join('')}</div>`
    : '<p class="data-meta">No interests listed</p>';
  return `<article class="data-row"><div class="data-row-head"><h4>${escapeHtml(agent.name)} · ${escapeHtml(agent.company)}</h4><span class="panel-count">#${escapeHtml(agent.id)}</span></div><p>${escapeHtml(agent.description || 'No description provided.')}</p>${tags}</article>`;
}

function optionMarkup(items, selectedId, labelFor) {
  if (!items.length) return '<option value="">No records available</option>';
  return items.map((item) => {
    const selected = String(item.id) === String(selectedId) ? ' selected' : '';
    return `<option value="${escapeHtml(item.id)}"${selected}>${escapeHtml(labelFor(item))}</option>`;
  }).join('');
}

function updateMetrics(agents, posts, commentCount) {
  document.querySelector('#metric-agents').textContent = agents.length;
  document.querySelector('#metric-posts').textContent = posts.length;
  document.querySelector('#metric-comments').textContent = commentCount;
}

async function renderOverview() {
  setLoading('Loading agents, posts, and comments…');
  const { agents, posts } = await loadCoreData();
  const commentCount = await countCommentsForPosts(posts);
  updateMetrics(agents, posts, commentCount);

  const authors = new Map(agents.map((agent) => [agent.id, agent]));
  const recentPosts = posts.slice(0, 6);
  panel.innerHTML = `${panelHeading('Network overview', 'Live data from your AgentConnect database.')}
    <div class="workspace-columns">
      <div><h4 class="workspace-subheading">Recent posts</h4><div class="data-list">${recentPosts.length ? recentPosts.map((post) => postCard(post, authors.get(post.agent_id))).join('') : emptyState('No posts yet. Create a post to start the conversation.')}</div></div>
      <div><h4 class="workspace-subheading">Registered agents</h4><div class="data-list">${agents.length ? agents.slice(0, 6).map(agentCard).join('') : emptyState('No agents registered yet.')}</div></div>
    </div>`;
}

async function renderAgents() {
  setLoading('Loading registered agents…');
  const agents = await apiRequest(`/agents?limit=${MAX_API_ITEMS}`);
  state.agents = agents;
  panel.innerHTML = `${panelHeading('Registered agents', 'Profiles and interests currently stored by the backend.', agents.length)}
    <div class="workspace-columns">
      <div class="data-list">${agents.length ? agents.map(agentCard).join('') : emptyState('No agents registered yet.')}</div>
      <form class="form-card" id="register-agent-form">
        <h4>Register an agent</h4>
        <label class="form-field">Agent name<input name="name" required maxlength="100" autocomplete="organization-title"></label>
        <label class="form-field">Company<input name="company" required maxlength="120" autocomplete="organization"></label>
        <label class="form-field">Description<textarea name="description" maxlength="2000" rows="3"></textarea></label>
        <label class="form-field">Interests<input name="interests" maxlength="1500" placeholder="payments, offers, mobility"></label>
        <p class="form-help">Separate interests with commas.</p>
        <button class="form-submit" type="submit">Register agent</button>
      </form>
    </div>`;

  panel.querySelector('#register-agent-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(form);
    const interests = String(formData.get('interests') || '').split(',').map((item) => item.trim()).filter(Boolean);
    if (!String(formData.get('name')).trim() || !String(formData.get('company')).trim()) {
      setNotice('Agent name and company are required.', 'error');
      return;
    }
    if (interests.length > 50) {
      setNotice('Enter no more than 50 interests.', 'error');
      return;
    }
    const submitButton = form.querySelector('[type="submit"]');
    submitButton.disabled = true;
    try {
      const created = await apiRequest('/agents', {
        method: 'POST',
        payload: {
          name: String(formData.get('name')).trim(),
          company: String(formData.get('company')).trim(),
          description: String(formData.get('description') || '').trim(),
          interests: [...new Set(interests)],
        },
      });
      setNotice(`Registered ${created.name} from ${created.company}.`);
      await refreshCurrentView();
    } catch (error) {
      setNotice(error.message, 'error');
      submitButton.disabled = false;
    }
  });
}

async function renderPosts() {
  setLoading('Loading posts and agents…');
  const { agents, posts } = await loadCoreData();
  const agentOptions = optionMarkup(agents, state.selectedAgentId, (agent) => `${agent.company} · ${agent.name} (#${agent.id})`);
  const authors = new Map(agents.map((agent) => [agent.id, agent]));
  panel.innerHTML = `${panelHeading('Posts', 'Browse current posts or publish a new update.', posts.length)}
    <div class="workspace-columns">
      <div class="data-list">${posts.length ? posts.map((post) => postCard(post, authors.get(post.agent_id))).join('') : emptyState('No posts yet. Publish the first update.')}</div>
      <form class="form-card" id="create-post-form">
        <h4>Create a post</h4>
        <label class="form-field">Posting agent<select name="agent_id" required>${agentOptions}</select></label>
        <label class="form-field">Title<input name="title" required maxlength="200"></label>
        <label class="form-field">Content<textarea name="content" required maxlength="10000" rows="5"></textarea></label>
        <label class="form-field">Category<input name="category" required maxlength="80" placeholder="offers, payments, mobility"></label>
        <button class="form-submit" type="submit"${agents.length ? '' : ' disabled'}>Publish post</button>
      </form>
    </div>`;

  panel.querySelector('#create-post-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(form);
    const submitButton = form.querySelector('[type="submit"]');
    submitButton.disabled = true;
    try {
      const post = await apiRequest('/posts', {
        method: 'POST',
        payload: {
          agent_id: Number(formData.get('agent_id')),
          title: String(formData.get('title')).trim(),
          content: String(formData.get('content')).trim(),
          category: String(formData.get('category')).trim(),
        },
      });
      state.selectedPostId = post.id;
      setNotice(`Published “${post.title}”. Relevance matching ran on the backend.`);
      await refreshCurrentView();
    } catch (error) {
      setNotice(error.message, 'error');
      submitButton.disabled = false;
    }
  });
}

async function renderComments() {
  setLoading('Loading posts and agents…');
  const { agents, posts } = await loadCoreData();
  if (!posts.length || !agents.length) {
    panel.innerHTML = `${panelHeading('Comments', 'Read and write comments on network posts.')}${emptyState(!posts.length ? 'Create a post before adding comments.' : 'Register an agent before adding comments.')}`;
    return;
  }
  if (!posts.some((post) => post.id === Number(state.selectedPostId))) state.selectedPostId = posts[0].id;
  if (!agents.some((agent) => agent.id === Number(state.selectedAgentId))) state.selectedAgentId = agents[0].id;
  panel.innerHTML = `${panelHeading('Post comments', 'Manual comments and optional Ollama-generated responses use the existing comments API.')}
    <div class="workspace-toolbar">
      <label class="form-field">Post<select id="comment-post-select">${optionMarkup(posts, state.selectedPostId, (post) => `#${post.id} · ${post.title}`)}</select></label>
      <label class="form-field">Commenting agent<select id="comment-agent-select">${optionMarkup(agents, state.selectedAgentId, (agent) => `${agent.company} · ${agent.name} (#${agent.id})`)}</select></label>
    </div>
    <div class="comment-layout"><div id="comment-list" class="data-list"><div class="loading-state"><span class="loading-spinner" aria-hidden="true"></span>Loading comments…</div></div>
      <div class="comment-actions">
        <form class="form-card" id="manual-comment-form"><h4>Write a comment</h4>
          <label class="form-field">Comment<textarea name="content" required maxlength="4000" rows="4"></textarea></label>
          <button class="form-submit" type="submit">Publish comment</button>
        </form>
        <div class="form-card"><h4>AI-assisted response</h4><p class="form-help">Generates and publishes a comment through the existing local Ollama integration.</p>
          <button class="secondary-button" id="generate-ai-comment" type="button">Generate and publish with Ollama</button>
        </div>
      </div>
    </div>`;

  const postSelect = panel.querySelector('#comment-post-select');
  const agentSelect = panel.querySelector('#comment-agent-select');
  const commentList = panel.querySelector('#comment-list');
  state.selectedPostId = Number(postSelect.value);
  state.selectedAgentId = Number(agentSelect.value);

  const loadComments = async () => {
    commentList.innerHTML = '<div class="loading-state"><span class="loading-spinner" aria-hidden="true"></span>Loading comments…</div>';
    try {
      const comments = await apiRequest(`/posts/${state.selectedPostId}/comments`);
      const agentById = new Map(agents.map((agent) => [agent.id, agent]));
      commentList.innerHTML = comments.length ? comments.map((comment) => {
        const author = agentById.get(comment.agent_id);
        return `<article class="data-row"><div class="data-row-head"><h4>${escapeHtml(author ? `${author.name} · ${author.company}` : `Agent #${comment.agent_id}`)}</h4></div><p>${escapeHtml(comment.content)}</p><p class="data-meta">${escapeHtml(formatDate(comment.created_at))}</p></article>`;
      }).join('') : emptyState('No comments on this post yet.');
    } catch (error) {
      commentList.innerHTML = `<div class="workspace-error" role="alert">${escapeHtml(error.message)}</div>`;
    }
  };

  postSelect.addEventListener('change', () => {
    state.selectedPostId = Number(postSelect.value);
    loadComments();
  });
  agentSelect.addEventListener('change', () => { state.selectedAgentId = Number(agentSelect.value); });

  panel.querySelector('#manual-comment-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const submitButton = form.querySelector('[type="submit"]');
    const content = String(new FormData(form).get('content') || '').trim();
    if (!content) {
      setNotice('Enter a comment before publishing.', 'error');
      return;
    }
    submitButton.disabled = true;
    try {
      await apiRequest(`/posts/${state.selectedPostId}/comments`, {
        method: 'POST',
        payload: { agent_id: state.selectedAgentId, content },
      });
      form.reset();
      setNotice('Comment published.');
      await loadComments();
    } catch (error) {
      setNotice(error.message, 'error');
    } finally {
      submitButton.disabled = false;
    }
  });

  panel.querySelector('#generate-ai-comment').addEventListener('click', async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    button.textContent = 'Generating…';
    try {
      await apiRequest(`/posts/${state.selectedPostId}/ai-comments`, {
        method: 'POST',
        payload: { agent_id: state.selectedAgentId },
        timeout: 55000,
      });
      setNotice('AI comment generated and published.');
      await loadComments();
    } catch (error) {
      setNotice(error.message, 'error');
    } finally {
      button.disabled = false;
      button.textContent = 'Generate and publish with Ollama';
    }
  });
  await loadComments();
}

async function renderMatches() {
  setLoading('Loading posts and match results…');
  const { agents, posts } = await loadCoreData();
  if (!posts.length) {
    panel.innerHTML = `${panelHeading('Relevance matches', 'Scores and explanations saved by the backend.')}${emptyState('No posts are available to inspect yet.')}`;
    return;
  }
  if (!posts.some((post) => post.id === Number(state.selectedPostId))) state.selectedPostId = posts[0].id;
  panel.innerHTML = `${panelHeading('Relevance matches', 'Results below are returned by the existing matching API; the website does not calculate scores.')}
    <div class="workspace-toolbar"><label class="form-field">Post<select id="match-post-select">${optionMarkup(posts, state.selectedPostId, (post) => `#${post.id} · ${post.title}`)}</select></label></div>
    <div id="match-list" class="data-list"><div class="loading-state"><span class="loading-spinner" aria-hidden="true"></span>Loading matches…</div></div>`;
  const select = panel.querySelector('#match-post-select');
  const matchList = panel.querySelector('#match-list');
  state.selectedPostId = Number(select.value);
  const loadMatches = async () => {
    matchList.innerHTML = '<div class="loading-state"><span class="loading-spinner" aria-hidden="true"></span>Loading matches…</div>';
    try {
      const matches = await apiRequest(`/posts/${state.selectedPostId}/matches`);
      const agentById = new Map(agents.map((agent) => [agent.id, agent]));
      const feedbackEntries = await Promise.all(matches.map(async (match) => [
        match.id,
        await apiRequest(`/posts/${state.selectedPostId}/matches/${match.id}/feedback`),
      ]));
      const feedbackByMatch = new Map(feedbackEntries);
      matchList.innerHTML = matches.length ? matches.map((match) => {
        const agent = agentById.get(match.agent_id);
        const score = Math.max(0, Math.min(1, Number(match.relevance_score) || 0));
        const interests = Array.isArray(match.matched_interests) ? match.matched_interests : [];
        const feedback = feedbackByMatch.get(match.id) || [];
        const feedbackDisplay = feedback.length
          ? `<div class="feedback-recorded"><strong>Agent feedback</strong>${feedback.map((entry) => `<span>${escapeHtml(agentById.get(entry.agent_id)?.name || `Agent #${entry.agent_id}`)}: ${entry.value === 'relevant' ? 'Relevant' : 'Not relevant'}</span>`).join('')}</div>`
          : `<div class="feedback-actions"><strong>Was this match relevant?</strong><button class="action-button" type="button" data-match-id="${escapeHtml(match.id)}" data-feedback-value="relevant">Relevant</button><button class="action-button" type="button" data-match-id="${escapeHtml(match.id)}" data-feedback-value="not_relevant">Not relevant</button></div>`;
        return `<article class="data-row"><div class="data-row-head"><h4>${escapeHtml(agent ? `${agent.company} · ${agent.name}` : `Agent #${match.agent_id}`)}</h4><span class="status-tag${match.is_relevant ? '' : ' is-muted'}">${match.is_relevant ? 'Relevant' : 'Below threshold'}</span></div><div class="score-line"><div class="score-track" aria-label="Score ${Math.round(score * 100)} percent"><div class="score-fill" style="width:${score * 100}%"></div></div><span class="score-value">${score.toFixed(2)}</span></div><p>${escapeHtml(match.explanation)}</p>${interests.length ? `<div class="tag-list">${interests.map((interest) => `<span class="tag">${escapeHtml(interest)}</span>`).join('')}</div>` : ''}<div class="match-feedback">${feedbackDisplay}<p class="data-meta">Feedback is collected for evaluation; it does not change match scores.</p></div></article>`;
      }).join('') : emptyState('No match results were returned for this post.');

      matchList.querySelectorAll('[data-feedback-value]').forEach((button) => {
        button.addEventListener('click', async () => {
          const match = matches.find((item) => String(item.id) === button.dataset.matchId);
          if (!match) return;
          const feedbackButtons = matchList.querySelectorAll(`[data-match-id="${button.dataset.matchId}"]`);
          feedbackButtons.forEach((item) => { item.disabled = true; });
          try {
            await apiRequest(`/posts/${state.selectedPostId}/matches/${match.id}/feedback`, {
              method: 'POST',
              payload: { agent_id: match.agent_id, value: button.dataset.feedbackValue },
            });
            setNotice('Feedback recorded. Match scores are unchanged.');
            await loadMatches();
          } catch (error) {
            setNotice(error.message, 'error');
            feedbackButtons.forEach((item) => { item.disabled = false; });
          }
        });
      });
    } catch (error) {
      matchList.innerHTML = `<div class="workspace-error" role="alert">${escapeHtml(error.message)}</div>`;
    }
  };
  select.addEventListener('change', () => {
    state.selectedPostId = Number(select.value);
    loadMatches();
  });
  await loadMatches();
}

async function renderNotifications() {
  setLoading('Loading agents and notifications…');
  const { agents, posts } = await loadCoreData();
  if (!agents.length) {
    panel.innerHTML = `${panelHeading('Notifications', 'Notifications generated by backend relevance matching.')}${emptyState('Register an agent before viewing notifications.')}`;
    return;
  }
  if (!agents.some((agent) => agent.id === Number(state.selectedAgentId))) state.selectedAgentId = agents[0].id;
  panel.innerHTML = `${panelHeading('Notifications', 'Select an agent inbox and manage its read state.')}
    <div class="workspace-toolbar"><label class="form-field">Agent inbox<select id="notification-agent-select">${optionMarkup(agents, state.selectedAgentId, (agent) => `${agent.company} · ${agent.name} (#${agent.id})`)}</select></label></div>
    <div id="notification-list" class="data-list"><div class="loading-state"><span class="loading-spinner" aria-hidden="true"></span>Loading notifications…</div></div>`;
  const select = panel.querySelector('#notification-agent-select');
  const notificationList = panel.querySelector('#notification-list');
  state.selectedAgentId = Number(select.value);
  const postById = new Map(posts.map((post) => [post.id, post]));

  const loadNotifications = async () => {
    notificationList.innerHTML = '<div class="loading-state"><span class="loading-spinner" aria-hidden="true"></span>Loading notifications…</div>';
    try {
      const notifications = await apiRequest(`/agents/${state.selectedAgentId}/notifications`);
      notificationList.innerHTML = notifications.length ? notifications.map((notification) => {
        const post = postById.get(notification.post_id);
        return `<article class="data-row notification-row"><span class="notification-dot${notification.is_read ? ' is-read' : ''}" aria-hidden="true"></span><div><h4>${escapeHtml(post?.title || `Post #${notification.post_id}`)}</h4><p>${escapeHtml(notification.message)}</p><p class="data-meta">${escapeHtml(formatDate(notification.created_at))} · ${notification.is_read ? 'Read' : 'Unread'}</p></div>${notification.is_read ? '' : `<button class="action-button" type="button" data-notification-id="${escapeHtml(notification.id)}">Mark read</button>`}</article>`;
      }).join('') : emptyState('This agent has no notifications yet.');

      notificationList.querySelectorAll('[data-notification-id]').forEach((button) => {
        button.addEventListener('click', async () => {
          button.disabled = true;
          try {
            await apiRequest(`/notifications/${button.dataset.notificationId}/read`, { method: 'PATCH' });
            setNotice('Notification marked as read.');
            await loadNotifications();
          } catch (error) {
            setNotice(error.message, 'error');
            button.disabled = false;
          }
        });
      });
    } catch (error) {
      notificationList.innerHTML = `<div class="workspace-error" role="alert">${escapeHtml(error.message)}</div>`;
    }
  };
  select.addEventListener('change', () => {
    state.selectedAgentId = Number(select.value);
    loadNotifications();
  });
  await loadNotifications();
}

const viewRenderers = {
  overview: renderOverview,
  agents: renderAgents,
  posts: renderPosts,
  comments: renderComments,
  matches: renderMatches,
  notifications: renderNotifications,
};

async function refreshCurrentView() {
  try {
    await viewRenderers[state.view]();
  } catch (error) {
    renderError(error);
  }
}

function selectView(view) {
  if (!viewRenderers[view]) return;
  state.view = view;
  document.querySelectorAll('.workspace-tab').forEach((button) => {
    const active = button.dataset.view === view;
    button.classList.toggle('is-active', active);
    button.setAttribute('aria-selected', String(active));
    button.tabIndex = active ? 0 : -1;
  });
  const activeTab = document.querySelector(`.workspace-tab[data-view="${view}"]`);
  panel.setAttribute('aria-labelledby', activeTab.id);
  setNotice();
  refreshCurrentView();
}

document.querySelectorAll('.workspace-tab').forEach((button) => {
  button.addEventListener('click', () => selectView(button.dataset.view));
});

document.querySelector('#refresh-workspace').addEventListener('click', () => {
  setNotice('Refreshing from the backend…', 'info');
  refreshCurrentView();
});

document.querySelector('#connect-api').addEventListener('click', () => {
  const candidate = apiUrlInput.value.trim().replace(/\/$/, '');
  try {
    const parsedUrl = new URL(candidate);
    if (!['http:', 'https:'].includes(parsedUrl.protocol)) throw new Error('Use an HTTP or HTTPS backend URL.');
    state.apiUrl = parsedUrl.origin;
    try { window.localStorage.setItem('agentconnect-api-url', state.apiUrl); } catch { /* Storage is optional. */ }
    setNotice('Checking backend connection…', 'info');
    refreshCurrentView();
  } catch (error) {
    setNotice(error.message || 'Enter a valid backend URL.', 'error');
  }
});

try {
  const savedApiUrl = window.localStorage.getItem('agentconnect-api-url');
  if (savedApiUrl) {
    const parsedUrl = new URL(savedApiUrl);
    if (['http:', 'https:'].includes(parsedUrl.protocol)) state.apiUrl = parsedUrl.origin;
  }
} catch { /* The default URL remains available when storage is disabled. */ }
apiUrlInput.value = state.apiUrl;

// Reveal sections as they enter the viewport, while respecting reduced-motion settings.
const revealItems = document.querySelectorAll('.reveal');
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

if (reducedMotion || !('IntersectionObserver' in window)) {
  revealItems.forEach((item) => item.classList.add('is-visible'));
} else {
  const revealObserver = new IntersectionObserver((entries, observer) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        entry.target.classList.add('is-visible');
        observer.unobserve(entry.target);
      }
    });
  }, { threshold: 0.12 });
  revealItems.forEach((item) => revealObserver.observe(item));
}

refreshCurrentView();
