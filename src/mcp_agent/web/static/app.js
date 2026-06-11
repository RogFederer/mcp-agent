// ── 状态 ────────────────────────────────────────────────
let currentSessionId = null;
let currentStreamBuffer = null; // 正在流式追加的消息元素

// ── 初始化 ──────────────────────────────────────────────
async function init() {
  await loadSessions();
  await checkHealth();
}
init();

// ── 健康检查 ────────────────────────────────────────────
async function checkHealth() {
  try {
    const r = await fetch('/api/health');
    const d = await r.json();
    document.getElementById('status-bar').innerHTML =
      `工具: ${d.tools} | MCP: ${d.mcp_connected ? '已连接' : '未连接'}`;
  } catch(e) {
    document.getElementById('status-bar').textContent = '服务未就绪';
  }
}

// ── 发送消息 ────────────────────────────────────────────
async function sendMessage() {
  const input = document.getElementById('msg-input');
  const msg = input.value.trim();
  if (!msg) return;

  input.value = '';
  document.getElementById('send-btn').disabled = true;
  hideWelcome();

  // 显示用户消息
  addMessage('user', msg);

  // 创建 AI 回复气泡
  const aiBubble = addMessage('assistant', '', true);
  currentStreamBuffer = aiBubble;

  try {
    const resp = await fetch('/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: msg, session_id: currentSessionId }),
    });

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let fullText = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        try {
          const data = JSON.parse(line.slice(6));
          if (data.start) {
            // 会话已创建，立即刷新侧边栏（不等完整回复）
            currentSessionId = data.session_id;
            loadSessions();
          } else if (data.token) {
            fullText += data.token;
            updateAssistantBubble(aiBubble, fullText);
          } else if (data.done) {
            currentSessionId = data.session_id;
            finishAssistantBubble(aiBubble, fullText);
            await loadSessions();
          } else if (data.error) {
            updateAssistantBubble(aiBubble, '错误: ' + data.error);
            finishAssistantBubble(aiBubble, '错误: ' + data.error);
          }
        } catch(e) { /* skip malformed lines */ }
      }
    }
  } catch(e) {
    updateAssistantBubble(aiBubble, '网络错误: ' + e.message);
    finishAssistantBubble(aiBubble, '');
  } finally {
    document.getElementById('send-btn').disabled = false;
    document.getElementById('msg-input').focus();
  }
}

// ── 消息渲染 ────────────────────────────────────────────
function addMessage(role, content, streaming = false) {
  const container = document.getElementById('chat-messages');
  const div = document.createElement('div');
  div.className = 'flex mb-4 ' + (role === 'user' ? 'justify-end' : 'justify-start');

  const bubble = document.createElement('div');
  const baseClass = role === 'user'
    ? 'bg-cyan-600 text-white rounded-2xl rounded-br-md'
    : 'bg-white border border-gray-200 rounded-2xl rounded-bl-md';
  bubble.className = baseClass + ' px-4 py-3 max-w-[75%] shadow-sm';

  if (streaming) {
    bubble.classList.add('typing');
  }

  const contentDiv = document.createElement('div');
  contentDiv.className = 'msg-content text-sm leading-relaxed';
  contentDiv.innerHTML = streaming ? '' : marked.parse(content || '');
  bubble.appendChild(contentDiv);
  div.appendChild(bubble);
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
  return contentDiv;
}

function updateAssistantBubble(el, text) {
  el.innerHTML = marked.parse(text) + '<span class="typing"></span>';
  const container = document.getElementById('chat-messages');
  container.scrollTop = container.scrollHeight;
}

function finishAssistantBubble(el, text) {
  if (text) el.innerHTML = marked.parse(text);
  el.parentElement.classList.remove('typing');
  currentStreamBuffer = null;
}

function hideWelcome() {
  const w = document.getElementById('welcome-msg');
  if (w) w.style.display = 'none';
}

// ── 会话管理 ────────────────────────────────────────────
async function loadSessions() {
  try {
    const r = await fetch('/api/sessions');
    const d = await r.json();
    const list = document.getElementById('session-list');

    if (!d.sessions || d.sessions.length === 0) {
      list.innerHTML = '<p class="text-xs text-gray-400 text-center mt-4">暂无历史会话</p>';
      return;
    }

    list.innerHTML = d.sessions.map(s => {
      const escTitle = escHtml(s.title || '新对话');
      const rawTitle = (s.title || '新对话').replace(/\\/g, '\\\\').replace(/'/g, "\\'");
      return `<div class="p-2 mb-1 rounded-lg cursor-pointer hover:bg-gray-50 text-sm group relative ${s.id === currentSessionId ? 'bg-cyan-50 border border-cyan-200' : ''}"
           onclick="switchSession('${s.id}')">
        <div class="flex items-center justify-between gap-1">
          <div class="text-gray-700 truncate flex-1 min-w-0">${escTitle}</div>
          <button class="shrink-0 text-gray-300 hover:text-gray-500 px-1 rounded opacity-0 group-hover:opacity-100 transition leading-none text-base"
            onclick="showContextMenu('${s.id}', '${rawTitle}', event)" title="更多操作">
            ···
          </button>
        </div>
        <div class="text-xs text-gray-400 mt-0.5">${fmtTime(s.updated_at)} ${s.skill ? '· '+s.skill : ''}</div>
      </div>`;
    }).join('');
  } catch(e) { /* ignore */ }
}

async function newChat() {
  currentSessionId = null;
  currentStreamBuffer = null;
  document.getElementById('chat-messages').innerHTML =
    '<div class="text-center text-gray-400 mt-20" id="welcome-msg"><div class="text-5xl mb-4">🚗</div><p class="text-lg font-medium text-gray-600">mcp-agent 城市出行助手</p><p class="text-sm mt-2">告诉我你的出行需求，我来帮你规划路线</p></div>';
  await loadSessions();
}

async function switchSession(sid) {
  currentSessionId = sid;
  document.getElementById('chat-messages').innerHTML = '';
  hideWelcome();

  try {
    const r = await fetch(`/api/sessions/${sid}/messages`);
    const d = await r.json();
    if (d.messages) {
      for (const m of d.messages) {
        if (m.role === 'user') addMessage('user', m.content || '');
        else if (m.role === 'assistant') addMessage('assistant', m.content || '');
      }
    }
  } catch(e) { /* ignore */ }
  await loadSessions();
  document.getElementById('msg-input').focus();
}

async function deleteSession() {
  const sid = contextMenuSessionId;
  hideContextMenu();
  if (!sid) return;
  // 把 sid 存到删除弹窗的 DOM 上，避免 hideContextMenu 清掉变量
  document.getElementById('delete-modal').dataset.sid = sid;
  showDeleteModal();
}

function escHtml(s) {
  if (!s) return '';
  return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function fmtTime(iso) {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    return d.toLocaleString('zh-CN', { month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit' });
  } catch(e) { return iso?.slice(5,16) || ''; }
}

// ── 右键菜单 ────────────────────────────────────────────
let contextMenuSessionId = null;
let contextMenuSessionTitle = '';

function showContextMenu(sid, title, event) {
  event.stopPropagation();
  contextMenuSessionId = sid;
  contextMenuSessionTitle = title;
  const menu = document.getElementById('context-menu');
  menu.style.display = 'block';
  // 防止溢出屏幕
  const x = Math.min(event.clientX, window.innerWidth - 160);
  const y = Math.min(event.clientY, window.innerHeight - 100);
  menu.style.left = x + 'px';
  menu.style.top = y + 'px';
}

function hideContextMenu() {
  document.getElementById('context-menu').style.display = 'none';
  contextMenuSessionId = null;
}

async function renameSession() {
  const sid = contextMenuSessionId;
  const oldTitle = contextMenuSessionTitle;
  hideContextMenu();
  if (!sid) return;
  // 弹出自定义重命名弹窗，预填原标题
  showRenameModal(sid, oldTitle);
}

// ── 重命名弹窗 ──────────────────────────────────────────
function showRenameModal(sid, oldTitle) {
  const input = document.getElementById('rename-input');
  input.value = oldTitle;
  input.setSelectionRange(0, oldTitle.length);  // 全选，方便直接输入替换
  document.getElementById('rename-modal').style.display = 'flex';
  // 把 sid 临时存 input 上
  input.dataset.sid = sid;
  setTimeout(() => input.focus(), 50);
}

function hideRenameModal() {
  document.getElementById('rename-modal').style.display = 'none';
}

async function confirmRename() {
  const input = document.getElementById('rename-input');
  const sid = input.dataset.sid;
  const newTitle = input.value.trim();
  if (!newTitle || !sid) return;

  try {
    await fetch(`/api/sessions/${sid}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: newTitle }),
    });
    hideRenameModal();
    await loadSessions();
  } catch(e) { /* ignore */ }
}

// ── 删除确认弹窗 ────────────────────────────────────────
function showDeleteModal() {
  document.getElementById('delete-modal').style.display = 'flex';
}

function hideDeleteModal() {
  document.getElementById('delete-modal').style.display = 'none';
}

async function confirmDelete() {
  hideDeleteModal();
  const modal = document.getElementById('delete-modal');
  const sid = modal.dataset.sid;
  modal.dataset.sid = '';
  if (!sid) return;
  await fetch(`/api/sessions/${sid}`, { method: 'DELETE' });
  if (currentSessionId === sid) newChat();
  await loadSessions();
}

// ── 工具弹窗 ────────────────────────────────────────────
let toolsCache = null;

async function showToolsModal() {
  const modal = document.getElementById('tools-modal');
  modal.style.display = 'flex';

  if (toolsCache) {
    renderToolsList(toolsCache);
    return;
  }

  try {
    const r = await fetch('/api/tools');
    const d = await r.json();
    toolsCache = d.tools || [];
    document.getElementById('tools-count').textContent = `(${toolsCache.length})`;
    renderToolsList(toolsCache);
  } catch(e) {
    document.getElementById('tools-list-body').innerHTML =
      '<p class="text-sm text-red-400">加载失败</p>';
  }
}

function renderToolsList(tools) {
  document.getElementById('tools-list-body').innerHTML = tools.map(t =>
    `<div class="border border-gray-100 rounded-xl p-4 hover:border-cyan-200 transition">
      <div class="flex items-center gap-2 mb-1.5">
        <code class="text-xs bg-gray-100 px-2 py-0.5 rounded text-gray-600 font-mono">${escHtml(t.name)}</code>
        <span class="text-[10px] text-gray-400 uppercase">${escHtml(t.source || '')}</span>
      </div>
      <p class="text-sm text-gray-600">${escHtml(t.description || '无描述')}</p>
    </div>`
  ).join('');
}

function hideToolsModal() {
  document.getElementById('tools-modal').style.display = 'none';
}

// ── 全局事件 ────────────────────────────────────────────
document.addEventListener('click', (e) => {
  if (!e.target.closest('#context-menu') && !e.target.closest('[onclick*="showContextMenu"]')) {
    hideContextMenu();
  }
});

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    hideContextMenu();
    hideToolsModal();
    hideRenameModal();
    hideDeleteModal();
  }
});
