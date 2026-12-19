'use strict';

const communityAPI = (path, data) => api('community/' + path, data);
const selectedMap = () => {
  const thread = target();
  return thread && activeLayer ? { thread: thread.id, layer: activeLayer, style: thread.style } : null;
};
const communityDate = seconds => new Date(seconds * 1000).toLocaleDateString('zh-CN');

const POST_KINDS = {
  map: { label: '作品分享', short: '作品' },
  qa: { label: '发帖答疑', short: '答疑' },
  discussion: { label: '经验交流', short: '交流' },
  contribution: { label: '共建招募', short: '共建招募' }
};

let communityPosts = [];
let communityAccount = null;
let communityKindFilter = 'all';

function authorLineHTML(name, affiliation, dateText) {
  const affil = affiliation ? `<span class="author-affil">${escapeHTML(affiliation)}</span>` : '';
  const date = dateText ? `<span>· ${escapeHTML(dateText)}</span>` : '';
  return `<div class="author-line"><strong>${escapeHTML(name)}</strong>${affil}${date}</div>`;
}

function tagsHTML(tagsStr) {
  const list = String(tagsStr || '').split(',').map(s => s.trim()).filter(Boolean);
  if (!list.length) return '';
  return `<div class="post-tags">${list.map(t => `<span class="post-tag">#${escapeHTML(t)}</span>`).join('')}</div>`;
}

async function openAccount(next) {
  openDialog('账号与个人资料', '<p class="hint" id="account-loading" role="status">正在读取登录状态…</p>');
  const pending = $('account-loading');
  try {
    const { account, local_code, shared } = await communityAPI('account');
    if (!pending.isConnected || !$('dialog').open) return;
    if (account) {
      openDialog('账号与个人资料', `
        <div class="account-summary">
          <strong>${escapeHTML(account.name)}</strong>
          ${account.affiliation ? `<p class="hint" style="margin-top:2px;color:var(--ink-secondary)">${escapeHTML(account.affiliation)}</p>` : ''}
          <p class="hint">${shared ? '共享社区' : '本机社区'} · ${account.admin ? '管理员' : '成员'}</p>
        </div>
        <form id="profile-form" style="margin-top:14px">
          ${field('昵称', 'name', 'text', '例如：地理小白')}
          ${field('学校 / 单位（选填，将展示在你的帖子与回复旁）', 'affiliation', 'text', '例如：华东师范大学 · 地理科学学院')}
          <p id="form-status" class="hint" role="status"></p>
          <div class="form-actions">
            <button type="button" class="quiet bordered" id="signout">退出登录</button>
            <button type="submit" class="primary">保存资料</button>
          </div>
        </form>
        ${account.admin ? '<button class="quiet bordered" id="account-dashboard" type="button">查看社区用户统计</button>' : ''}
      `);
      const form = $('profile-form');
      form.elements.name.value = account.name || '';
      form.elements.name.required = true;
      form.elements.name.maxLength = 30;
      form.elements.affiliation.value = account.affiliation || '';
      form.elements.affiliation.maxLength = 60;

      bindForm(async values => {
        await communityAPI('profile', Object.fromEntries(values));
        notice('个人资料已更新。');
        if (currentView === 'community') openCommunity();
        await openAccount();
      });

      if (account.admin) $('account-dashboard').onclick = openUserDashboard;
      const signout = $('signout');
      signout.onclick = async () => {
        signout.disabled = true;
        try {
          await communityAPI('signout', {});
          await refresh();
          if (signout.isConnected && $('dialog').open) await openAccount();
          if (currentView === 'community') openCommunity();
          notice('已退出登录。');
        } catch (e) {
          notice(e.message, true);
          signout.disabled = false;
        }
      };
      return;
    }

    openDialog('注册或登录地理社区', `<form>
      <p class="hint">${local_code ? '本机社区直接显示验证码，无需收取邮件。' : '请使用邮箱收到的验证码登录。首次验证后会自动创建社区账号。'}</p>
      <div class="community-code">
        ${field('邮箱', 'email', 'email', 'name@edu.cn')}
        <button type="button" id="send-code" class="quiet">获取验证码</button>
      </div>
      ${field('六位验证码', 'code', 'text', '输入 6 位数字')}
      <div class="form-row">
        ${field('昵称（首次注册选填）', 'name', 'text', '例如：地理研究者')}
        ${field('学校 / 单位（选填）', 'affiliation', 'text', '例如：华东师范大学')}
      </div>
      <p id="form-status" class="hint" role="status"></p>
      <div class="form-actions"><button type="submit" class="primary">验证并继续</button></div>
    </form>`);
    const form = $('dialog-content').querySelector('form');
    const email = form.elements.email;
    const code = form.elements.code;
    email.required = true;
    email.autocomplete = 'email';
    code.required = true;
    code.inputMode = 'numeric';
    code.autocomplete = 'one-time-code';
    code.maxLength = 6;
    form.elements.name.maxLength = 30;
    form.elements.affiliation.maxLength = 60;

    const codeButton = $('send-code');
    const status = $('form-status');
    codeButton.onclick = async () => {
      if (!email.reportValidity()) return;
      codeButton.disabled = true;
      status.textContent = '正在获取验证码…';
      try {
        const response = await communityAPI('code', { email: email.value });
        status.textContent = response.local_code ? `本机验证码：${response.local_code}` : response.message;
        if (code.isConnected) code.focus();
      } catch (e) {
        status.textContent = e.message;
      } finally {
        codeButton.disabled = false;
      }
    };

    bindForm(async values => {
      await communityAPI('signin', Object.fromEntries(values));
      await refresh();
      notice('已登录地理社区。');
      if (next) {
        await next();
        return;
      } else if (form.isConnected && $('dialog').open) {
        await openAccount();
      }
      if (currentView === 'community') openCommunity();
    });
  } catch (e) {
    pending.textContent = e.message;
  }
}

const communityCount = value => Number.isFinite(value) ? value.toLocaleString('zh-CN') : '—';

function dashboardDate(seconds) {
  if (!(seconds > 0)) return '—';
  return new Date(seconds * 1000).toLocaleString('zh-CN', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hour12: false
  });
}

async function openUserDashboard() {
  openDialog('社区用户统计', '<section id="hub-dashboard" aria-live="polite"><p class="hint">正在读取统计数据…</p></section>', true);
  const panel = $('hub-dashboard');
  try {
    const [data, viewer] = await Promise.all([communityAPI('admin/dashboard'), communityAPI('account')]);
    if (!panel.isConnected || !$('dialog').open) return;
    if (!viewer.account?.admin) throw Error('请使用管理员账号登录。');
    panel.innerHTML = `
      <header class="hub-stat-head">
        <p class="hint">${viewer.shared ? '共享社区' : '本机社区'} · 北京时间 · 近 7 天含今天</p>
        <button type="button" id="hub-stat-reload" class="quiet bordered small">${icon('refresh')}刷新</button>
      </header>
      <dl class="hub-metrics"></dl>
      <section class="hub-trends">
        <div class="hub-stat-head">
          <h3>近 7 天趋势</h3>
          <div id="hub-switcher" role="group" aria-label="切换趋势指标"></div>
        </div>
        <ol id="hub-chart"></ol>
      </section>
      <section>
        <div class="hub-stat-head">
          <h3>用户明细 <span id="hub-found" class="hint" role="status"></span></h3>
          <label class="gh-search-wrap">${icon('search')}
            <input id="hub-filter" class="gh-search-input" type="search" aria-label="搜索用户" placeholder="搜索昵称、单位或用户 ID">
          </label>
        </div>
        <div class="hub-table-wrap" tabindex="0" aria-label="用户明细，可滚动查看" role="region">
          <table class="hub-table">
            <thead><tr><th scope="col">用户 / 单位</th><th scope="col">注册时间</th><th scope="col">最近活跃</th>
              <th scope="col">发帖</th><th scope="col">评论</th><th scope="col">官方调用</th><th scope="col">官方 Token</th></tr></thead>
            <tbody></tbody>
          </table>
        </div>
      </section>
      <details class="hint hub-definitions">
        <summary>统计口径与数据范围</summary>
        <p>仅统计当前社区。近 7 天按北京时间的自然日计算，今天的数据截至本次刷新。</p>
        <p>活跃用户按账号去重，包括登录、修改资料、发帖、评论、点赞或取消点赞、解决或重开问题、撤帖、审核和成功调用官方模型的用户。只浏览不计入。</p>
        <p>发帖和评论只计当前可见内容。有至少一条可见帖子或评论的用户计为贡献者。</p>
        <p>官方调用和 Token 仅统计本社区记录的成功调用，不含自带密钥的调用。明细表为累计值，缺失的时间显示为「—」。</p>
      </details>`;
    panel.removeAttribute('aria-live');
    $('hub-stat-reload').onclick = openUserDashboard;
    const metrics = [
      ['累计注册', data.registered], ['近 7 天新增', data.new7], ['近 7 天活跃', data.active7],
      ['贡献者', data.contributors], ['可见帖子', data.posts], ['可见评论', data.comments],
      ['官方调用', data.official_calls], ['官方 Token', data.official_tokens]
    ];
    for (const [label, value] of metrics) {
      const item = element('div');
      item.append(element('dt', label), element('dd', communityCount(value)));
      panel.querySelector('dl').append(item);
    }
    showTrends(data.trend);
    showCommunityUsers(data.users);
  } catch (err) {
    if (!panel.isConnected) return;
    panel.replaceChildren(element('p', err.message, 'hint'), button('重试', 'refresh', openUserDashboard));
  }
}

function showTrends(days) {
  const switcher = $('hub-switcher');
  const chart = $('hub-chart');
  const metrics = [['new', '新增用户'], ['posts', '发帖'], ['calls', '官方调用']];
  for (const [key, label] of metrics) {
    const tab = element('button', label);
    tab.type = 'button';
    tab.onclick = () => {
      for (const other of switcher.children) other.setAttribute('aria-pressed', String(other === tab));
      chart.setAttribute('aria-label', label);
      chart.replaceChildren();
      const max = Math.max(1, ...days.map(day => Number(day[key]) || 0));
      for (const day of days) {
        const slot = element('li');
        const bar = element('span', undefined, 'hub-bar');
        bar.style.height = (Math.max(0, Number(day[key]) || 0) / max * 66) + 'px';
        const date = element('time', String(day.date).slice(5).replace('-', '/'));
        date.dateTime = day.date;
        slot.append(element('strong', communityCount(day[key])), bar, date);
        chart.append(slot);
      }
      if (!days.length) chart.append(element('li', '暂无趋势数据', 'hint'));
    };
    switcher.append(tab);
  }
  switcher.firstElementChild.click();
}

function showCommunityUsers(users) {
  const input = $('hub-filter');
  const body = $('hub-dashboard').querySelector('tbody');
  const found = $('hub-found');
  input.oninput = () => {
    const query = input.value.trim().toLowerCase().replace(/^#/, '');
    const visible = users.filter(user => [user.id, user.name, user.affiliation].some(v => String(v || '').toLowerCase().includes(query)));
    found.textContent = `· ${communityCount(visible.length)} 人`;
    const rows = document.createDocumentFragment();
    for (const user of visible) {
      const row = element('tr');
      const who = element('th');
      who.scope = 'row';
      who.append(element('strong', user.name), element('small', '#' + user.id + (user.affiliation ? ' · ' + user.affiliation : '')));
      row.append(who, element('td', dashboardDate(user.registered_at)), element('td', dashboardDate(user.last_active)));
      for (const key of ['posts', 'comments', 'calls', 'tokens']) row.append(element('td', communityCount(user[key])));
      rows.append(row);
    }
    if (!visible.length) {
      const row = element('tr');
      const cell = element('td', query ? '未找到匹配的用户。' : '还没有注册用户。', 'hint');
      cell.colSpan = 7;
      row.append(cell);
      rows.append(row);
    }
    body.replaceChildren(rows);
    body.closest('.hub-table-wrap').scrollTop = 0;
  };
  input.oninput();
}

$('dialog').addEventListener('close', () => {
  if (!$('dialog').open) $('hub-dashboard')?.remove();
});

function renderCommunityFeed() {
  const feed = $('community-feed');
  const query = ($('community-search')?.value || '').trim().toLowerCase();

  const counts = { all: communityPosts.length, map: 0, qa: 0, discussion: 0, contribution: 0 };
  for (const p of communityPosts) {
    const k = safeKind(p);
    if (counts[k] !== undefined) counts[k] += 1;
  }
  for (const [k, n] of Object.entries(counts)) {
    const node = $(`count-${k}`);
    if (node) node.textContent = String(n);
  }

  const filtered = communityPosts.filter(p => {
    const k = safeKind(p);
    if (communityKindFilter !== 'all' && k !== communityKindFilter) return false;
    if (!query) return true;
    const hay = `${p.title} ${p.description} ${p.tags || ''} ${p.author} ${p.author_affiliation || ''}`.toLowerCase();
    return hay.includes(query);
  });

  feed.replaceChildren();
  if (!filtered.length) {
    const empty = element('div', undefined, 'community-empty');
    const filteredOut = Boolean(query || communityKindFilter !== 'all');
    empty.append(element('h2', filteredOut ? '没有匹配的帖子' : '这里还没有帖子'));
    if (filteredOut) {
      const reset = button('查看全部帖子', 'refresh', () => {
        $('community-search').value = '';
        $('community-tabs').querySelector('[data-kind="all"]').click();
      });
      reset.className = 'quiet bordered';
      empty.append(reset);
    } else {
      empty.append(element('p', '可以分享一张地图，或把遇到的 GIS 问题写下来。'));
      const start = button('发布第一篇帖子', 'edit', () => openPublish('qa'));
      start.className = 'quiet bordered';
      empty.append(start);
    }
    feed.append(empty);
    return;
  }
  for (const post of filtered) renderPostCard(feed, post, communityAccount);
}

function showQQGroup(group) {
  const text = $('community-qq');
  const copy = $('community-qq-copy');
  const number = String(group || '').trim();
  copy.hidden = !number;
  text.textContent = number || '筹备中';
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(number);
      notice('已复制 QQ 群号。');
    } catch {
      const range = document.createRange();
      range.selectNodeContents(text);
      const selection = window.getSelection();
      selection?.removeAllRanges();
      selection?.addRange(range);
      notice('请手动复制选中的群号。');
    }
  };
}

let communityVersion = 0;

async function openCommunity() {
  const version = ++communityVersion;
  setView('community');
  const feed = $('community-feed');
  feed.replaceChildren(element('p', '正在读取地理社区内容…', 'community-empty'));
  const publish = $('community-publish');
  publish.disabled = !selectedMap();
  publish.title = publish.disabled ? '请先在工作台选中图层' : '分享所选地图的预览图';
  publish.onclick = () => openPublish('map');
  $('community-new-post').onclick = () => openPublish('qa');
  $('community-contribute').onclick = () => openPublish('contribution');
  const accountButton = $('community-account');
  accountButton.onclick = () => openAccount(() => {
    $('dialog').close();
    return openCommunity();
  });
  $('community-admin').hidden = true;
  accountButton.textContent = '社区账号';
  communityAccount = null;
  communityPosts = [];
  try {
    const [{ account, shared, qq_group }, { posts }] = await Promise.all([
      communityAPI('account'), communityAPI('feed')
    ]);
    if (version !== communityVersion || currentView !== 'community') return;
    communityAccount = account;
    communityPosts = posts || [];
    showQQGroup(qq_group);
    $('community-scope-badge').textContent = shared ? '共享社区' : '本机社区';
    $('community-scope').textContent = shared
      ? '发布的帖子和地图预览对同一社区的访客可见。'
      : '帖子和评论保存在本机。要公开反馈问题或参与开发，请前往 GitHub。';
    $('community-admin').hidden = !account?.admin;
    $('community-admin').onclick = account?.admin ? openUserDashboard : null;
    accountButton.textContent = account?.name || '注册 / 登录';
    accountButton.title = account ? '管理社区账号 · ' + account.name : '注册或登录社区';
    renderCommunityFeed();
  } catch (e) {
    if (version !== communityVersion || currentView !== 'community') return;
    $('community-scope-badge').textContent = '未连接';
    $('community-scope').textContent = '暂时无法读取社区，请刷新重试。';
    $('community-qq-copy').hidden = true;
    $('community-qq').textContent = '暂时无法读取';
    feed.replaceChildren(element('div', e.message, 'community-empty'));
  }
}

async function reloadPosts() {
  const version = ++communityVersion;
  const { posts } = await communityAPI('feed');
  if (version !== communityVersion || currentView !== 'community') return;
  communityPosts = posts;
  renderCommunityFeed();
}

function safeKind(post) {
  return Object.hasOwn(POST_KINDS, post.kind) ? post.kind : 'map';
}

function postActions(post, account, detail = false) {
  const group = element('div', undefined, detail ? 'hub-detail-actions' : 'community-card-foot');
  const kind = safeKind(post);
  const action = (label, handler, cls = 'quiet') => {
    const btn = element('button', label, cls);
    btn.type = 'button';
    btn.onclick = () => handler(btn);
    group.append(btn);
    return btn;
  };
  const mutate = async (verb, btn) => {
    if (!account) {
      await openAccount(async () => {
        $('dialog').close();
        await openCommunity();
        const updated = communityPosts.find(p => p.id === post.id);
        if (updated && detail) openPostDetail(updated, communityAccount);
      });
      return;
    }
    btn.disabled = true;
    if (detail) $('hub-action-status').textContent = '';
    const deleting = verb === 'remove' || verb === 'moderate';
    try {
      const change = await communityAPI(verb + '/' + encodeURIComponent(post.id), {});
      if (verb === 'like') Object.assign(post, { liked: change.liked, likes: change.likes });
      if (verb === 'solve') post.solved = change.solved;
      if (deleting) {
        if (detail && group.isConnected) $('dialog').close();
        notice(verb === 'remove' ? '帖子已删除。' : '帖子已下架。');
      } else if (group.isConnected) {
        group.replaceWith(postActions(post, account, detail));
      }
      await reloadPosts();
    } catch (err) {
      btn.disabled = false;
      if (detail && group.isConnected) $('hub-action-status').textContent = err.message;
      else notice(err.message, true);
    }
  };

  const like = action((post.liked ? '已赞' : '点赞') + ' · ' + communityCount(post.likes ?? 0), btn => mutate('like', btn));
  like.setAttribute('aria-pressed', String(Boolean(post.liked)));
  like.classList.add('hub-like');
  if (!detail) {
    action(`${kind === 'qa' ? '解答' : '评论'} · ${communityCount(post.comments)}`, () => openPostDetail(post, account));
  }
  if (kind === 'qa' && post.mine && account) {
    action(post.solved ? '重新打开' : '标为已解决', btn => mutate('solve', btn));
  } else if (detail && kind === 'qa' && post.solved) {
    group.append(element('span', '已解决', 'hub-solved'));
  }
  if (account && (post.mine || account.admin)) {
    const label = post.mine ? '删除' : '下架';
    action(label, btn => {
      btn.hidden = true;
      const confirm = action('确认' + label, trigger => {
        cancel.disabled = true;
        mutate(post.mine ? 'remove' : 'moderate', trigger).finally(() => { cancel.disabled = false; });
      }, 'quiet hub-danger');
      const cancel = action('取消', () => {
        cancel.remove();
        confirm.remove();
        btn.hidden = false;
        btn.focus();
      });
      cancel.focus();
    }, 'quiet hub-danger');
  }
  return group;
}

function renderPostCard(feed, post, account) {
  const kind = safeKind(post);
  const kindMeta = POST_KINDS[kind];
  const hasImage = Boolean(post.has_image);

  const card = element('article', undefined, `community-card${hasImage ? '' : ' text-card'}`);

  if (hasImage) {
    const thumbBtn = element('button', undefined, 'community-thumb');
    thumbBtn.type = 'button';
    thumbBtn.setAttribute('aria-label', `查看帖子 ${post.title}`);
    const photo = element('img');
    photo.src = `/api/community/map/${encodeURIComponent(post.id)}`;
    photo.loading = 'lazy';
    photo.alt = post.title;
    thumbBtn.append(photo);
    thumbBtn.onclick = () => openPostDetail(post, account);
    card.append(thumbBtn);
  } else {
    card.onclick = e => {
      if (!e.target.closest('button')) openPostDetail(post, account);
    };
  }

  const body = element('div', undefined, 'community-card-body');
  const top = element('div', undefined, 'community-card-top');
  const category = element('div', undefined, 'hub-tools');
  category.append(element('span', kindMeta.short, 'kind-pill ' + kind));
  if (kind === 'qa' && post.solved) category.append(element('span', '已解决', 'hub-solved'));
  top.append(category, element('span', communityDate(post.created), 'hint'));
  const heading = element('h3');
  const title = element('button', post.title, 'hub-title');
  title.type = 'button';
  title.onclick = () => openPostDetail(post, account);
  heading.append(title);
  const authorWrap = element('div');
  authorWrap.innerHTML = authorLineHTML(post.author, post.author_affiliation, '');
  body.append(top, heading, authorWrap);
  if (post.description) {
    body.append(element('p', post.description, 'community-excerpt'));
  }
  if (post.tags) {
    const tagWrap = element('div');
    tagWrap.innerHTML = tagsHTML(post.tags);
    if (tagWrap.firstElementChild) body.append(tagWrap.firstElementChild);
  }

  card.append(body, postActions(post, account));
  feed.append(card);
}

async function openPostDetail(post, account) {
  const kind = safeKind(post);
  const kindMeta = POST_KINDS[kind];
  const imgUrl = `/api/community/map/${encodeURIComponent(post.id)}`;

  openDialog(post.title, `
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
      <span class="kind-pill ${kind}">${kindMeta.label}</span>
      ${authorLineHTML(post.author, post.author_affiliation, communityDate(post.created))}
    </div>
    ${tagsHTML(post.tags)}
    ${post.has_image ? `<img class="post-detail-img" id="detail-img" src="${imgUrl}" alt="${escapeHTML(post.title)}" title="点击放大查看高清大图">` : ''}
    ${post.description ? `<p class="community-text" style="margin-top:10px">${escapeHTML(post.description)}</p>` : ''}
    <div id="hub-detail-controls"></div>
    <p class="hint" id="hub-action-status" role="status"></p>
    <section class="community-comments">
      <h3 id="detail-comment-heading">${kind === 'qa' ? '解答与讨论' : '评论'} · ${communityCount(post.comments)}</h3>
      <div id="detail-comments"><p class="hint">正在加载回复…</p></div>
      <div id="detail-comment-form"></div>
    </section>
  `, true);

  $('hub-detail-controls').append(postActions(post, account, true));
  const imgNode = $('detail-img');
  if (imgNode) {
    imgNode.onclick = () => {
      openLightbox(imgUrl, post.title, `${post.author}${post.author_affiliation ? ' · ' + post.author_affiliation : ''}`, `${post.title}.png`);
    };
  }

  const listNode = $('detail-comments');
  const loadComments = async () => {
    const data = await communityAPI(`comments/${encodeURIComponent(post.id)}`);
    if (!listNode.isConnected) return;
    listNode.replaceChildren(...data.comments.map(row => {
      const item = element('div', undefined, 'community-comment');
      const head = element('div');
      head.innerHTML = authorLineHTML(row.author, row.author_affiliation, communityDate(row.created));
      item.append(head, element('p', row.text, 'community-text'));
      return item;
    }));
    if (!data.comments.length) {
      listNode.append(element('p', kind === 'qa' ? '还没有解答，欢迎来帮 TA 解答！' : '还没有评论，来发表第一条看法吧。', 'hint'));
    }
  };

  loadComments().catch(e => { listNode.textContent = e.message; });

  const formWrap = $('detail-comment-form');
  if (account) {
    const form = element('form');
    form.innerHTML = `${field(kind === 'qa' ? '写下你的解答或建议' : '发表评论', 'text', 'text', '支持分享思路、坐标系建议或排查方法…')}<div class="form-actions"><button type="submit" class="primary">发送回复</button></div>`;
    form.elements.text.required = true;
    form.elements.text.maxLength = 500;
    form.onsubmit = async event => {
      event.preventDefault();
      const submit = event.submitter || form.querySelector('button');
      submit.disabled = true;
      try {
        await communityAPI(`comments/${encodeURIComponent(post.id)}`, { text: form.elements.text.value });
        form.reset();
        post.comments += 1;
        if (form.isConnected) {
          $('detail-comment-heading').textContent = `${kind === 'qa' ? '解答与讨论' : '评论'} · ${communityCount(post.comments)}`;
          await loadComments();
        }
        if (currentView === 'community') await reloadPosts();
      } catch (e) {
        if (form.isConnected) $('hub-action-status').textContent = e.message;
        else notice(e.message, true);
      } finally {
        submit.disabled = false;
      }
    };
    formWrap.append(form);
  } else {
    const login = element('button', '登录后参与讨论 / 解答', 'quiet bordered');
    login.type = 'button';
    login.style.marginTop = '10px';
    login.onclick = () => openAccount(async () => {
      await openCommunity();
      const updated = communityPosts.find(p => p.id === post.id);
      if (updated) openPostDetail(updated, communityAccount);
      else $('dialog').close();
    });
    formWrap.append(login);
  }
}

async function openPublish(initialKind = 'map', map = selectedMap()) {
  if (initialKind === 'map' && !map) {
    notice('请先在工作台选中一个图层，或点击「发布帖子」发布文字帖。', true);
    return;
  }
  openDialog(initialKind === 'map' ? '分享地图作品' : '发布社区帖子', '<p class="hint" id="publish-loading" role="status">正在读取登录状态…</p>');
  const pending = $('publish-loading');
  try {
    const { account, shared } = await communityAPI('account');
    if (!pending.isConnected || !$('dialog').open) return;
    if (!account) {
      await openAccount(() => openPublish(initialKind, map));
      return;
    }

    const canAttachMap = Boolean(map);
    openDialog(initialKind === 'map' ? '分享地图作品' : '发布社区帖子', `<form id="publish-form">
      <div class="form-row">
        <label class="field"><span>帖子分类</span><select name="kind">
          <option value="qa">发帖答疑（GIS / 代码 / 报错求助）</option>
          <option value="map">作品分享（展示地图与分析成果）</option>
          <option value="discussion">经验交流（数据资源 / 论文制图技巧）</option>
          <option value="contribution">共建招募（开发 / 测试 / 文档 / 数据）</option>
        </select></label>
        ${field('标签（逗号分隔，选填）', 'tags', 'text', '例如：QGIS, DEM, 投影')}
      </div>
      ${field('标题', 'title')}
      <label class="field"><span>正文 / 说明</span><textarea name="description" rows="5" maxlength="4000" placeholder="描述你的问题背景、报错信息、数据来源或制图思路…"></textarea></label>
      ${canAttachMap ? `<label class="attach-map-toggle"><input type="checkbox" name="attach_map" ${initialKind === 'map' ? 'checked' : ''}> 附带当前工作台选中的地图预览</label><div id="publish-preview" ${initialKind === 'map' ? '' : 'hidden'}></div>` : '<p class="hint">当前工作台未选中图层，将以纯文字帖发布。</p>'}
      <p id="form-status" class="hint" role="status">发布到${shared ? '共享' : '本机'}地理社区，将展示你的昵称${account.affiliation ? `（${escapeHTML(account.affiliation)}）` : ''}。</p>
      <div class="form-actions"><button type="submit" class="primary">立即发布</button></div>
    </form>`, true);

    const form = $('publish-form');
    form.elements.kind.value = initialKind;
    form.elements.title.required = true;
    form.elements.title.maxLength = 80;
    form.elements.tags.maxLength = 80;
    const titleHints = {
      map: '例如：某研究区高程与路网专题图',
      qa: '例如：GeoTIFF 重投影后边界出现黑边怎么处理？',
      contribution: '例如：招募测试 QGIS 图层导入的志愿者',
      discussion: '例如：论文地图的色带如何选择'
    };
    const bodyHint = form.elements.description.placeholder;
    const updateKind = () => {
      const kind = form.elements.kind.value;
      form.elements.description.required = kind !== 'map';
      form.elements.title.placeholder = titleHints[kind];
      form.elements.description.placeholder = kind === 'contribution'
        ? '写明目标、需要的帮助、如何复现与验收，以及对应的 GitHub Issue 链接。'
        : bodyHint;
    };
    form.elements.kind.addEventListener('change', updateKind);
    updateKind();

    if (canAttachMap) {
      const previewWrap = $('publish-preview');
      const image = element('img');
      image.alt = '附带的地图预览';
      image.src = '/api/preview/' + [map.thread, map.layer, map.style].map(encodeURIComponent).join('/');
      previewWrap.append(image);
      const attachBox = form.elements.attach_map;
      attachBox.onchange = () => { previewWrap.hidden = !attachBox.checked; };
      form.elements.kind.onchange = () => {
        if (form.elements.kind.value === 'map') {
          attachBox.checked = true;
          previewWrap.hidden = false;
        }
      };
    }

    bindForm(async values => {
      const kind = values.get('kind');
      const attach = canAttachMap && form.elements.attach_map.checked;
      if (kind === 'map' && !attach) {
        throw Error('「作品分享」分类需要勾选附带当前地图预览。');
      }
      const payload = {
        kind,
        title: values.get('title'),
        description: values.get('description') || '',
        tags: values.get('tags') || '',
        ...(attach ? map : {})
      };
      await communityAPI('publish', payload);
      $('dialog').close();
      notice('已发布到地理社区。');
      $('community-search').value = '';
      communityKindFilter = 'all';
      document.querySelectorAll('.community-tab').forEach(t => {
        const active = t.dataset.kind === 'all';
        t.classList.toggle('active', active);
        t.setAttribute('aria-pressed', String(active));
      });
      await openCommunity();
    });
  } catch (e) {
    pending.textContent = e.message;
  }
}

document.querySelectorAll('.community-tab').forEach(tab => {
  tab.addEventListener('click', () => {
    communityKindFilter = tab.dataset.kind;
    document.querySelectorAll('.community-tab').forEach(t => {
      const active = t.dataset.kind === communityKindFilter;
      t.classList.toggle('active', active);
      t.setAttribute('aria-pressed', String(active));
    });
    renderCommunityFeed();
  });
});

$('community-search')?.addEventListener('input', renderCommunityFeed);
$('community-refresh').onclick = () => openCommunity();

document.body.addEventListener('click', event => {
  const action = event.target.closest('[data-action]')?.dataset.action;
  if (!state || !action) return;
  if (action === 'community') openCommunity();
  if (action === 'account') openAccount();
  if (action === 'publish') openPublish('map');
});
