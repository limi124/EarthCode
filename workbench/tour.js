'use strict';

// A read-only walkthrough. Never invoke the highlighted control or send a prompt.
function setupTour() {
  const steps = [
    ['#new-chat', '从一段研究对话开始',
      '欢迎使用 Earth Code。每个课题都可以单独建一段对话，图层、脚本和成果会保存在一起。第一次用，先试试已有的地形示例。'],
    ['#sidebar [data-action="upload"]', '把数据加进来',
      '这里可以导入 GeoTIFF、GeoJSON 等本地文件。手边没有数据？先设置研究区，再从侧栏下载行政区边界、道路或高程。'],
    ['#map-view', '查看地图细节',
      '选中图层后，这里会显示预览。点地图可以放大查看。打开「岷江流域地形示例」就能用合成高程数据练习。'],
    ['.map-controls', '导出第一张地图',
      '在「出图风格」里选「地形图集」，再用「自定义」调整色带和等高线。选好 PNG、PDF 或 SVG 后点「导出」。'],
    ['.pill-btn.model', '选择模型来源',
      '本地制图无需模型。需要 AI 辅助时，安装 OpenCode 并在这里接入自己的 API。共享社区已开通官方模型时，也可以登录后使用。'],
    ['#composer', '让 AI 帮你分析',
      '试着问「这个高程图层的海拔范围是多少？」按 Enter 发送，Shift + Enter 换行。任务内容可能发送给模型服务方。'],
    ['#nav-community', '和其他人一起做地图',
      '在「地理社区」分享地图、提问或发起共建招募。默认帖子只保存在本机，连接同一个共享社区后才能和其他成员交流。'],
    ['#open-guide', '想了解更多？',
      '打开侧栏顶部的「使用教程」，可以查看本地制图、模型接入和社区共建的详细步骤，也能随时重看这段引导。']
  ];
  const guide = $('guide');
  const tour = $('tour');
  const card = $('tour-card');
  const spot = $('tour-spotlight');
  const sidebar = $('sidebar');
  const panes = $('panes');
  const mobile = matchMedia('(max-width: 820px)');
  const observer = new ResizeObserver(position);
  let saved, anchor, step;

  $('open-guide').onclick = () => guide.showModal();
  $('guide-close').onclick = () => guide.close();
  $('replay-tour').onclick = () => {
    guide.close();
    start();
  };

  function start() {
    if (document.querySelector('dialog[open]')) return;
    saved = {
      collapsed: document.body.classList.contains('sidebar-collapsed'),
      drawer: sidebar.classList.contains('open'),
      map: panes.classList.contains('map-collapsed'),
      scroll: [document.scrollingElement, sidebar, $('map-pane'), $('history'), document.querySelector('.community-body')]
        .map(el => [el, el.scrollTop, el.scrollLeft])
    };
    document.body.classList.add('touring');
    document.body.classList.remove('sidebar-collapsed');
    panes.classList.remove('map-collapsed');
    // Leave currentView intact so an in-flight community feed can still finish.
    displayView('workspace');
    tour.showModal();
    showStep(0);
    window.addEventListener('resize', reveal);
    document.addEventListener('scroll', position, true);
  }

  function showStep(index) {
    if (index < 0 || index >= steps.length) return;
    step = index;
    $('tour-title').textContent = steps[step][1];
    $('tour-text').textContent = steps[step][2];
    $('tour-count').textContent = (step + 1) + ' / ' + steps.length;
    $('tour-prev').hidden = step === 0;
    $('tour-skip').hidden = step === steps.length - 1;
    $('tour-next').textContent = step === steps.length - 1 ? '完成' : '下一步';
    card.scrollTop = 0;
    reveal();
    $('tour-next').focus({ preventScroll: true });
  }

  function reveal() {
    // On a short landscape screen highlight the corresponding heading/control.
    const compact = innerHeight < 540 && mobile.matches;
    const selector = compact && step === 2 ? '.panel-head'
      : compact && step === 5 ? '#prompt' : steps[step][0];
    anchor = document.querySelector(selector);
    const inSidebar = sidebar.contains(anchor);
    setSidebarOpen(mobile.matches && inSidebar);
    if (mobile.matches && anchor.closest('.topbar')) {
      window.scrollTo(0, 0);
    } else {
      anchor.scrollIntoView({ block: mobile.matches && !inSidebar ? 'end' : 'nearest', inline: 'nearest' });
    }
    position();
    observer.disconnect();
    observer.observe(anchor);
  }

  function position() {
    if (!tour.open) return;
    const r = anchor.getBoundingClientRect();
    const w = tour.clientWidth, h = tour.clientHeight;
    const edge = 12, gap = 14;
    const left = Math.max(3, r.left - 5), right = Math.min(w - 3, r.right + 5);
    const top = Math.max(3, r.top - 5), bottom = Math.min(h - 3, r.bottom + 5);
    Object.assign(spot.style, {
      left: left + 'px', top: top + 'px', width: right - left + 'px', height: bottom - top + 'px'
    });

    // Prefer the side of the control, then use the larger vertical space.
    const cw = card.offsetWidth;
    const placeRight = w - right >= cw + edge + gap;
    const placeLeft = left >= cw + edge + gap;
    const above = top > h - bottom;
    const room = above ? top : h - bottom;
    card.style.maxHeight = (placeRight || placeLeft ? h - 2 * edge : room - gap - edge) + 'px';
    const ch = card.offsetHeight;
    const clamp = (n, max) => Math.max(edge, Math.min(n, max - edge));
    const x = placeRight ? right + gap : placeLeft ? left - gap - cw : (left + right - cw) / 2;
    const y = placeRight || placeLeft ? (top + bottom - ch) / 2 : above ? top - gap - ch : bottom + gap;
    card.style.left = clamp(x, w - cw) + 'px';
    card.style.top = clamp(y, h - ch) + 'px';
  }

  function finish() {
    observer.disconnect();
    window.removeEventListener('resize', reveal);
    document.removeEventListener('scroll', position, true);
    displayView(currentView);
    setSidebarOpen(saved.drawer && mobile.matches);
    document.body.classList.toggle('sidebar-collapsed', saved.collapsed);
    panes.classList.toggle('map-collapsed', saved.map);
    tour.close();
    for (const [el, top, left] of saved.scroll) el.scrollTo(left, top);
    document.body.classList.remove('touring');
    if (!state.app.onboarding_seen) {
      api('onboarding/seen', {}).then(() => { state.app.onboarding_seen = true; })
        .catch(() => notice('未能保存引导状态，下次启动可能再次显示。', true));
    }
  }

  $('tour-skip').onclick = finish;
  $('tour-prev').onclick = () => showStep(step - 1);
  $('tour-next').onclick = () => step === steps.length - 1 ? finish() : showStep(step + 1);
  tour.oncancel = event => {
    event.preventDefault();
    finish();
  };
  tour.onkeydown = event => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      showStep(step + (event.key === 'ArrowRight' ? 1 : -1));
    }
  };
  return start;
}
