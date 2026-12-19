'use strict';

const icons = {
  book: 'M10 5Q6.5 2 2 4v12q4.5-2 8 1 3.5-3 8-1V4q-4.5-2-8 1v12',
  mark: 'M3 16.5 8 6.5l3.5 6 2.5-4 4 8H3m4-4.5h4.5m2 2H17',
  plus: 'M10 4.5v11M4.5 10h11',
  compass: 'M10 17.5a7.5 7.5 0 1 0 0-15 7.5 7.5 0 0 0 0 15zm-2.8-4.7 1.3-4.3 4.3-1.3-1.3 4.3-4.3 1.3z',
  gallery: 'M3.5 4.5h5v5h-5zm8 0h5v5h-5zm-8 8h5v5h-5zm8 0h5v5h-5z',
  network: 'M3.5 16.5 7.5 4.5l4.5 9.5 4.5-7M3 6.5h4.5m4.5 7h5',
  mountain: 'M2.5 16 7.5 6l3.5 6.5 2.5-3.5 4 7H2.5m3.5-6 1.5 1.5L9 10',
  upload: 'M10 13.5V4m-3.5 3.5L10 4l3.5 3.5M4 13.5V16h12v-2.5',
  skill: 'M6.5 3h7v4h3.5v10H3V7h3.5zm0 7.5h7m-7 3.5h4.5',
  plug: 'M7 3v4m6-4v4M5 7h10v2.5a5 5 0 0 1-10 0V7zm5 7.5V18',
  globe: 'M10 17.5a7.5 7.5 0 1 0 0-15 7.5 7.5 0 0 0 0 15zM2.8 10h14.4M10 2.5c2 2 3 4.6 3 7.5s-1 5.5-3 7.5c-2-2-3-4.6-3-7.5s1-5.5 3-7.5z',
  settings: 'M10 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zm6.5-2.5a6.6 6.6 0 0 0-.1-1l1.8-1.4-1.7-3-2.1.8a6.7 6.7 0 0 0-1.7-1L12.3 2h-3.4l-.4 2.4a6.7 6.7 0 0 0-1.7 1l-2.1-.8-1.7 3L4.8 9a6.6 6.6 0 0 0 0 2l-1.8 1.4 1.7 3 2.1-.8a6.7 6.7 0 0 0 1.7 1l.4 2.4h3.4l.4-2.4a6.7 6.7 0 0 0 1.7-1l2.1.8 1.7-3L16.4 11c.1-.3.1-.7.1-1z',
  chat: 'M3.5 4.5h13v9h-7.5l-4 3.5v-3.5h-1.5z',
  edit: 'm4.5 14 8.5-8.5 2.5 2.5L7 16.5H4.5zm7-7 2.5 2.5',
  sliders: 'M3.5 5.5h13M3.5 10h13M3.5 14.5h13M7.5 3.5v4M12.5 8v4M6.5 12.5v4',
  menu: 'M3.5 5.5h13M3.5 10h13M3.5 14.5h13',
  clip: 'M7.5 11.5 12 7a2.5 2.5 0 0 1 3.5 3.5l-5.5 5.5a4 4 0 0 1-5.7-5.7l5.5-5.5',
  send: 'M10 16V4m-4.5 4.5L10 4l4.5 4.5',
  download: 'M10 4v9.5m-3.5-3.5L10 13.5l3.5-3.5M4 14v2.5h12V14',
  layers: 'm3 7.5 7-3.5 7 3.5-7 3.5zm0 3.5 7 3.5 7-3.5M3 14.5 10 18l7-3.5',
  close: 'm5 5 10 10M15 5 5 15',
  file: 'M5.5 3h6l3.5 3.5V17h-9.5zM8 10h4m-4 3h4',
  search: 'M13.5 8.5a5 5 0 1 1-10 0 5 5 0 0 1 10 0zm-1.4 3.6L16.5 16.5',
  person: 'M10 4a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM4 16.5v-.8c0-2.5 2.7-3.7 6-3.7s6 1.2 6 3.7v.8',
  expand: 'M4 8.5V4h4.5M16 8.5V4h-4.5M4 11.5V16h4.5M16 11.5V16h-4.5',
  share: 'M10 12.5V3.5m-3 3L10 3.5l3 3M4.5 10.5V16h11v-5.5',
  copy: 'M7 7h9v9H7zM4 13V4h9',
  check: 'm4.5 10.5 3.5 3.5 7.5-8',
  sidebarLeft: 'M3.5 4h13v12h-13zm4.5 0v12',
  sidebarRight: 'M3.5 4h13v12h-13zm8.5 0v12',
  chevronRight: 'm7.5 5 5 5-5 5',
  stop: 'M5.5 5.5h9v9h-9z',
  refresh: 'M16 10a6 6 0 1 1-1.6-4.1M16 4v3.5h-3.5'
};

const STARTERS = [
  {
    title: '地形制图与论文出图',
    desc: '基于当前 DEM 绘制地形等高线图并导出高清矢量 PDF',
    prompt: '请检查当前对话中的高程图层，统计海拔分布特征，并输出一张适合论文配图的地形图与统计摘要。'
  },
  {
    title: 'OSM 空间缓冲与分析',
    desc: '对下载的道路或水系矢量做米制投影缓冲与面积核算',
    prompt: '请对当前对话中的矢量图层检查坐标系，重投影到合适的 UTM 平面坐标系后做 50 米缓冲区分析，并总结面积变化。'
  },
  {
    title: '自动配置 GIS MCP',
    desc: '检测本机 QGIS 桌面插件与 ArcGIS Pro 环境并验证连接',
    prompt: '/gis'
  },
  {
    title: '数据探索与统计诊断',
    desc: '对上传的表格或空间属性数据做分布检查与分组对比',
    prompt: '请帮我探索当前对话中的数据文件，输出缺失值检查、各组统计摘要以及关键指标对比图。'
  }
];

const $ = id => document.getElementById(id);
function icon(name) {
  return `<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[name] || ''}"/></svg>`;
}
document.querySelectorAll('[data-icon]').forEach(el => {
  el.innerHTML = icon(el.dataset.icon);
});

let state;
let selected = localStorage.getItem('research-thread');
let activeLayer = null;
let pendingRefresh = null;
let requestVersion = 0;
let notificationTimer = null;
let currentView = 'workspace';
const drafts = new Map();
const expandedThreads = new Set();

const target = () => state?.threads.find(thread => thread.id === selected);
const fileURL = (id, name) => `/api/files/${id}/${encodeURIComponent(name)}`;

function setSidebarOpen(open) {
  $('sidebar').classList.toggle('open', open);
  $('sidebar-backdrop').hidden = !open;
}

function setView(view) {
  currentView = view;
  displayView(view);
}

function displayView(view) {
  const isWorkspace = view === 'workspace';
  $('view-workspace').hidden = !isWorkspace;
  $('view-community').hidden = isWorkspace;
  $('nav-workspace').classList.toggle('active', isWorkspace);
  $('nav-community').classList.toggle('active', !isWorkspace);
  if (isWorkspace) {
    $('nav-workspace').setAttribute('aria-current', 'page');
    $('nav-community').removeAttribute('aria-current');
  } else {
    $('nav-community').setAttribute('aria-current', 'page');
    $('nav-workspace').removeAttribute('aria-current');
  }
  setSidebarOpen(false);
}
window.setView = setView;

async function api(path, data, file) {
  const options = data === undefined && !file
    ? {}
    : {
        method: 'POST',
        headers: file ? { 'X-Filename': encodeURIComponent(file.name) } : { 'Content-Type': 'application/json' },
        body: file || JSON.stringify(data)
      };
  const response = await fetch('/api/' + path, options);
  const result = await response.json();
  if (!response.ok) throw Error(result.error || '请求失败。');
  return result;
}

function notice(text, error = false) {
  const node = $('notice');
  node.textContent = text;
  node.hidden = false;
  node.classList.toggle('error', error);
  clearTimeout(notificationTimer);
  notificationTimer = setTimeout(() => { node.hidden = true; }, error ? 8500 : 3400);
}

async function refresh(scroll = false) {
  const version = ++requestVersion;
  const next = await api('state');
  if (version !== requestVersion) return;
  const previous = state;
  state = next;
  if (!target()) selected = state.threads[0]?.id;
  if (selected) localStorage.setItem('research-thread', selected);
  refreshP0(previous);
  show(scroll);
  clearTimeout(pendingRefresh);
  if (state.running.length || (state.downloads || []).some(task => ['queued', 'running', 'importing'].includes(task.state))) {
    pendingRefresh = setTimeout(() => refresh(true).catch(e => notice(e.message, true)), 1250);
  }
}

function element(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function button(label, glyph, callback) {
  const node = element('button');
  node.type = 'button';
  node.innerHTML = icon(glyph);
  node.append(element('span', label));
  node.addEventListener('click', callback);
  return node;
}

function options(select, items, value) {
  select.replaceChildren(...items.map(([key, label]) => {
    const p = element('option', label);
    p.value = key;
    return p;
  }));
  select.value = value;
}

/* ==========================================================================
   Safe Lightweight Markdown Renderer for Assistant Replies
   ========================================================================== */

function escapeHTML(str) {
  return String(str).replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[ch]));
}

function renderInline(text) {
  let out = escapeHTML(text);
  // Inline code
  out = out.replace(/`([^`\n]+)`/g, '<code>$1</code>');
  // Links (http/https only)
  out = out.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  // Bold
  out = out.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  // Italic
  out = out.replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>');
  return out;
}

function renderMarkdown(raw) {
  const text = String(raw || '').replace(/\r\n/g, '\n');
  const codeBlocks = [];
  const placeholdered = text.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const idx = codeBlocks.length;
    codeBlocks.push({ lang, code: code.replace(/\n$/, '') });
    return `\n@@CODEBLOCK_${idx}@@\n`;
  });

  const lines = placeholdered.split('\n');
  const html = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    const codeMatch = trimmed.match(/^@@CODEBLOCK_(\d+)@@$/);
    if (codeMatch) {
      const block = codeBlocks[Number(codeMatch[1])];
      html.push(`<pre><button type="button" class="code-copy" data-copy-code>复制</button><code>${escapeHTML(block.code)}</code></pre>`);
      i++;
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      html.push('<hr>');
      i++;
      continue;
    }

    // Headings
    const heading = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (heading) {
      const level = heading[1].length;
      html.push(`<h${level}>${renderInline(heading[2])}</h${level}>`);
      i++;
      continue;
    }

    // Blockquote
    if (trimmed.startsWith('>')) {
      const quoteLines = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ''));
        i++;
      }
      html.push(`<blockquote>${quoteLines.map(renderInline).join('<br>')}</blockquote>`);
      continue;
    }

    // Table
    if (trimmed.includes('|') && i + 1 < lines.length && /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])) {
      const parseRow = row => row.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(cell => cell.trim());
      const headers = parseRow(lines[i]);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim().includes('|')) {
        rows.push(parseRow(lines[i]));
        i++;
      }
      html.push(
        `<table><thead><tr>${headers.map(h => `<th>${renderInline(h)}</th>`).join('')}</tr></thead>` +
        `<tbody>${rows.map(r => `<tr>${r.map(c => `<td>${renderInline(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>`
      );
      continue;
    }

    // Unordered list
    if (/^[-*+]\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^[-*+]\s+/.test(lines[i].trim())) {
        items.push(`<li>${renderInline(lines[i].trim().replace(/^[-*+]\s+/, ''))}</li>`);
        i++;
      }
      html.push(`<ul>${items.join('')}</ul>`);
      continue;
    }

    // Ordered list
    if (/^\d+\.\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(`<li>${renderInline(lines[i].trim().replace(/^\d+\.\s+/, ''))}</li>`);
        i++;
      }
      html.push(`<ol>${items.join('')}</ol>`);
      continue;
    }

    // Paragraph
    const para = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{1,4}\s+|[-*+]\s+|\d+\.\s+|>|@@CODEBLOCK_|(-{3,}|\*{3,}|_{3,})$)/.test(lines[i].trim())
    ) {
      para.push(renderInline(lines[i]));
      i++;
    }
    html.push(`<p>${para.join('<br>')}</p>`);
  }

  return html.join('');
}

async function copyText(text, btn) {
  try {
    await navigator.clipboard.writeText(text);
    if (btn) {
      const prev = btn.innerHTML;
      btn.innerHTML = `${icon('check')}<span>已复制</span>`;
      setTimeout(() => { btn.innerHTML = prev; }, 1600);
    }
  } catch {
    notice('复制失败，请手动选择文本。', true);
  }
}

/* ==========================================================================
   Main Render
   ========================================================================== */

function show(scroll) {
  const thread = target();
  if (!thread) return;

  if ($('study-label')) $('study-label').textContent = thread.study_area ? `研究区 · ${thread.study_area.name}` : '设置研究区';
  $('thread-title').textContent = thread.title;
  const official = state.settings.model_mode === 'official';
  const isReady = official ? Boolean(state.community_origin && state.settings.official_origin === state.community_origin) : Boolean(state.settings.model);
  $('model-label').textContent = official ? (isReady ? '官方模型' : '请确认服务地址') : state.settings.model || '配置模型';
  $('model-label').title = official ? '官方模型 · ' + (state.community_origin || '未连接共享社区') : state.settings.model || '配置模型';
  $('model-dot').classList.toggle('ready', isReady);
  $('model-indicator').classList.toggle('ready', isReady);
  $('skills-count').textContent = `技能 · ${(thread.skills || []).length}`;

  // Thread list with nested GIS dataset tree
  if (thread.layers?.length && !expandedThreads.has(`closed:${thread.id}`)) {
    expandedThreads.add(thread.id);
  }
  const activeLayerForThread = (t) => {
    if (t.id !== thread.id) return null;
    return (t.layers.find(l => l.id === activeLayer) || t.layers.at(-1))?.id || null;
  };
  const currentActiveLayerId = activeLayerForThread(thread);

  const list = state.threads.map(item => {
    const isCurrent = item.id === thread.id;
    const layers = item.layers || [];
    const hasLayers = layers.length > 0;
    const isExpanded = hasLayers && expandedThreads.has(item.id);

    const node = element('div', undefined, `thread-node${isExpanded ? ' expanded' : ''}`);
    const row = element('div', undefined, `thread-row${isCurrent ? ' active' : ''}`);

    const caret = element('button', undefined, `thread-caret${hasLayers ? '' : ' empty'}`);
    caret.type = 'button';
    caret.innerHTML = icon('chevronRight');
    caret.setAttribute('aria-label', isExpanded ? '收起数据集列表' : '展开数据集列表');
    caret.setAttribute('aria-expanded', String(isExpanded));
    if (hasLayers) {
      caret.onclick = event => {
        event.stopPropagation();
        if (expandedThreads.has(item.id)) {
          expandedThreads.delete(item.id);
          expandedThreads.add(`closed:${item.id}`);
        } else {
          expandedThreads.add(item.id);
          expandedThreads.delete(`closed:${item.id}`);
        }
        show(false);
      };
    }

    const threadBtn = element('button', undefined, 'thread-btn');
    threadBtn.type = 'button';
    threadBtn.innerHTML = icon('chat');
    threadBtn.append(element('span', item.title, 'thread-name'));
    if (hasLayers) {
      threadBtn.append(element('span', String(layers.length), 'thread-count'));
    }
    threadBtn.setAttribute('aria-current', String(isCurrent));
    threadBtn.title = item.title;
    threadBtn.onclick = () => {
      drafts.set(selected, $('prompt').value);
      selected = item.id;
      $('prompt').value = drafts.get(selected) || '';
      autoResizePrompt();
      activeLayer = null;
      localStorage.setItem('research-thread', selected);
      setView('workspace');
      show(true);
    };

    row.append(caret, threadBtn);
    node.append(row);

    if (isExpanded) {
      const dsWrap = element('div', undefined, 'thread-datasets');
      for (const layer of layers) {
        const isSelectedLayer = isCurrent && layer.id === currentActiveLayerId;
        const dsBtn = element('button', undefined, `dataset-item${isSelectedLayer ? ' active' : ''}`);
        dsBtn.type = 'button';
        dsBtn.innerHTML = icon(layer.kind === 'raster' ? 'mountain' : 'layers');
        dsBtn.append(
          element('span', layer.name, 'dataset-name'),
          element('span', layer.kind === 'raster' ? '栅格' : '矢量', 'dataset-kind')
        );
        dsBtn.title = `${layer.name} · ${layer.source || ''}`;
        dsBtn.onclick = () => {
          if (selected !== item.id) {
            drafts.set(selected, $('prompt').value);
            selected = item.id;
            $('prompt').value = drafts.get(selected) || '';
            autoResizePrompt();
            localStorage.setItem('research-thread', selected);
          }
          activeLayer = layer.id;
          setView('workspace');
          show(false);
        };
        dsWrap.append(dsBtn);
      }
      node.append(dsWrap);
    }

    return node;
  });
  $('thread-list').replaceChildren(...list);

  // Conversation history
  const history = $('history');
  const oldTop = history.scrollTop;
  const inner = element('div', undefined, 'history-inner');

  if (thread.demo) {
    inner.append(element('h2', '地形制图示例', 'demo-heading'));
  }

  if (!thread.messages.length) {
    const empty = element('div', undefined, 'start');
    empty.append(
      element('h2', '开始一项地理研究'),
      element('p', '设置研究区，从左侧获取行政区、OSM 与高程 DEM，或直接在下方输入空间分析与制图任务。')
    );
    const grid = element('div', undefined, 'starter-grid');
    for (const s of STARTERS) {
      const card = element('button', undefined, 'starter-card');
      card.type = 'button';
      card.append(element('strong', s.title), element('span', s.desc));
      card.onclick = () => {
        $('prompt').value = s.prompt;
        autoResizePrompt();
        $('prompt').focus();
      };
      grid.append(card);
    }
    empty.append(grid);
    inner.append(empty);
  }

  const running = state.running.includes(thread.id);
  const lastIdx = thread.messages.length - 1;

  for (let idx = 0; idx < thread.messages.length; idx++) {
    const item = thread.messages[idx];
    const row = element('div', undefined, `chat-row ${item.role}${item.error ? ' error' : ''}`);
    if (item.role === 'assistant') {
      const head = element('div', undefined, 'msg-head');
      const author = element('div', undefined, 'msg-author');
      const badge = element('span', undefined, 'author-badge');
      badge.innerHTML = '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path fill="#ffffff" d="M6.6 3H19.6V6.2H8L6.4 7.8V16.2L8 17.8H19.6L16.8 21H5.8L3.2 18.4V6.4Z"/><path fill="#3b82f6" d="M9 8.5H17.8V11.2H12V12.8H17.8V15.5H9Z"/></svg>';
      author.append(badge, document.createTextNode('Earth Code'));

      const actions = element('div', undefined, 'msg-actions');
      if (idx === lastIdx && !running) {
        const retryBtn = element('button', undefined, 'copy-msg always-visible');
        retryBtn.type = 'button';
        retryBtn.innerHTML = `${icon('refresh')}<span>重新生成</span>`;
        retryBtn.onclick = () => retryThread(thread.id, retryBtn);
        actions.append(retryBtn);
      }

      const copyBtn = element('button', undefined, 'copy-msg');
      copyBtn.type = 'button';
      copyBtn.innerHTML = `${icon('copy')}<span>复制</span>`;
      copyBtn.onclick = () => copyText(item.text, copyBtn);
      actions.append(copyBtn);

      head.append(author, actions);
      row.append(head);

      const body = element('div', undefined, 'msg-body md');
      if (item.error) {
        body.textContent = item.text;
      } else {
        body.innerHTML = renderMarkdown(item.text);
        body.querySelectorAll('[data-copy-code]').forEach(btn => {
          btn.onclick = () => {
            const code = btn.nextElementSibling?.textContent || '';
            copyText(code, btn);
          };
        });
      }
      row.append(body);
      if (Array.isArray(item.tools) && item.tools.length) {
        const details = element('details', undefined, 'tool-trace-done');
        details.append(element('summary', '已调用 ' + item.tools.length + ' 次工具 ▾'));
        const traceList = element('div', undefined, 'tool-trace-live');
        for (const step of item.tools) {
          traceList.append(element('div', `· ${step}`, 'trace-item'));
        }
        details.append(traceList);
        row.append(details);
      }
      if (item.usage) {
        const fmt = n => new Intl.NumberFormat('zh-CN').format(n);
        const total = item.usage.tokens > 0 ? '模型报告 ' + fmt(item.usage.tokens) + ' tokens' : '模型未报告 token 总量';
        const usageDetails = item.usage.details;
        if (usageDetails) {
          const d = element('details', undefined, 'tool-trace-done');
          d.append(element('summary', total + ' ▾'));
          const cols = [['input','输入'], ['output','输出'], ['cache_read','缓存读取'], ['cache_write','缓存写入'], ['reasoning','推理']];
          d.append(element('p', cols.filter(([key]) => Number.isFinite(usageDetails[key]))
            .map(([key,label]) => label + ' ' + fmt(usageDetails[key])).join(' · '), 'trace-item'));
          row.append(d);
        } else {
          row.append(element('p', total, 'tool-trace-done'));
        }
      }
    } else {
      const body = element('div', item.text, 'msg-body');
      row.append(body);
      if (!running) {
        const uActions = element('div', undefined, 'user-actions');
        const resendBtn = element('button', undefined, 'copy-msg');
        resendBtn.type = 'button';
        resendBtn.innerHTML = `${icon('refresh')}<span>重新发送</span>`;
        resendBtn.onclick = () => {
          if (idx === lastIdx) {
            retryThread(thread.id, resendBtn);
          } else {
            $('prompt').value = item.text;
            autoResizePrompt();
            $('prompt').focus();
          }
        };
        uActions.append(resendBtn);
        row.append(uActions);
      }
    }
    inner.append(row);
  }

  if (running) {
    const block = element('div', undefined, 'running-block');
    const runRow = element('div', undefined, 'running-row');
    const indicator = element('div', undefined, 'running-indicator');
    indicator.innerHTML = '<span class="running-dots"><i></i><i></i><i></i></span><span>智能体正在执行分析与工具调用…</span>';
    const stopInline = element('button', undefined, 'stop-btn running-stop');
    stopInline.type = 'button';
    stopInline.innerHTML = `${icon('stop')}<span>暂停 / 停止</span>`;
    stopInline.onclick = () => stopThread(thread.id, stopInline);
    runRow.append(indicator, stopInline);
    block.append(runRow);
    const liveTools = state.running_tools?.[thread.id] || [];
    if (liveTools.length) {
      const trace = element('div', undefined, 'tool-trace-live');
      for (const step of liveTools) {
        trace.append(element('div', `· ${step}`, 'trace-item'));
      }
      block.append(trace);
    }
    inner.append(block);
  }

  history.replaceChildren(inner);
  history.scrollTop = scroll ? history.scrollHeight : oldTop;

  const sendBtn = $('send');
  sendBtn.disabled = false;
  if (running) {
    sendBtn.type = 'button';
    sendBtn.className = 'stop-btn';
    sendBtn.innerHTML = `${icon('stop')}<span>停止回答</span>`;
    sendBtn.onclick = () => stopThread(thread.id, sendBtn);
  } else {
    sendBtn.type = 'submit';
    sendBtn.className = 'primary';
    sendBtn.innerHTML = `${icon('send')}<span>发送</span>`;
    sendBtn.onclick = null;
  }

  options($('style'), Object.entries(state.styles).map(([key, style]) => [key, style.label]), thread.style);
  showLayers(thread);
}

function showLayers(thread) {
  let layer = thread.layers.find(item => item.id === activeLayer);
  if (!layer) layer = thread.layers.at(-1);
  activeLayer = layer?.id || null;

  $('layer-count').textContent = String(thread.layers.length);
  $('export-count').textContent = String((thread.files || []).length);

  const nodes = thread.layers.map(item => {
    const row = element('div', undefined, 'layer-item');
    const select = button(item.name, item.kind === 'raster' ? 'mountain' : 'layers', () => {
      activeLayer = item.id;
      show(false);
    });
    select.lastElementChild.className = 'layer-name';
    select.append(element('span', item.kind === 'raster' ? '栅格' : '矢量', 'layer-kind'));
    select.title = item.name;
    select.setAttribute('aria-pressed', String(item.id === activeLayer));

    const link = element('a', undefined, 'layer-dl');
    link.innerHTML = icon('download');
    link.title = `下载 ${item.name}`;
    link.setAttribute('aria-label', `下载 ${item.name}`);
    link.href = fileURL(thread.id, item.file);
    link.download = item.name + (
      item.kind === 'raster' && !/\.tiff?$/i.test(item.name) ? '.tif'
        : item.kind === 'vector' && !/\.geojson$/i.test(item.name) ? '.geojson'
        : ''
    );
    row.append(select, link);
    return row;
  });

  $('layer-list').replaceChildren(
    ...(nodes.length ? nodes : [element('p', '当前对话还没有图层。', 'empty-list-hint')])
  );

  const hasLayer = Boolean(layer);
  $('preview').hidden = !hasLayer;
  $('empty-map').hidden = hasLayer;
  $('map-view').classList.toggle('has-map', hasLayer);
  $('zoom-map').hidden = !hasLayer;
  $('map-zoom-pill').hidden = !hasLayer;
  $('export').disabled = !hasLayer;
  $('publish-map').hidden = !hasLayer;

  const badge = $('source-badge');
  badge.hidden = !hasLayer;
  badge.textContent = hasLayer ? (layer.kind === 'raster' ? '栅格图层' : '矢量图层') : '';

  $('map-caption').textContent = hasLayer
    ? `${layer.name} · ${layer.source}${layer.count == null ? '' : ` · ${layer.count} 个要素`}`
    : '添加数据后预览地图';

  const boundsNode = $('map-bounds');
  if (hasLayer && Array.isArray(layer.bounds) && layer.bounds.length === 4) {
    const [w, s, e, n] = layer.bounds.map(v => Number(v).toFixed(4));
    boundsNode.innerHTML = `<span>W ${w}</span><span>S ${s}</span><span>E ${e}</span><span>N ${n}</span>`;
    boundsNode.hidden = false;
  } else {
    boundsNode.hidden = true;
  }

  if (hasLayer) {
    const sig = encodeURIComponent(JSON.stringify(thread.map_config || {}));
    const url = `/api/preview/${thread.id}/${layer.id}/${thread.style}?c=${sig}`;
    if ($('preview').getAttribute('src') !== url) $('preview').src = url;
  } else {
    $('preview').removeAttribute('src');
  }

  const exportNodes = (thread.files || []).map(name => {
    const link = element('a', undefined, 'export-row');
    link.innerHTML = icon('file');
    link.append(element('span', name));
    link.href = fileURL(thread.id, name);
    link.download = name;
    link.title = name;
    return link;
  });
  $('exports').replaceChildren(
    ...(exportNodes.length ? exportNodes : [element('p', '导出的地图或分析成果会显示在这里。', 'empty-list-hint')])
  );
}

/* ==========================================================================
   Map Lightbox
   ========================================================================== */

function openLightbox(src, title, meta, downloadName) {
  if (!src) return;
  $('lightbox-img').src = src;
  $('lightbox-title').textContent = title || '地图预览';
  $('lightbox-meta').textContent = meta || '';
  const dl = $('lightbox-download');
  if (downloadName) {
    dl.href = src;
    dl.download = downloadName;
    dl.hidden = false;
  } else {
    dl.hidden = true;
  }
  if (!$('lightbox').open) $('lightbox').showModal();
}
window.openLightbox = openLightbox;

function previewCurrentMapLightbox() {
  const thread = target();
  const layer = thread?.layers.find(item => item.id === activeLayer);
  if (!layer) return;
  const src = $('preview').getAttribute('src');
  const styleLabel = state.styles[thread.style]?.label || thread.style;
  openLightbox(src, layer.name, `${layer.source} · ${styleLabel}`, `${layer.name}.png`);
}

$('zoom-map').onclick = previewCurrentMapLightbox;
$('map-zoom-pill').onclick = e => { e.stopPropagation(); previewCurrentMapLightbox(); };
$('map-view').onclick = () => {
  if ($('map-view').classList.contains('has-map')) previewCurrentMapLightbox();
};
$('lightbox-close').onclick = () => $('lightbox').close();
$('lightbox').addEventListener('click', e => {
  if (e.target === $('lightbox')) $('lightbox').close();
});

/* ==========================================================================
   Dialogs & Settings
   ========================================================================== */

function openDialog(title, html, wide = false) {
  $('dialog').classList.toggle('wide-dialog', wide);
  $('dialog-title').textContent = title;
  $('dialog-content').innerHTML = html;
  if (!$('dialog').open) $('dialog').showModal();
}

function setStatus(text) {
  const hint = $('form-status');
  if (hint) hint.textContent = text;
}

function bindForm(callback) {
  const form = $('dialog-content').querySelector('form');
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const submit = event.submitter;
    if (submit) submit.disabled = true;
    try {
      await callback(new FormData(form));
    } catch (e) {
      setStatus(e.message);
      notice(e.message, true);
    } finally {
      if (submit) submit.disabled = false;
    }
  });
}

function field(label, name, type = 'text', placeholder = '') {
  return `<label class="field"><span>${label}</span><input type="${type}" name="${name}" placeholder="${placeholder}"></label>`;
}

async function saveSettings(values) {
  if (!Object.entries(values).some(([key, value]) => state.settings[key] !== value)) return;
  await api('settings', values);
  await refresh();
}

function openSettings(initialMode) {
  const s = state.settings;
  const savedProvider = s.api_provider || 'opencode';
  const savedUrl = savedProvider === 'custom' ? s.api_base_url || '' : '';

  openDialog('Earth Code 设置', `
  <form id="settings-form">
    <fieldset class="model-modes">
      <legend>模型来源</legend>
      <div>
        <label><input type="radio" name="model_mode" value="personal"><span>自带 API</span></label>
        <label><input type="radio" name="model_mode" value="official"><span>官方模型</span></label>
      </div>
    </fieldset>
    <section id="official-fields" hidden>
      <div class="model-service">
        <strong>Earth Code 官方模型</strong>
        <span id="official-status" role="status"></span>
        <span id="official-quota" hidden></span>
        <button type="button" class="quiet bordered" id="official-login" hidden>登录共享社区</button>
      </div>
      <p class="hint" id="official-privacy" hidden>使用此模式时，服务端和模型供应商会收到本次任务的提示词、对话上下文和相关工具结果。社区统计调用次数与 Token 用量。一次任务可能发起多次调用，受服务端配额限制。</p>
      <p class="hint">自带 API 的配置保留在本机。两种模式均需本机安装 OpenCode。</p>
    </section>
    <fieldset id="personal-fields">
    <label class="field"><span>模型服务商</span><select name="api_provider">
      <option value="opencode">OpenCode（使用已有登录）</option>
      <option value="openrouter">OpenRouter</option><option value="deepseek">DeepSeek</option>
      <option value="openai">OpenAI</option><option value="anthropic">Anthropic</option>
      <option value="google">Google</option><option value="siliconflow">硅基流动</option>
      <option value="dashscope">阿里云百炼</option><option value="custom">自定义（兼容 OpenAI API）</option>
    </select></label>
    <label class="field"><span>模型 ID</span><input name="model" maxlength="180" spellcheck="false" aria-describedby="model-help"></label>
    <p class="hint" id="model-help"></p>
    <label class="field" id="url-field" hidden>
      <span>API Base URL</span>
      <input name="api_base_url" type="url" placeholder="https://example.com/v1" autocomplete="off" spellcheck="false" aria-describedby="url-help">
      <span class="hint" id="url-help">请核对接收密钥和任务内容的服务地址。远程服务需使用 HTTPS，仅 localhost、127.0.0.1 和 [::1] 允许 HTTP。</span>
    </label>
    <label class="field" id="key-field" hidden>
      <span>API Key</span>
      <input name="api_key" type="password" autocomplete="new-password" aria-describedby="key-help">
    </label>
    <label class="hint" id="clear-key-field" hidden><input name="clear_api_key" type="checkbox"> 清除已保存的密钥</label>
    <p class="hint" id="key-help" hidden>在这里填写的密钥将以明文保存在本机数据目录的 <code>secrets.json</code> 中。请勿分享此文件。</p>
    <p class="hint" id="provider-warning" role="status" hidden></p>
    </fieldset>
    <label class="field"><span>新对话默认出图风格</span><select name="style"></select></label>
    <p class="hint" id="form-status" role="alert"></p>
    <div class="form-actions">
      <button type="button" class="quiet" data-action="gis">GIS 连接</button>
      <button type="button" class="quiet" data-action="gee">配置 GEE</button>
      <button type="submit" class="primary">保存设置</button>
    </div>
  </form>
  <p class="hint settings-about">Earth Code v${escapeHTML(state.app.version)} · 开发者：抖音 · 地理小白</p>`);

  const form = $('settings-form');
  const mode = form.elements.model_mode;
  const submit = form.querySelector('[type=submit]');
  const login = $('official-login');
  mode.value = initialMode || s.model_mode || 'personal';
  let selection = 0;
  async function showMode() {
    const seq = ++selection;
    const official = mode.value === 'official';
    const status = $('official-status');
    const quota = $('official-quota');
    quota.hidden = true;
    const origin = state.community_origin;
    $('personal-fields').hidden = $('personal-fields').disabled = official;
    $('official-fields').hidden = !official;
    $('official-privacy').hidden = !origin;
    login.hidden = true;
    submit.disabled = official;
    setStatus('');
    if (!official) return;
    if (!origin) {
      status.textContent = '未连接共享社区。请在启动前设置 RESEARCH_COMMUNITY_URL，或切回自带 API。';
      return;
    }
    status.textContent = '正在连接 ' + origin;
    try {
      const info = await api('community/account');
      if (selection !== seq || !form.isConnected) return;
      if (!info.shared || !info.official_available) {
        status.textContent = origin + ' 尚未启用官方模型，请使用自带 API。';
      } else if (!info.account) {
        status.textContent = origin + ' · 登录后即可使用，无需填写 API Key。';
        login.hidden = false;
      } else {
        status.textContent = origin + ' · 已登录为 ' + info.account.name;
        const q = info.official_quota;
        if (q) {
          quota.textContent = `今日已用 ${q.used} / ${q.limit} 次，当前可用 ${q.available} 次。北京时间零点重置，转发失败也计次。`;
          quota.hidden = false;
        }
        submit.disabled = false;
      }
    } catch (e) {
      if (selection === seq) status.textContent = '暂时无法连接 ' + origin + '。' + e.message;
    }
  }
  login.onclick = () => openAccount(() => openSettings('official'));
  form.querySelectorAll('[name=model_mode]').forEach(radio => { radio.onchange = showMode; });
  const { api_provider: provider, api_base_url: url, api_key: key, clear_api_key: clear, model } = form.elements;
  provider.value = savedProvider;
  options(form.elements.style, Object.entries(state.styles).map(([k, v]) => [k, v.label]), s.style);

  function changedService() {
    const normalize = value => value.trim().replace(/\/+$/, '');
    return provider.value !== savedProvider || normalize(url.value) !== normalize(savedUrl);
  }

  function resetKey() {
    key.value = '';
    clear.checked = false;
    key.disabled = provider.value === 'opencode';
    const changed = s.api_key_set && changedService();
    key.placeholder = changed ? '请输入新服务的密钥' : s.api_key_set ? '已保存，留空保留' : '未设置';
    const warning = $('provider-warning');
    warning.hidden = !changed;
    warning.textContent = !changed ? '' : key.disabled
      ? '使用 OpenCode 已有登录前，请勾选清除原服务的密钥。'
      : '服务商或地址已更改。请核对目标服务，重新输入密钥或勾选清除原密钥。';
    setStatus('');
  }

  function selectProvider() {
    const login = provider.value === 'opencode';
    const custom = provider.value === 'custom';
    const original = provider.value === savedProvider;
    model.value = original ? s.model || '' : '';
    model.placeholder = login ? 'provider/model' : '模型名称';
    $('model-help').textContent = login
      ? '填写已在 OpenCode 登录的服务和模型，格式为 provider/model。'
      : '填写服务商提供的模型名称。请仅向可信服务发送任务内容。';
    $('url-field').hidden = url.disabled = !custom;
    url.required = custom;
    url.value = original ? savedUrl : '';
    $('key-field').hidden = login;
    $('clear-key-field').hidden = !s.api_key_set;
    $('key-help').hidden = login && !s.api_key_set;
    resetKey();
  }

  provider.onchange = selectProvider;
  url.oninput = resetKey;
  clear.onchange = () => {
    if (clear.checked) key.value = '';
    key.disabled = clear.checked || provider.value === 'opencode';
    setStatus('');
  };
  key.oninput = () => setStatus('');
  selectProvider();
  showMode();

  bindForm(async data => {
    if (mode.value === 'official') {
      if (data.get('model_mode') !== 'official' || !state.community_origin) throw Error('请先连接共享社区。');
      await api('settings', { model_mode: 'official', official_origin: state.community_origin, style: data.get('style') });
      key.value = '';
      if (form.isConnected) $('dialog').close();
      await refresh();
      notice('已切换到官方模型。');
      return;
    }
    const newKey = (data.get('api_key') || '').trim();
    if (s.api_key_set && changedService() && !newKey && !clear.checked) {
      throw Error($('provider-warning').textContent);
    }
    await api('settings', {
      model_mode: 'personal',
      api_provider: provider.value, model: model.value.trim(),
      api_base_url: url.value.trim(), api_key: newKey, clear_api_key: clear.checked,
      style: data.get('style') || s.style,
      gee_project: state.settings.gee_project || ''
    });
    key.value = '';
    if (form.isConnected) $('dialog').close();
    await refresh();
    notice('设置已保存。');
  });
}

async function openGisSettings(results = {}) {
  openDialog('QGIS / ArcGIS 连接', '<p class="hint" id="gis-loading" role="status">正在读取连接配置…</p>', true);
  const loading = $('gis-loading');
  let settings;
  try {
    settings = await api('gis');
  } catch (e) {
    loading.textContent = e.message;
    return;
  }
  if (!loading.isConnected || !$('dialog').open) return;

  const panels = [
    ['qgis-desktop', 'QGIS 桌面', '在 QGIS 中打开 MCP 插件，启动服务并填写同一端口。连接后可以操作当前工程。',
      field('插件端口', 'port', 'number', '9876')],
    ['arcgis-pro', 'ArcGIS Pro · ArcPy', '使用本机 ArcPy 来读取已保存的 .aprx、执行缓冲和导出布局。',
      field('ArcPy Python 路径', 'python', 'text', 'ArcGIS Pro 环境中的 python.exe') + field('工程目录', 'root', 'text', '允许读取工程的本地目录')],
    ['arcgis-bridge', 'ArcGIS Pro · 当前窗口', '如果你已有能操作当前窗口的 ArcGIS Pro 插件，填入它提供的本机 Streamable HTTP MCP 地址。',
      field('本机 MCP 地址', 'url', 'url', 'http://127.0.0.1:8766/mcp')]
  ];

  openDialog('QGIS / ArcGIS 连接', `<div class="gis-auto">
      <button type="button" class="primary" id="gis-auto">自动配置 GIS</button>
      <p class="hint" id="gis-auto-status" role="status">检测本机环境，测试并启用通过验证的连接。</p>
    </div>` +
    panels.map(([key, title, description, fields]) => `<section class="gis-connector">
      <form data-connector="${key}">
        <div class="gis-connector-head">
          <h3>${title}</h3>
          <label><input type="checkbox" name="enabled"> 在对话中启用<span class="sr-only"> ${title}</span></label>
        </div>
        <p class="hint">${description}</p>
        ${fields}
        <p class="hint gis-status" role="status"></p>
        <div class="form-actions">
          <button type="button" class="quiet bordered" data-test>测试连接</button>
          <button type="submit" class="primary">保存连接</button>
        </div>
      </form>
    </section>`).join(''), true);

  const auto = $('gis-auto');
  const autoStatus = $('gis-auto-status');
  if (Object.keys(results).length) autoStatus.textContent = '检测完成，各项结果显示在下方。';
  auto.onclick = async () => {
    const editable = [...$('dialog-content').querySelectorAll('input,button')].filter(control => !control.disabled);
    editable.forEach(control => { control.disabled = true; });
    autoStatus.textContent = '正在检测本机并测试连接…';
    try {
      const response = await api('gis/auto', {});
      if (auto.isConnected && $('dialog').open) await openGisSettings(response.results);
    } catch (e) {
      autoStatus.textContent = e.message;
    } finally {
      editable.forEach(control => { control.disabled = false; });
    }
  };

  for (const form of $('dialog-content').querySelectorAll('[data-connector]')) {
    const key = form.dataset.connector;
    const status = form.querySelector('.gis-status');
    const test = form.querySelector('[data-test]');
    const save = form.querySelector('[type="submit"]');
    const toggle = form.elements.enabled;
    toggle.checked = settings[key].enabled;
    for (const [name, value] of Object.entries(settings[key])) {
      if (name !== 'enabled') form.elements[name].value = value;
    }
    status.textContent = results[key]?.message || (toggle.checked ? '已启用，可以测试连接。' : '已停用，可以先测试。');

    async function configure(action) {
      if (!form.reportValidity()) return;
      const values = { ...Object.fromEntries(new FormData(form)), enabled: toggle.checked };
      test.disabled = save.disabled = true;
      status.textContent = action === 'test' ? '正在握手并检查工具…' : '正在保存…';
      try {
        const result = await api(`gis/${key}/${action}`, values);
        status.textContent = action === 'test'
          ? `连接通过 · 发现 ${result.tools} 个工具。`
          : (result.enabled ? '已保存并启用，下一条对话消息可使用此连接。' : '已保存，此连接已停用。');
      } catch (e) {
        status.textContent = e.message;
      } finally {
        test.disabled = save.disabled = false;
      }
    }
    test.onclick = () => configure('test');
    form.onsubmit = event => { event.preventDefault(); configure('save'); };
  }
}

function openGeeSettings() {
  openDialog('配置 Google Earth Engine', `<form>
    ${field('Google Cloud 项目 ID', 'gee_project', 'text', 'my-research-project')}
    <p class="hint">填写已注册 Earth Engine 并启用 Earth Engine API 的项目 ID。登录并验证后，可下载高程 DEM，也可在对话中要求 AI 编写并执行 GEE 下载代码。下载完成的空间数据会自动加入地图图层。</p>
    <p id="form-status" class="hint" role="status"></p>
    <div class="form-actions start-actions">
      <button type="button" class="quiet bordered" id="gee-auth">登录 Google Earth Engine</button>
      <button type="button" class="quiet bordered" id="gee-check">验证 GEE</button>
    </div>
    <div class="form-actions"><button type="submit" class="primary">保存项目 ID</button></div>
  </form>`);
  const form = $('dialog-content').querySelector('form');
  const project = form.elements.gee_project;
  const status = $('form-status');
  project.value = state.settings.gee_project;
  status.textContent = state.gee_installed ? `GEE · ${state.gee.message}` : 'GEE 需要安装 earthengine-api。';
  bindForm(async () => {
    await saveSettings({ gee_project: project.value.trim() });
    notice('GEE 项目 ID 已保存。');
    $('dialog').close();
  });
  const auth = $('gee-auth');
  const check = $('gee-check');
  auth.disabled = check.disabled = !state.gee_installed;
  for (const [btn, action, pending] of [[auth, 'auth', '正在打开 Google 授权…'], [check, 'check', '正在验证项目…']]) {
    btn.onclick = async () => {
      if (!project.value.trim()) {
        status.textContent = '请先填写 Google Cloud 项目 ID。';
        project.focus();
        return;
      }
      auth.disabled = check.disabled = true;
      try {
        await saveSettings({ gee_project: project.value.trim() });
        status.textContent = pending;
        status.textContent = (await api('gee/' + action, {})).message;
      } catch (e) {
        status.textContent = e.message;
      } finally {
        auth.disabled = check.disabled = false;
        await refresh().catch(e => notice(e.message, true));
      }
    };
  }
}

function openSkills(enabled, initialTab = 'installed') {
  const thread = target();
  const selectedSet = new Set(Array.isArray(enabled) ? enabled : thread.skills);

  openDialog('技能库', `
    <div class="gh-tabs" role="tablist">
      <button type="button" class="gh-tab ${initialTab === 'installed' ? 'active' : ''}" role="tab" aria-selected="${initialTab === 'installed'}" data-skill-tab="installed">
        ${icon('skill')}
        <span>已安装技能</span>
        <span class="gh-counter" id="skills-total-count">${state.skills.length}</span>
      </button>
      <button type="button" class="gh-tab ${initialTab === 'discover' ? 'active' : ''}" role="tab" aria-selected="${initialTab === 'discover'}" data-skill-tab="discover">
        ${icon('search')}
        <span>GitHub AI 找技能</span>
      </button>
    </div>

    <div id="skills-tab-installed" ${initialTab === 'installed' ? '' : 'hidden'}>
      <form id="skills-apply-form">
        <div class="gh-toolbar">
          <div class="gh-search-wrap">
            ${icon('search')}
            <input type="search" class="gh-search-input" id="skill-filter" placeholder="筛选技能名称或用途…">
          </div>
          <button type="button" class="quiet bordered" id="import-skill">${icon('upload')}<span>导入本地技能</span></button>
        </div>

        <div class="gh-box">
          <div class="gh-box-header">
            <span class="gh-box-summary">
              <span class="status-dot ready" aria-hidden="true"></span>
              <span>已为当前对话启用 <strong id="skills-enabled-count">${selectedSet.size}</strong> / ${state.skills.length} 项技能</span>
            </span>
            <div class="gh-box-links">
              <button type="button" class="gh-link-btn" id="skills-select-all">全选</button>
              <span aria-hidden="true">·</span>
              <button type="button" class="gh-link-btn" id="skills-clear-all">清空</button>
            </div>
          </div>
          <div class="skill-list" id="skill-list"></div>
        </div>

        <div class="gh-footer">
          <p class="hint" id="form-status" role="status">支持导入 SKILL.md 或单技能 ZIP 包。</p>
          <div class="form-actions">
            <button type="button" class="quiet" id="skills-cancel">取消</button>
            <button type="submit" class="primary">应用到当前对话</button>
          </div>
        </div>
      </form>
    </div>

    <div id="skills-tab-discover" ${initialTab === 'discover' ? '' : 'hidden'}>
      <form id="skills-search-form">
        <div class="gh-toolbar">
          <div class="gh-search-wrap">
            ${icon('search')}
            <input type="text" name="query" class="gh-search-input" maxlength="240" required placeholder="描述你想让智能体做什么，例如：用 GeoPandas 做空间连接">
          </div>
          <button type="submit" class="primary">搜索 GitHub</button>
        </div>
        <p class="hint" id="discover-status" role="status">通过 GitHub CLI 检索公开仓库中的 SKILL.md，并由已配置模型按相关度排序。</p>
        <div class="skill-results" id="skill-results"></div>
      </form>
    </div>
  `, true);

  const listNode = $('skill-list');
  const enabledCountNode = $('skills-enabled-count');
  const filterInput = $('skill-filter');

  const syncCount = () => {
    enabledCountNode.textContent = String(selectedSet.size);
  };

  const renderSkillRows = (query = '') => {
    const q = query.trim().toLowerCase();
    const filtered = state.skills.filter(s =>
      !q || s.name.toLowerCase().includes(q) || (s.description || '').toLowerCase().includes(q)
    );
    listNode.replaceChildren();
    if (!filtered.length) {
      listNode.append(element('p', '没有匹配的技能。', 'empty-list-hint'));
      return;
    }
    for (const skill of filtered) {
      const checked = selectedSet.has(skill.name);
      const row = element('label', undefined, `gh-skill-row${checked ? ' is-enabled' : ''}`);

      const iconWrap = element('span', undefined, 'gh-skill-icon');
      iconWrap.innerHTML = icon('skill');

      const main = element('div', undefined, 'gh-skill-main');
      const head = element('div', undefined, 'gh-skill-head');
      head.append(
        element('span', skill.name, 'gh-skill-name'),
        element('span', skill.built_in ? '内置' : '已导入', `gh-label${skill.built_in ? '' : ' imported'}`)
      );
      main.append(head);
      if (skill.description) {
        main.append(element('p', skill.description, 'gh-skill-desc'));
      }
      const meta = element('div', undefined, 'gh-skill-meta');
      meta.innerHTML = `<code>SKILL.md</code><span>·</span><span>${skill.built_in ? '工作台内置技能库' : '本地导入技能'}</span>`;
      main.append(meta);

      const switchWrap = element('span', undefined, 'gh-switch');
      const checkbox = element('input');
      checkbox.type = 'checkbox';
      checkbox.name = 'skills';
      checkbox.value = skill.name;
      checkbox.checked = checked;
      checkbox.addEventListener('change', () => {
        if (checkbox.checked) selectedSet.add(skill.name);
        else selectedSet.delete(skill.name);
        row.classList.toggle('is-enabled', checkbox.checked);
        syncCount();
      });
      switchWrap.append(checkbox, element('span', undefined, 'gh-switch-track'));

      row.append(iconWrap, main, switchWrap);
      listNode.append(row);
    }
  };

  renderSkillRows();
  filterInput.addEventListener('input', () => renderSkillRows(filterInput.value));

  $('skills-select-all').onclick = () => {
    state.skills.forEach(s => selectedSet.add(s.name));
    renderSkillRows(filterInput.value);
    syncCount();
  };
  $('skills-clear-all').onclick = () => {
    selectedSet.clear();
    renderSkillRows(filterInput.value);
    syncCount();
  };
  $('import-skill').onclick = () => $('skill-file').click();
  $('skills-cancel').onclick = () => $('dialog').close();

  // Switch between Installed & GitHub Discover tabs
  $('dialog-content').querySelectorAll('[data-skill-tab]').forEach(tab => {
    tab.onclick = () => {
      const targetTab = tab.dataset.skillTab;
      $('dialog-content').querySelectorAll('[data-skill-tab]').forEach(t => {
        const isActive = t.dataset.skillTab === targetTab;
        t.classList.toggle('active', isActive);
        t.setAttribute('aria-selected', String(isActive));
      });
      $('skills-tab-installed').hidden = targetTab !== 'installed';
      $('skills-tab-discover').hidden = targetTab !== 'discover';
      if (targetTab === 'discover') {
        $('skills-search-form').elements.query.focus();
      }
    };
  });

  // Apply installed skills
  $('skills-apply-form').addEventListener('submit', async event => {
    event.preventDefault();
    const submit = event.submitter;
    if (submit) submit.disabled = true;
    try {
      await api(`threads/${thread.id}/skills`, { skills: [...selectedSet] });
      await refresh();
      $('dialog').close();
      notice('对话技能已更新。');
    } catch (e) {
      setStatus(e.message);
      notice(e.message, true);
    } finally {
      if (submit) submit.disabled = false;
    }
  });

  // GitHub AI Skill Search
  const searchForm = $('skills-search-form');
  const results = $('skill-results');
  const discoverStatus = $('discover-status');
  searchForm.addEventListener('submit', async event => {
    event.preventDefault();
    const submit = event.submitter;
    if (submit) submit.disabled = true;
    results.replaceChildren();
    discoverStatus.textContent = '正在搜索公开仓库并核对 SKILL.md…';
    try {
      const response = await api('skills/search', { query: searchForm.elements.query.value });
      discoverStatus.textContent = response.results.length
        ? (response.ai_ranked ? '按 AI 相关度排序，可点击名称查看 GitHub 源文件。' : '按 GitHub 搜索顺序显示。')
        : '没有找到可导入的技能，可以试试库名或更具体的关键词。';
      for (const item of response.results) {
        const card = element('article', undefined, 'skill-result');
        const link = element('a', item.name);
        link.href = item.url;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        const already = state.skills.some(skill => skill.name === item.name);
        const add = element('button', already ? '已在库中' : '导入', 'quiet bordered small');
        add.type = 'button';
        add.disabled = already;
        const head = element('div', undefined, 'skill-result-head');
        head.append(link, add);
        const repo = element('p', item.repository, 'repo-line');
        card.append(head, repo);
        if (item.reason || item.description) card.append(element('p', item.reason || item.description));
        add.onclick = async () => {
          add.disabled = true;
          try {
            discoverStatus.textContent = '正在导入所选版本…';
            const imported = await api('skills/github', { url: item.url });
            await refresh();
            selectedSet.add(imported.name);
            $('skills-total-count').textContent = String(state.skills.length);
            renderSkillRows(filterInput.value);
            syncCount();
            if (results.isConnected) {
              add.textContent = '已导入';
              discoverStatus.textContent = `${imported.name} 已加入技能库并自动勾选，切换到「已安装技能」点击应用即可生效。`;
            }
          } catch (e) {
            discoverStatus.textContent = e.message;
            add.disabled = false;
          }
        };
        results.append(card);
      }
    } catch (e) {
      discoverStatus.textContent = e.message;
      notice(e.message, true);
    } finally {
      if (submit) submit.disabled = false;
    }
  });
}

/* ==========================================================================
   Events & Interactions
   ========================================================================== */

function autoResizePrompt() {
  const ta = $('prompt');
  ta.style.height = 'auto';
  ta.style.height = Math.min(ta.scrollHeight, 200) + 'px';
}

$('prompt').addEventListener('input', autoResizePrompt);
$('prompt').addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!$('send').disabled && $('prompt').value.trim()) {
      $('composer').requestSubmit();
    }
  }
});

// Panel tabs (Layers / Exports)
document.querySelectorAll('.panel-tab').forEach(tab => {
  tab.addEventListener('click', () => {
    const key = tab.dataset.tab;
    document.querySelectorAll('.panel-tab').forEach(t => {
      const active = t.dataset.tab === key;
      t.classList.toggle('active', active);
      t.setAttribute('aria-selected', String(active));
    });
    $('tab-layers').hidden = key !== 'layers';
    $('tab-exports').hidden = key !== 'exports';
  });
});

// Sidebar collapse toggle (desktop) + Ctrl/Cmd+B shortcut
function setSidebarCollapsed(collapsed) {
  document.body.classList.toggle('sidebar-collapsed', collapsed);
  localStorage.setItem('workbench-sidebar-collapsed', collapsed ? '1' : '0');
}
if (localStorage.getItem('workbench-sidebar-collapsed') === '1') {
  document.body.classList.add('sidebar-collapsed');
}
const toggleSidebar = () => setSidebarCollapsed(!document.body.classList.contains('sidebar-collapsed'));
$('toggle-sidebar').onclick = toggleSidebar;
$('community-toggle-sidebar').onclick = toggleSidebar;
document.addEventListener('keydown', event => {
  if (document.querySelector('dialog[open]')) return;
  if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === 'b') {
    event.preventDefault();
    toggleSidebar();
  }
});

// Map pane collapse toggle
$('toggle-map-pane').onclick = () => {
  $('panes').classList.toggle('map-collapsed');
};

// Navigation view switcher
$('nav-workspace').onclick = () => setView('workspace');

// Global data-action router
document.body.addEventListener('click', event => {
  const action = event.target.closest('[data-action]')?.dataset.action;
  if (!state || !action) return;
  if (action === 'settings') openSettings();
  if (action === 'gis') openGisSettings();
  if (action === 'gee') openGeeSettings();
  if (action === 'admin') openAdminDownload();
  if (action === 'study') openStudyArea();
  if (action === 'downloads') openDownloadTasks();
  if (action === 'osm' || action === 'dem') openDownload(action);
  if (action === 'upload') $('upload-file').click();
  if (action === 'skills') openSkills();
});

$('dialog').addEventListener('close', () => {
  const key = $('settings-form')?.elements.api_key;
  if (key) key.value = '';
});
$('dialog-close').onclick = () => $('dialog').close();
$('dialog').addEventListener('click', e => {
  if (e.target === $('dialog')) $('dialog').close();
});

$('mobile-menu').onclick = () => setSidebarOpen(!$('sidebar').classList.contains('open'));
$('community-mobile-menu').onclick = () => setSidebarOpen(!$('sidebar').classList.contains('open'));
$('sidebar-backdrop').onclick = () => setSidebarOpen(false);

$('new-chat').onclick = async () => {
  try {
    drafts.set(selected, $('prompt').value);
    selected = (await api('threads', {})).id;
    $('prompt').value = '';
    autoResizePrompt();
    activeLayer = null;
    setView('workspace');
    await refresh(true);
    $('prompt').focus();
  } catch (e) {
    notice(e.message, true);
  }
};

$('rename').onclick = () => {
  const thread = target();
  openDialog('重命名对话', `<form>
    ${field('对话名称', 'title')}
    <p class="hint" id="form-status" role="status"></p>
    <div class="form-actions"><button type="submit" class="primary">保存</button></div>
  </form>`);
  $('dialog-content').querySelector('input').value = thread.title;
  bindForm(async data => {
    await api(`threads/${thread.id}/name`, { title: data.get('title') });
    await refresh();
    $('dialog').close();
  });
};

$('upload-file').onchange = async event => {
  const file = event.target.files[0];
  const thread = target();
  event.target.value = '';
  if (!file || !thread) return;
  notice('正在读取本地图层…');
  try {
    const result = await api(`threads/${thread.id}/upload`, {}, file);
    if (selected === thread.id) activeLayer = result.layer.id;
    setView('workspace');
    await refresh();
    notice('图层已加入对话。');
  } catch (e) {
    notice(e.message, true);
  }
};

$('skill-file').onchange = async event => {
  const file = event.target.files[0];
  event.target.value = '';
  if (!file) return;
  const current = [...document.querySelectorAll('#skill-list input:checked')].map(box => box.value);
  try {
    const result = await api('skills/import', {}, file);
    await refresh();
    openSkills([...new Set([...current, result.name])]);
    setStatus('技能已导入并自动勾选，点击「应用到当前对话」即可生效。');
  } catch (e) {
    setStatus(e.message);
    notice(e.message, true);
  }
};

function openMapCustomizer() {
  const thread = target();
  if (!thread) return;
  const def = state.default_map_config || {
    title: '', unit: '', cmap: 'auto', reverse: false, bg: 'auto',
    contours: null, grid: true, north: true, colorbar: true, clip_pct: 2, dpi: 240
  };
  const cfg = { ...def, ...(thread.map_config || {}) };
  const themeDefaultContours = Boolean(state.styles[thread.style]?.contours);
  const contoursChecked = cfg.contours === null || cfg.contours === undefined ? themeDefaultContours : Boolean(cfg.contours);

  openDialog('自定义出图样式', `<form id="map-custom-form">
    <div class="form-row">
      ${field('图件标题（支持中文）', 'title', 'text', '例如：研究区空间分布图')}
      ${field('色条单位 / 标签', 'unit', 'text', '例如：密度 / 高程 (m) / NDVI')}
    </div>
    <div class="form-row">
      <label class="field"><span>科研色带</span><select name="cmap"></select></label>
      <label class="field"><span>画布背景色</span><select name="bg">
        <option value="auto">跟随风格预设</option>
        <option value="#ffffff">纯白论文底 (#FFFFFF)</option>
        <option value="#fafaf7">暖白纸感底 (#FAFAF7)</option>
        <option value="#f4f6f8">浅灰学术底 (#F4F6F8)</option>
        <option value="#111827">深色暗底 (#111827)</option>
      </select></label>
    </div>
    <div class="form-row">
      <label class="field"><span>像元对比度拉伸</span><select name="clip_pct">
        <option value="2">2% – 98%（推荐，去极端值）</option>
        <option value="5">5% – 95%（强对比）</option>
        <option value="0">0% – 100%（原始极值）</option>
      </select></label>
      <label class="field"><span>导出分辨率 (DPI)</span><select name="dpi">
        <option value="150">150 DPI（快速预览）</option>
        <option value="240">240 DPI（高清演示）</option>
        <option value="300">300 DPI（SCI 论文标准）</option>
        <option value="600">600 DPI（期刊印刷级）</option>
      </select></label>
    </div>
    <div class="map-toggles">
      <label><input type="checkbox" name="reverse"> 反转色带</label>
      <label><input type="checkbox" name="contours"> 叠加等高线</label>
      <label><input type="checkbox" name="colorbar"> 显示色条</label>
      <label><input type="checkbox" name="grid"> 显示网格线</label>
      <label><input type="checkbox" name="north"> 显示指北针</label>
    </div>
    <p class="hint" id="form-status" role="status">自定义参数会同时生效于右侧实时预览与 PNG / PDF / SVG 导出。</p>
    <div class="form-actions">
      <button type="button" class="quiet bordered" id="map-custom-reset">恢复默认</button>
      <button type="submit" class="primary">应用到预览与导出</button>
    </div>
  </form>`, true);

  const form = $('map-custom-form');
  const cmaps = state.cmaps || [['auto', '跟随风格预设'], ['viridis', 'Viridis'], ['magma', 'Magma'], ['YlOrRd', 'YlOrRd'], ['terrain', 'Terrain']];
  options(form.elements.cmap, cmaps, cfg.cmap || 'auto');
  form.elements.title.value = cfg.title || '';
  form.elements.unit.value = cfg.unit || '';
  form.elements.bg.value = cfg.bg || 'auto';
  form.elements.clip_pct.value = String(cfg.clip_pct ?? 2);
  form.elements.dpi.value = String(cfg.dpi ?? 240);
  form.elements.reverse.checked = Boolean(cfg.reverse);
  form.elements.contours.checked = contoursChecked;
  form.elements.colorbar.checked = cfg.colorbar !== false;
  form.elements.grid.checked = cfg.grid !== false;
  form.elements.north.checked = cfg.north !== false;

  $('map-custom-reset').onclick = async () => {
    try {
      await api(`threads/${thread.id}/style`, { style: thread.style, map_config: def });
      await refresh();
      $('dialog').close();
      notice('已恢复默认出图样式。');
    } catch (e) {
      notice(e.message, true);
    }
  };

  bindForm(async () => {
    const nextConfig = {
      title: form.elements.title.value.trim(),
      unit: form.elements.unit.value.trim(),
      cmap: form.elements.cmap.value,
      bg: form.elements.bg.value,
      clip_pct: Number(form.elements.clip_pct.value),
      dpi: Number(form.elements.dpi.value),
      reverse: form.elements.reverse.checked,
      contours: form.elements.contours.checked,
      colorbar: form.elements.colorbar.checked,
      grid: form.elements.grid.checked,
      north: form.elements.north.checked
    };
    await api(`threads/${thread.id}/style`, { style: thread.style, map_config: nextConfig });
    await refresh();
    $('dialog').close();
    notice('自定义出图样式已生效。');
  });
}

$('customize-map').onclick = openMapCustomizer;

$('style').onchange = async event => {
  try {
    await api(`threads/${selected}/style`, { style: event.target.value });
    await refresh();
  } catch (e) {
    notice(e.message, true);
  }
};

$('preview').onerror = () => {
  if ($('preview').getAttribute('src')) {
    notice('图层无法预览，请检查文件或选择另一个图层。', true);
  }
};

$('export').onclick = async () => {
  const thread = target();
  const layer = activeLayer;
  if (!layer) return;
  $('export').disabled = true;
  try {
    const result = await api(`threads/${thread.id}/export`, {
      layer,
      style: thread.style,
      format: $('format').value.toLowerCase()
    });
    const link = element('a');
    link.href = fileURL(thread.id, result.file);
    link.download = result.file;
    document.body.append(link);
    link.click();
    link.remove();
    await refresh();
    notice('地图已导出。');
  } catch (e) {
    notice(e.message, true);
  } finally {
    $('export').disabled = !activeLayer;
  }
};

async function stopThread(threadId, btn) {
  if (btn) btn.disabled = true;
  try {
    await api(`threads/${threadId}/stop`, {});
    notice('正在停止当前回答…');
    setTimeout(() => refresh(true).catch(() => {}), 350);
  } catch (e) {
    notice(e.message, true);
    if (btn) btn.disabled = false;
  }
}

async function retryThread(threadId, btn) {
  if (btn) btn.disabled = true;
  try {
    await api(`threads/${threadId}/retry`, {});
    await refresh(true);
  } catch (e) {
    notice(e.message, true);
    if (e.message.startsWith('请先登录共享社区')) openAccount();
    if (btn) btn.disabled = false;
  }
}

$('composer').onsubmit = async event => {
  event.preventDefault();
  const thread = target();
  if (!thread || state.running.includes(thread.id)) return;
  const prompt = $('prompt').value.trim();
  if (!prompt) return;
  $('send').disabled = true;
  try {
    await api(`threads/${thread.id}/chat`, { text: prompt });
    drafts.delete(thread.id);
    if (selected === thread.id) {
      $('prompt').value = '';
      autoResizePrompt();
    }
    await refresh(true);
  } catch (e) {
    notice(e.message, true);
    $('send').disabled = false;
    if (e.message.startsWith('请先登录共享社区')) openAccount();
    else if (e.message.startsWith('请先在设置里填写') || e.message.startsWith('共享社区地址')) openSettings();
  }
};

const startTour = setupTour();
refresh(true).then(() => {
  $('open-guide').disabled = false;
  if (state?.app?.onboarding_seen === false) startTour();
}).catch(e => notice(e.message, true));
