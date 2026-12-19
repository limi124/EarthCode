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
  discussion: { label: '经验交流', short: '交流' }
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
    const { account, local_code } = await communityAPI('account');
    if (!pending.isConnected || !$('dialog').open) return;
    if (account) {
      openDialog('账号与个人资料', `
        <div class="account-summary">
          <strong>${escapeHTML(account.name)}</strong>
          ${account.affiliation ? `<p class="hint" style="margin-top:2px;color:var(--ink-secondary)">${escapeHTML(account.affiliation)}</p>` : ''}
          <p class="hint">${escapeHTML(account.email)}</p>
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
        ${account.admin ? '<section class="registration-stats" aria-labelledby="registration-heading"><h3 id="registration-heading">社区注册人数</h3><p id="registration-total" role="status">正在读取…</p></section>' : ''}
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

      if (account.admin) {
        const total = $('registration-total');
        communityAPI('registration-stats')
          .then(stats => { total.textContent = `${stats.registered.toLocaleString('zh-CN')} 人`; })
          .catch(error => { total.textContent = error.message; });
      }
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
      } else if (form.isConnected && $('dialog').open) {
        await openAccount();
      }
      if (currentView === 'community') openCommunity();
    });
  } catch (e) {
    pending.textContent = e.message;
  }
}

function renderCommunityFeed() {
  const feed = $('community-feed');
  const query = ($('community-search')?.value || '').trim().toLowerCase();

  const counts = { all: communityPosts.length, map: 0, qa: 0, discussion: 0 };
  for (const p of communityPosts) {
    const k = p.kind || 'map';
    if (counts[k] !== undefined) counts[k] += 1;
  }
  for (const [k, n] of Object.entries(counts)) {
    const node = $(`count-${k}`);
    if (node) node.textContent = String(n);
  }

  const filtered = communityPosts.filter(p => {
    const k = p.kind || 'map';
    if (communityKindFilter !== 'all' && k !== communityKindFilter) return false;
    if (!query) return true;
    const hay = `${p.title} ${p.description} ${p.tags || ''} ${p.author} ${p.author_affiliation || ''}`.toLowerCase();
    return hay.includes(query);
  });

  feed.replaceChildren();
  if (!filtered.length) {
    const msg = communityPosts.length
      ? '没有匹配当前筛选条件的帖子。'
      : '社区还没有内容。点击右上角「发帖答疑」或「分享当前地图」发布第一条吧。';
    feed.append(element('div', msg, 'community-empty'));
    return;
  }
  for (const post of filtered) renderPostCard(feed, post, communityAccount);
}

async function openCommunity() {
  setView('community');
  const feed = $('community-feed');
  feed.replaceChildren(element('p', '正在读取地理社区内容…', 'community-empty'));
  const publish = $('community-publish');
  publish.disabled = !selectedMap();
  publish.onclick = () => openPublish('map');
  $('community-new-post').onclick = () => openPublish('qa');

  try {
    const [{ account, shared }, { posts }] = await Promise.all([
      communityAPI('account'),
      communityAPI('feed')
    ]);
    if (currentView !== 'community') return;

    communityAccount = account;
    communityPosts = posts || [];

    $('community-scope-badge').textContent = shared ? '共享社区' : '本机社区';
    const accountButton = $('community-account');
    accountButton.textContent = account
      ? (account.affiliation ? `${account.name} · ${account.affiliation}` : account.name)
      : '注册 / 登录';
    accountButton.onclick = () => openAccount(() => {
      $('dialog').close();
      return openCommunity();
    });

    renderCommunityFeed();
  } catch (e) {
    feed.replaceChildren(element('div', e.message, 'community-empty'));
  }
}

function renderPostCard(feed, post, account) {
  const kind = post.kind || 'map';
  const kindMeta = POST_KINDS[kind] || POST_KINDS.map;
  const hasImage = Boolean(post.has_image);

  const card = element('article', undefined, `community-card${hasImage ? '' : ' text-card'}`);

  if (hasImage) {
    const thumbBtn = element('button', undefined, 'community-thumb');
    thumbBtn.type = 'button';
    thumbBtn.setAttribute('aria-label', `查看帖子 ${post.title}`);
    const photo = element('img');
    photo.src = `/api/community/map/${post.id}`;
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
  top.innerHTML = `<span class="kind-pill ${kind}">${kindMeta.short}</span><span class="hint">${communityDate(post.created)}</span>`;
  const heading = element('h3', post.title);
  const authorWrap = element('div');
  authorWrap.innerHTML = authorLineHTML(post.author, post.author_affiliation, '');
  body.append(top, heading, authorWrap);
  if (post.description) {
    body.append(element('p', post.description, 'community-excerpt'));
  }
  if (post.tags) {
    const tagWrap = element('div');
    tagWrap.innerHTML = tagsHTML(post.tags);
    body.append(tagWrap.firstElementChild);
  }

  const foot = element('div', undefined, 'community-card-foot');
  const discussBtn = element('button', `${kind === 'qa' ? '解答 / 评论' : '评论'} · ${post.comments}`, 'quiet');
  discussBtn.type = 'button';
  discussBtn.onclick = () => openPostDetail(post, account);
  foot.append(discussBtn);

  if (post.mine) {
    const remove = element('button', '删除', 'quiet');
    remove.type = 'button';
    remove.onclick = e => {
      e.stopPropagation();
      const confirmBtn = element('button', '确认删除', 'quiet');
      confirmBtn.type = 'button';
      confirmBtn.style.color = 'var(--bad)';
      confirmBtn.onclick = async ev => {
        ev.stopPropagation();
        confirmBtn.disabled = true;
        try {
          await communityAPI(`remove/${post.id}`, {});
          notice('帖子已删除。');
          await openCommunity();
        } catch (err) {
          notice(err.message, true);
          confirmBtn.disabled = false;
        }
      };
      remove.replaceWith(confirmBtn);
    };
    foot.append(remove);
  }

  card.append(body, foot);
  feed.append(card);
}

async function openPostDetail(post, account) {
  const kind = post.kind || 'map';
  const kindMeta = POST_KINDS[kind] || POST_KINDS.map;
  const imgUrl = `/api/community/map/${post.id}`;

  openDialog(post.title, `
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
      <span class="kind-pill ${kind}">${kindMeta.label}</span>
      ${authorLineHTML(post.author, post.author_affiliation, communityDate(post.created))}
    </div>
    ${tagsHTML(post.tags)}
    ${post.has_image ? `<img class="post-detail-img" id="detail-img" src="${imgUrl}" alt="${escapeHTML(post.title)}" title="点击放大查看高清大图">` : ''}
    ${post.description ? `<p class="community-text" style="margin-top:10px">${escapeHTML(post.description)}</p>` : ''}
    <section class="community-comments">
      <h3 id="detail-comment-heading">${kind === 'qa' ? '解答与讨论' : '评论'} · ${post.comments}</h3>
      <div id="detail-comments"><p class="hint">正在加载回复…</p></div>
      <div id="detail-comment-form"></div>
    </section>
  `, true);

  const imgNode = $('detail-img');
  if (imgNode) {
    imgNode.onclick = () => {
      openLightbox(imgUrl, post.title, `${post.author}${post.author_affiliation ? ' · ' + post.author_affiliation : ''}`, `${post.title}.png`);
    };
  }

  const listNode = $('detail-comments');
  const loadComments = async () => {
    const data = await communityAPI(`comments/${post.id}`);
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
      event.submitter.disabled = true;
      try {
        await communityAPI(`comments/${post.id}`, { text: form.elements.text.value });
        form.reset();
        post.comments += 1;
        $('detail-comment-heading').textContent = `${kind === 'qa' ? '解答与讨论' : '评论'} · ${post.comments}`;
        await loadComments();
        if (currentView === 'community') openCommunity();
      } catch (e) {
        notice(e.message, true);
      } finally {
        event.submitter.disabled = false;
      }
    };
    formWrap.append(form);
  } else {
    const login = element('button', '登录后参与讨论 / 解答', 'quiet bordered');
    login.type = 'button';
    login.style.marginTop = '10px';
    login.onclick = () => openAccount(() => openCommunity().then(() => openPostDetail(post, communityAccount)));
    formWrap.append(login);
  }
}

async function openPublish(initialKind = 'map', map = selectedMap()) {
  if (initialKind === 'map' && !map) {
    notice('请先在工作台选中一个图层，或点击「发帖答疑」发布文字帖。', true);
    return;
  }
  openDialog(initialKind === 'map' ? '分享地图作品' : '发布社区帖子 / 答疑', '<p class="hint" id="publish-loading" role="status">正在读取登录状态…</p>');
  const pending = $('publish-loading');
  try {
    const { account, shared } = await communityAPI('account');
    if (!pending.isConnected || !$('dialog').open) return;
    if (!account) {
      await openAccount(() => openPublish(initialKind, map));
      return;
    }

    const canAttachMap = Boolean(map);
    openDialog(initialKind === 'map' ? '分享地图作品' : '发布社区帖子 / 答疑', `<form id="publish-form">
      <div class="form-row">
        <label class="field"><span>帖子分类</span><select name="kind">
          <option value="qa">发帖答疑（GIS / 代码 / 报错求助）</option>
          <option value="map">作品分享（展示地图与分析成果）</option>
          <option value="discussion">经验交流（数据资源 / 论文制图技巧）</option>
        </select></label>
        ${field('标签（逗号分隔，选填）', 'tags', 'text', '例如：QGIS, DEM, 投影')}
      </div>
      ${field('标题', 'title', 'text', initialKind === 'map' ? '例如：某研究区高程与路网专题图' : '例如：GeoTIFF 重投影后边界出现黑边怎么处理？')}
      <label class="field"><span>正文 / 说明</span><textarea name="description" rows="5" maxlength="4000" placeholder="描述你的问题背景、报错信息、数据来源或制图思路…"></textarea></label>
      ${canAttachMap ? `<label class="attach-map-toggle"><input type="checkbox" name="attach_map" ${initialKind === 'map' ? 'checked' : ''}> 附带当前工作台选中的地图预览</label><div id="publish-preview" ${initialKind === 'map' ? '' : 'hidden'}></div>` : '<p class="hint">当前工作台未选中图层，将以纯文字帖发布。</p>'}
      <p id="form-status" class="hint" role="status">发布到${shared ? '共享' : '本机'}地理社区，将展示你的昵称${account.affiliation ? `（${escapeHTML(account.affiliation)}）` : ''}。</p>
      <div class="form-actions"><button type="submit" class="primary">立即发布</button></div>
    </form>`, true);

    const form = $('publish-form');
    form.elements.kind.value = initialKind;
    form.elements.title.required = true;
    form.elements.title.maxLength = 80;

    if (canAttachMap) {
      const previewWrap = $('publish-preview');
      const image = element('img');
      image.alt = '附带的地图预览';
      image.src = `/api/preview/${map.thread}/${map.layer}/${map.style}`;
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
      communityKindFilter = 'all';
      document.querySelectorAll('.community-tab').forEach(t => {
        const active = t.dataset.kind === 'all';
        t.classList.toggle('active', active);
        t.setAttribute('aria-selected', String(active));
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
      t.setAttribute('aria-selected', String(active));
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
